"""Attach to the launcher's Chrome debug port and script the game page.

Start a session with ``python tools/cdp_debug.py start --launch --shim``, then
use ``eval``, ``console``, ``hid``, ``doctor``, ``shot`` and ``shell`` against
the same page. ``DEBUGGING.md`` holds the recipes.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import websockets

from ffb_bridge import browser, config

SESSION_DIR = os.path.join(ROOT, ".freebuff")
SESSION_FILE = os.path.join(SESSION_DIR, "cdp_session.json")


def _http_json(path):
    url = f"http://{config.HOST}:{config.DEBUG_PORT}{path}"
    with urllib.request.urlopen(url, timeout=config.HTTP_TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def page_target():
    """First debuggable page target, or None."""
    try:
        targets = _http_json("/json")
    except OSError:
        return None
    for target in targets:
        if target.get("type") == "page" and target.get("webSocketDebuggerUrl"):
            return target
    return None


def debug_port_open():
    try:
        _http_json("/json/version")
        return True
    except OSError:
        return False


def wait_for_page(timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        target = page_target()
        if target:
            return target
        time.sleep(config.DEBUG_PORT_POLL)
    return None


class CDPClient:
    """One websocket connection with id-matched calls."""

    def __init__(self, websocket):
        self._websocket = websocket
        self._last_id = 0

    async def call(self, method, params=None):
        self._last_id += 1
        message_id = self._last_id
        message = {"id": message_id, "method": method}
        if params:
            message["params"] = params
        await self._websocket.send(json.dumps(message))
        while True:
            data = json.loads(await self._websocket.recv())
            if data.get("id") == message_id:
                return data

    async def evaluate(self, expression):
        reply = await self.call("Runtime.evaluate", {
            "expression": expression,
            "awaitPromise": True,
            "returnByValue": True,
            "userGesture": True,
        })
        payload = reply.get("result", {})
        if "exceptionDetails" in payload:
            details = payload["exceptionDetails"]
            raise RuntimeError(details.get("text") or details.get("exception", {}).get("description"))
        remote = payload.get("result", {})
        return remote.get("value", remote.get("description"))


def print_value(value):
    if isinstance(value, str):
        print(value)
    else:
        print(json.dumps(value, indent=2))


async def open_client():
    target = page_target()
    if target is None:
        raise SystemExit(
            f"No page on http://{config.HOST}:{config.DEBUG_PORT}. "
            "Start the launcher or run 'start --launch' first."
        )
    return await websockets.connect(target["webSocketDebuggerUrl"], max_size=None)


def save_session(target, pid=None):
    os.makedirs(SESSION_DIR, exist_ok=True)
    with open(SESSION_FILE, "w", encoding="utf-8") as handle:
        json.dump({
            "websocket": target["webSocketDebuggerUrl"],
            "url": target.get("url", ""),
            "pid": pid,
            "started_at": time.time(),
        }, handle, indent=2)


async def start(args):
    game = config.GAMES[args.game]
    launched = None
    if not debug_port_open():
        if not args.launch:
            print(
                f"Nothing is listening on {config.HOST}:{config.DEBUG_PORT}. "
                "Start a launcher or pass --launch."
            )
            return 1
        browser_path = browser.find_browser()
        if browser_path is None:
            print("Could not find Google Chrome or Microsoft Edge.")
            return 1
        command = browser.app_command(browser_path, args.profile or game.profile_dir, config.DEBUG_PORT)
        command[1] = "--app=about:blank"
        launched = subprocess.Popen(command)
        target = wait_for_page(args.timeout)
    else:
        target = page_target()

    if target is None:
        print(f"Chrome did not expose a page on port {config.DEBUG_PORT}.")
        return 1

    websocket = await websockets.connect(target["webSocketDebuggerUrl"], max_size=None)
    try:
        client = CDPClient(websocket)
        await client.call("Page.enable")
        await client.call("Runtime.enable")
        if args.shim:
            with open(config.SHIM_SCRIPT, "r", encoding="utf-8") as handle:
                source = handle.read()
            await client.call("Page.addScriptToEvaluateOnNewDocument", {"source": source})
            await client.evaluate(source)
        if launched or args.navigate:
            await client.call("Page.navigate", {"url": game.url})
            if args.wait:
                await asyncio.sleep(args.wait)
            target = page_target() or target
        save_session(target, launched.pid if launched else None)
        print(f"Debug target: {target.get('url') or 'about:blank'}")
        print(f"WebSocket:    {target['webSocketDebuggerUrl']}")
        if launched:
            print(f"Launched Chrome pid {launched.pid}; close that window when done.")
        print("Session saved to .freebuff/cdp_session.json.")
    finally:
        await websocket.close()
    return 0


async def run_eval(args):
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Runtime.enable")
        print_value(await client.evaluate(args.expression))
    finally:
        await websocket.close()
    return 0


def describe_argument(argument):
    if "value" in argument:
        value = argument["value"]
        return value if isinstance(value, str) else json.dumps(value)
    return argument.get("description") or argument.get("type") or "?"


async def run_console(args):
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Runtime.enable")
        await client.call("Log.enable")
        deadline = time.monotonic() + args.seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
            except asyncio.TimeoutError:
                break
            message = json.loads(raw)
            method = message.get("method")
            params = message.get("params", {})
            if method == "Runtime.consoleAPICalled":
                text = " ".join(describe_argument(argument) for argument in params.get("args", []))
                if not args.filter or args.filter in text:
                    print(f"[{params.get('type', 'log')}] {text}")
            elif method == "Runtime.exceptionThrown":
                details = params.get("exceptionDetails", {})
                print(f"[exception] {details.get('text') or details.get('exception', {}).get('description')}")
            elif method == "Log.entryAdded":
                entry = params.get("entry", {})
                text = entry.get("text", "")
                if not args.filter or args.filter in text:
                    print(f"[{entry.get('level', 'log')}] {text}")
    finally:
        await websocket.close()
    return 0


async def run_hid(_args):
    expression = (
        "(async () => ({"
        "hid: (await (navigator.hid?.getDevices?.() ?? [])).map(d => ({"
        "name: d.productName, vendor: d.vendorId.toString(16),"
        "product: d.productId.toString(16), opened: d.opened,"
        "collections: d.collections?.length ?? 0"
        "})),"
        "gamepads: (navigator.getGamepads?.() ?? []).filter(Boolean).map(p => ({"
        "index: p.index, id: p.id, axes: p.axes.length, buttons: p.buttons.length"
        "}))"
        "}))()"
    )
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Runtime.enable")
        print_value(await client.evaluate(expression))
    finally:
        await websocket.close()
    return 0


async def run_doctor(_args):
    expression = (
        "(() => {"
        "const main = [...document.querySelectorAll('script[src*=\"main.js\"]')]"
        ".map(s => s.src).pop() || '';"
        "return {"
        "url: location.href,"
        "title: document.title,"
        "build: (main.match(/[?&]b=([0-9a-f]+)/) || [])[1] || '',"
        "shim: window.__ffbShim === true,"
        "wheelKeys: Object.keys(localStorage).filter(k => k.startsWith('nfsu2.wheel')),"
        "ffbKeys: Object.keys(localStorage).filter(k => k.startsWith('nfsu2.wheelff')),"
        "gamepads: (navigator.getGamepads?.() ?? []).filter(Boolean)"
        ".map(p => ({index: p.index, id: p.id})),"
        "hid: (navigator.hid ? 'available' : 'missing')"
        "};"
        "})()"
    )
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Runtime.enable")
        print_value(await client.evaluate(expression))
    finally:
        await websocket.close()
    return 0


async def run_shot(args):
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Page.enable")
        reply = await client.call("Page.captureScreenshot", {"format": "png"})
        data = reply.get("result", {}).get("data")
        if not data:
            print("The page returned no screenshot.")
            return 1
        with open(args.path, "wb") as handle:
            handle.write(base64.b64decode(data))
        print(f"Wrote {args.path}")
    finally:
        await websocket.close()
    return 0


async def run_reload(args):
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Page.enable")
        await client.call("Page.reload", {"ignoreCache": args.no_cache})
        print("Reloaded the page.")
    finally:
        await websocket.close()
    return 0


async def run_shell(_args):
    websocket = await open_client()
    try:
        client = CDPClient(websocket)
        await client.call("Runtime.enable")
        print("Evaluate JavaScript in the game page. Empty line or Ctrl-D exits.")
        while True:
            try:
                expression = await asyncio.to_thread(input, "js> ")
            except EOFError:
                break
            if not expression.strip():
                break
            try:
                print_value(await client.evaluate(expression))
            except Exception as error:
                print(f"error: {error}")
    finally:
        await websocket.close()
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Script the nfsu2.xyz page over Chrome DevTools.")
    commands = parser.add_subparsers(dest="command", required=True)

    start_parser = commands.add_parser("start", help="attach to the debug port, optionally launching Chrome")
    start_parser.add_argument("--launch", action="store_true", help="start Chrome when the port is closed")
    start_parser.add_argument("--game", default=config.DEFAULT_GAME, choices=sorted(config.GAMES), help="game to open")
    start_parser.add_argument("--profile", default=None, help="Chrome profile directory (default: the game's)")
    start_parser.add_argument("--shim", action="store_true", help="inject bridge.js before navigating")
    start_parser.add_argument("--navigate", action="store_true", help="open the game URL")
    start_parser.add_argument("--wait", type=float, default=0.0, help="seconds to wait after navigating")
    start_parser.add_argument("--timeout", type=float, default=config.DEBUG_PORT_TIMEOUT, help="page wait timeout")
    start_parser.set_defaults(handler=start)

    eval_parser = commands.add_parser("eval", help="evaluate one JavaScript expression")
    eval_parser.add_argument("expression")
    eval_parser.set_defaults(handler=run_eval)

    console_parser = commands.add_parser("console", help="print console events for a while")
    console_parser.add_argument("-s", "--seconds", type=float, default=10.0)
    console_parser.add_argument("-f", "--filter", default="")
    console_parser.set_defaults(handler=run_console)

    hid_parser = commands.add_parser("hid", help="list HID devices and gamepads the page sees")
    hid_parser.set_defaults(handler=run_hid)

    doctor_parser = commands.add_parser("doctor", help="show page build, wheel storage and input devices")
    doctor_parser.set_defaults(handler=run_doctor)

    shot_parser = commands.add_parser("shot", help="save a PNG screenshot")
    shot_parser.add_argument("path")
    shot_parser.set_defaults(handler=run_shot)

    reload_parser = commands.add_parser("reload", help="reload the page")
    reload_parser.add_argument("--no-cache", action="store_true")
    reload_parser.set_defaults(handler=run_reload)

    shell_parser = commands.add_parser("shell", help="interactive JavaScript console")
    shell_parser.set_defaults(handler=run_shell)

    return parser


def main():
    args = build_parser().parse_args()
    return asyncio.run(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
