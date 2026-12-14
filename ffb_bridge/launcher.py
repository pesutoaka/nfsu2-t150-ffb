"""Starts the bridge, opens a game window and relays its force calls."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys

from . import browser, cdp, config, ports

_BRIDGE_URL_LINE = re.compile(r"const BRIDGE_URL = '[^']*';")


def _shim_source(url: str) -> str:
    """Read the shim and point its fallback URL at the port the bridge really opened."""
    with open(config.SHIM_SCRIPT, "r", encoding="utf-8") as handle:
        source = handle.read()
    return _BRIDGE_URL_LINE.sub(f"const BRIDGE_URL = '{url}';", source, count=1)


def _shutdown(process: subprocess.Popen) -> None:
    """Stop a child process, forcing it if it ignores the polite request."""
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=config.BRIDGE_SHUTDOWN_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _bridge_port() -> int:
    """Port the started bridge published, or the configured one when it said nothing."""
    port = ports.wait_for_port(
        config.PORT_FILE, config.BRIDGE_STARTUP_DELAY + config.BRIDGE_PORT_TIMEOUT
    )
    if port:
        return port
    print(f"[Launcher] WARNING: the bridge published no port; assuming {config.PORT}.")
    return config.PORT


def main(game: str = config.DEFAULT_GAME) -> int:
    entry = config.GAMES.get(game)
    if entry is None:
        print(f"Error: unknown game '{game}'. Choose one of: {', '.join(sorted(config.GAMES))}.")
        return 1

    required = (config.BRIDGE_SCRIPT, config.SHIM_SCRIPT)
    missing = [os.path.basename(path) for path in required if not os.path.exists(path)]
    if missing:
        print(f"Error: missing {', '.join(missing)} in {config.BASE_DIR}.")
        return 1

    browser_path = browser.find_browser()
    if browser_path is None:
        print("Error: Could not find Google Chrome or Microsoft Edge.")
        return 1

    if cdp.port_open():
        print(
            f"Error: {config.HOST}:{config.DEBUG_PORT} is already in use. "
            "Close the other Chrome window or debugger, then start again."
        )
        return 1

    print(f"[Launcher] Starting DirectInput FFB Bridge for {entry.url}...")
    ports.clear_port(config.PORT_FILE)
    bridge_process = subprocess.Popen([sys.executable, config.BRIDGE_SCRIPT])
    try:
        bridge_port = _bridge_port()
        shim_source = _shim_source(f"http://{config.HOST}:{bridge_port}{config.FORCE_PATH}")
        print("[Launcher] Opening standalone PWA window...")
        window_process = subprocess.Popen(browser.app_command(browser_path, entry.profile_dir))
        try:
            asyncio.run(cdp.relay(shim_source, window_process, entry.url, port=bridge_port))
            window_process.wait()
        except KeyboardInterrupt:
            pass
        finally:
            _shutdown(window_process)
    finally:
        print("[Launcher] Game window closed. Shutting down FFB Bridge...")
        _shutdown(bridge_process)
        ports.clear_port(config.PORT_FILE)
    return 0
