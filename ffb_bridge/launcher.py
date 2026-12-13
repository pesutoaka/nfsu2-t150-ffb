"""Starts the bridge, opens a game window and relays its force calls."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time

from . import browser, cdp, config


def _read_shim(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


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

    shim_source = _read_shim(config.SHIM_SCRIPT)

    print(f"[Launcher] Starting DirectInput FFB Bridge for {entry.url}...")
    bridge_process = subprocess.Popen([sys.executable, config.BRIDGE_SCRIPT])
    try:
        time.sleep(config.BRIDGE_STARTUP_DELAY)
        print("[Launcher] Opening standalone PWA window...")
        window_process = subprocess.Popen(browser.app_command(browser_path, entry.profile_dir))
        try:
            asyncio.run(cdp.relay(shim_source, window_process, entry.url))
            window_process.wait()
        except KeyboardInterrupt:
            pass
        finally:
            _shutdown(window_process)
    finally:
        print("[Launcher] Game window closed. Shutting down FFB Bridge...")
        _shutdown(bridge_process)
    return 0
