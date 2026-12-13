"""Application plumbing and tuning shared by the launcher, the bridge and the shim.

Deliberately model-free: anything that differs between wheels lives in
:mod:`ffb_bridge.wheels.profile` instead, so this file does not change when a
new wheel is supported.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BRIDGE_SCRIPT = os.path.join(BASE_DIR, "t150_ffb_bridge.py")
SHIM_SCRIPT = os.path.join(BASE_DIR, "bridge.js")


@dataclass(frozen=True)
class Game:
    """One playable page: the URL the shim runs on, and the Chrome profile it keeps."""

    key: str
    url: str
    profile_dir: str


GAME_URL = "https://nfsu2.xyz"
GAME_URL_MW = "https://nfsrevived.com/mw/"

PROFILE_DIR = os.path.join(BASE_DIR, ".browser_profile")
PROFILE_DIR_MW = os.path.join(BASE_DIR, ".browser_profile_mw")

# One Chrome profile per game, so each site's wheel permission is granted once.
GAMES = {
    "nfsu2": Game("nfsu2", GAME_URL, PROFILE_DIR),
    "nfsmw": Game("nfsmw", GAME_URL_MW, PROFILE_DIR_MW),
}
DEFAULT_GAME = "nfsu2"

# The bridge listens here; the CDP relay and bridge.js both post force samples.
HOST = "127.0.0.1"
PORT = 8765
FORCE_PATH = "/ffb"

# Name of the CDP binding that bridge.js calls. Kept in sync with bridge.js.
BINDING_NAME = "__ffbSend"

# Chrome/Edge remote debugging (used by the launcher only).
DEBUG_PORT = 9222
DEBUG_PORT_TIMEOUT = 10.0
DEBUG_PORT_POLL = 0.25
SHIM_VERIFY_TIMEOUT = 15.0
SHIM_VERIFY_POLL = 0.25
RELAY_POLL_TIMEOUT = 0.5
HTTP_TIMEOUT = 1.0

# Force feedback shaping.
FORCE_HOLD_WINDOW = 0.035      # hold the last force across gaps between game frames
FORCE_REFRESH_INTERVAL = 0.15  # re-send a live force so DirectInput never drops it
TICK_INTERVAL = 0.016          # actuator loop period

# Process orchestration.
BRIDGE_STARTUP_DELAY = 1.5
BRIDGE_SHUTDOWN_TIMEOUT = 3.0
