"""Application plumbing and tuning shared by the launcher, the bridge and the shim.

Deliberately model-free: anything that differs between wheels lives in
:mod:`ffb_bridge.wheels.profile` instead, so this file does not change when a
new wheel is supported.

Every setting comes from an environment variable. ``.env`` in the project root
fills the gaps, so a normal run needs no shell setup. See ``.env.example``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BRIDGE_SCRIPT = os.path.join(BASE_DIR, "t150_ffb_bridge.py")
SHIM_SCRIPT = os.path.join(BASE_DIR, "bridge.js")

ENV_FILE = os.path.join(BASE_DIR, ".env")

# The bridge writes the port it bound here so the launcher can address it.
PORT_FILE = os.path.join(BASE_DIR, ".ffb_port")


def _read_env_file(path: str) -> dict:
    """Return the ``KEY=VALUE`` pairs of a dotenv file, ``{}`` when it is missing."""
    values = {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError:
        return values
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values


_ENV = _read_env_file(ENV_FILE)


def _setting(name: str, default) -> str:
    """Value from the shell, else from ``.env``, else ``default``."""
    if os.environ.get(name):
        return os.environ[name]
    return _ENV.get(name) or str(default)


def _flag(name: str, default: bool) -> bool:
    """Boolean setting; ``0``, ``false`` and ``no`` are off."""
    return _setting(name, "1" if default else "0").strip().lower() not in ("0", "false", "no", "off")


@dataclass(frozen=True)
class Game:
    """One playable page: the URL the shim runs on, and the Chrome profile it keeps."""

    key: str
    url: str
    profile_dir: str


GAME_URL = _setting("FFB_GAME_URL_NFSU2", "https://nfsu2.xyz")
GAME_URL_MW = _setting("FFB_GAME_URL_NFSMW", "https://nfsrevived.com/mw/")

PROFILE_DIR = os.path.join(BASE_DIR, ".browser_profile")
PROFILE_DIR_MW = os.path.join(BASE_DIR, ".browser_profile_mw")

# One Chrome profile per game, so each site's wheel permission is granted once.
GAMES = {
    "nfsu2": Game("nfsu2", GAME_URL, PROFILE_DIR),
    "nfsmw": Game("nfsmw", GAME_URL_MW, PROFILE_DIR_MW),
}
DEFAULT_GAME = _setting("FFB_DEFAULT_GAME", "nfsu2")

# The bridge listens here; the CDP relay and bridge.js both post force samples.
HOST = _setting("FFB_HOST", "127.0.0.1")
PORT = int(_setting("FFB_PORT", 8765))
FORCE_PATH = _setting("FFB_FORCE_PATH", "/ffb")

# A busy port is not an error: the bridge climbs to the next free one.
AUTO_PORT = _flag("FFB_AUTO_PORT", True)
PORT_TRIES = int(_setting("FFB_PORT_TRIES", 20))
BRIDGE_PORT_TIMEOUT = 3.0

# Name of the CDP binding that bridge.js calls. Kept in sync with bridge.js.
BINDING_NAME = "__ffbSend"

# Browser launch. An empty FFB_BROWSER means "search the usual install paths".
BROWSER = _setting("FFB_BROWSER", "")
BROWSER_ARGS = _setting("FFB_BROWSER_ARGS", "")

# Chrome/Edge remote debugging (used by the launcher only).
DEBUG_PORT = int(_setting("FFB_DEBUG_PORT", 9222))
DEBUG_PORT_TIMEOUT = 10.0
DEBUG_PORT_POLL = 0.25
SHIM_VERIFY_TIMEOUT = 15.0
SHIM_VERIFY_POLL = 0.25
RELAY_POLL_TIMEOUT = 0.5
HTTP_TIMEOUT = 1.0

# Force feedback shaping.
FORCE_HOLD_WINDOW = float(_setting("FFB_FORCE_HOLD_WINDOW", 0.035))
FORCE_REFRESH_INTERVAL = float(_setting("FFB_FORCE_REFRESH_INTERVAL", 0.15))
TICK_INTERVAL = float(_setting("FFB_TICK_INTERVAL", 0.016))

# Process orchestration.
BRIDGE_STARTUP_DELAY = 1.5
BRIDGE_SHUTDOWN_TIMEOUT = 3.0
