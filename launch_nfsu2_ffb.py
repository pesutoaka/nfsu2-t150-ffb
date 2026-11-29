import asyncio
import http.client
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import websockets

GAME_URL = "https://nfsu2.xyz"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRIDGE_SCRIPT = os.path.join(BASE_DIR, "t150_ffb_bridge.py")
JS_SHIM_FILE = os.path.join(BASE_DIR, "bridge.js")
PROFILE_DIR = os.path.join(BASE_DIR, ".browser_profile")
DEBUG_PORT = 9222


def find_browser():
    candidates = [
        shutil.which("chrome"),
        shutil.which("msedge"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


async def cdp_call(ws, msg_id: int, method: str, params: dict = None):
    payload = {"id": msg_id, "method": method}
    if params:
        payload["params"] = params
    await ws.send(json.dumps(payload))
    while True:
        raw = await ws.recv()
        data = json.loads(raw)
        if data.get("id") == msg_id:
            return data


async def run_cdp_bridge(js_code: str, browser_proc: subprocess.Popen):
    target_ws = None
    for _ in range(40):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json", timeout=1) as resp:
                targets = json.loads(resp.read().decode("utf-8"))
                for t in targets:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        target_ws = t["webSocketDebuggerUrl"]
                        break
            if target_ws:
                break
        except Exception:
            pass
        await asyncio.sleep(0.25)

    if not target_ws:
        print("[Launcher] ERROR: Could not connect to browser debug port 9222.")
        return

    conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1)

    async with websockets.connect(target_ws) as ws:
        await cdp_call(ws, 1, "Page.enable")
        await cdp_call(ws, 2, "Runtime.enable")
        await cdp_call(ws, 3, "Runtime.addBinding", {"name": "__t150Send"})
        await cdp_call(ws, 4, "Page.addScriptToEvaluateOnNewDocument", {"source": js_code})
        await cdp_call(ws, 5, "Page.navigate", {"url": GAME_URL})
        print(f"[Launcher] Direct CDP IPC bridge active -> Navigating to {GAME_URL}")

        # Relay every __t150Send(payload) call from the game straight to t150_ffb_bridge.py
        while browser_proc.poll() is None:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                msg = json.loads(raw)
                if msg.get("method") == "Runtime.bindingCalled":
                    params = msg.get("params", {})
                    if params.get("name") == "__t150Send":
                        body = params.get("payload", "{}").encode("utf-8")
                        try:
                            conn.request("POST", "/ffb", body=body, headers={"Content-Length": str(len(body))})
                            resp = conn.getresponse()
                            resp.read()
                        except Exception:
                            conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1)
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed:
                break


def main():
    if not os.path.exists(BRIDGE_SCRIPT) or not os.path.exists(JS_SHIM_FILE):
        print("Error: Make sure both t150_ffb_bridge.py and bridge.js are in this folder.")
        return

    browser = find_browser()
    if not browser:
        print("Error: Could not find Google Chrome or Microsoft Edge.")
        return

    with open(JS_SHIM_FILE, "r", encoding="utf-8") as f:
        js_code = f.read()

    print("[Launcher] Starting T150 DirectInput FFB Bridge...")
    bridge_proc = subprocess.Popen([sys.executable, BRIDGE_SCRIPT])
    time.sleep(1.5)

    print("[Launcher] Opening standalone PWA window...")
    browser_proc = subprocess.Popen([
        browser,
        "--app=about:blank",
        f"--user-data-dir={PROFILE_DIR}",
        f"--remote-debugging-port={DEBUG_PORT}",
        "--remote-allow-origins=*",
        "--no-first-run",
    ])

    try:
        asyncio.run(run_cdp_bridge(js_code, browser_proc))
        browser_proc.wait()
    except KeyboardInterrupt:
        pass
    finally:
        print("[Launcher] Game window closed. Shutting down FFB Bridge...")
        bridge_proc.terminate()
        bridge_proc.wait(timeout=3)


if __name__ == "__main__":
    main()
