"""Minimal Chrome DevTools Protocol client: attach, inject, relay, disconnect."""

from __future__ import annotations

import asyncio
import http.client
import json
import time
import urllib.request

import websockets

from . import config


class CDPSession:
    """One websocket connection to a page target, with id-matched calls."""

    def __init__(self, websocket):
        self._websocket = websocket
        self._last_id = 0

    async def call(self, method: str, params: dict = None) -> dict:
        """Send a command and wait for the reply carrying its id."""
        self._last_id += 1
        message_id = self._last_id
        payload = {"id": message_id, "method": method}
        if params:
            payload["params"] = params
        await self._websocket.send(json.dumps(payload))
        while True:
            data = json.loads(await self._websocket.recv())
            if data.get("id") == message_id:
                return data

    async def shim_active(self) -> bool:
        """True when the injected script set its marker in the page."""
        reply = await self.call("Runtime.evaluate", {
            "expression": "window.__ffbShim === true",
            "returnByValue": True,
        })
        remote = reply.get("result", {}).get("result", {})
        return remote.get("value") is True

    async def wait_for_shim(self, timeout: float = config.SHIM_VERIFY_TIMEOUT) -> bool:
        """Poll for the shim marker; the page may take a moment to start."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if await self.shim_active():
                return True
            await asyncio.sleep(config.SHIM_VERIFY_POLL)
        return False

    async def install_shim(self, source: str, url: str = config.GAME_URL) -> bool:
        """Expose the binding, inject the shim and open the game; True when it ran."""
        await self.call("Page.enable")
        await self.call("Runtime.enable")
        await self.call("Runtime.addBinding", {"name": config.BINDING_NAME})
        await self.call("Page.addScriptToEvaluateOnNewDocument", {"source": source})
        await self.call("Page.navigate", {"url": url})
        if await self.wait_for_shim():
            return True
        print("[Launcher] WARNING: the shim did not run at page start; injecting it into the running page.")
        await self.call("Runtime.evaluate", {"expression": source})
        return await self.wait_for_shim()


class ForceRelay:
    """Forwards binding payloads to the local bridge, reconnecting on failure."""

    def __init__(self, host: str = config.HOST, port: int = config.PORT):
        self._address = (host, port)
        self._connection = None

    def send(self, payload: bytes) -> bool:
        """POST one payload; returns ``False`` if the bridge was unreachable."""
        if self._connection is None:
            self._connection = http.client.HTTPConnection(*self._address, timeout=config.HTTP_TIMEOUT)
        try:
            self._connection.request(
                "POST",
                config.FORCE_PATH,
                body=payload,
                headers={"Content-Length": str(len(payload))},
            )
            self._connection.getresponse().read()
            return True
        except (OSError, http.client.HTTPException):
            self._connection.close()
            self._connection = None
            return False


def port_open(host: str = None, port: int = None) -> bool:
    """True when something already answers on the debug port."""
    address = config.HOST if host is None else host
    number = config.DEBUG_PORT if port is None else port
    url = f"http://{address}:{number}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=config.HTTP_TIMEOUT):
            return True
    except OSError:
        return False


def _read_page_target():
    """Return the websocket URL of the first debuggable page, if any."""
    url = f"http://{config.HOST}:{config.DEBUG_PORT}/json"
    try:
        with urllib.request.urlopen(url, timeout=config.HTTP_TIMEOUT) as response:
            targets = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    for target in targets:
        if target.get("type") == "page" and target.get("webSocketDebuggerUrl"):
            return target["webSocketDebuggerUrl"]
    return None


async def _wait_for_page(timeout: float = config.DEBUG_PORT_TIMEOUT):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        target = _read_page_target()
        if target:
            return target
        await asyncio.sleep(config.DEBUG_PORT_POLL)
    return None


def _relay_event(raw: str, relay: ForceRelay) -> None:
    """Pass a ``Runtime.bindingCalled`` payload to the bridge; ignore the rest."""
    try:
        message = json.loads(raw)
    except ValueError:
        return
    if message.get("method") != "Runtime.bindingCalled":
        return
    params = message.get("params", {})
    if params.get("name") != config.BINDING_NAME:
        return
    relay.send(params.get("payload", "{}").encode("utf-8"))


async def relay(shim_source: str, browser_process, url: str = config.GAME_URL, port: int = None) -> None:
    """Inject the shim into the game at ``url`` and relay its calls until the window closes."""
    target = await _wait_for_page()
    if target is None:
        print(f"[Launcher] ERROR: Could not connect to browser debug port {config.DEBUG_PORT}.")
        return

    force_relay = ForceRelay(port=config.PORT if port is None else port)
    async with websockets.connect(target) as websocket:
        active = await CDPSession(websocket).install_shim(shim_source, url)
        if active:
            print("[Launcher] FFB shim active in the game page.")
        else:
            print("[Launcher] ERROR: the FFB shim is not running in the game page; force feedback will stay off.")
        print(f"[Launcher] Direct CDP IPC bridge active -> Navigating to {url}")
        while browser_process.poll() is None:
            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=config.RELAY_POLL_TIMEOUT)
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed:
                break
            _relay_event(raw, force_relay)
