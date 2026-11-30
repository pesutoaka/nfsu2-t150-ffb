"""Configuration shared by the launcher, the bridge and the shim.

Everything the launcher and the bridge must agree on lives here so the values
are defined once instead of being repeated in each script.
"""

from __future__ import annotations

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BRIDGE_SCRIPT = os.path.join(BASE_DIR, "t150_ffb_bridge.py")
SHIM_SCRIPT = os.path.join(BASE_DIR, "bridge.js")
PROFILE_DIR = os.path.join(BASE_DIR, ".browser_profile")

GAME_URL = "https://nfsu2.xyz"

# The bridge listens here; the CDP relay and bridge.js both post force samples.
HOST = "127.0.0.1"
PORT = 8765
FORCE_PATH = "/ffb"

# Name of the CDP binding that bridge.js calls. Kept in sync with bridge.js.
BINDING_NAME = "__t150Send"

# Chrome/Edge remote debugging (used by the launcher only).
DEBUG_PORT = 9222
DEBUG_PORT_TIMEOUT = 10.0
DEBUG_PORT_POLL = 0.25
RELAY_POLL_TIMEOUT = 0.5
HTTP_TIMEOUT = 1.0

# Force feedback shaping.
MAX_FORCE = 10_000
FORCE_HOLD_WINDOW = 0.035      # hold the last force across gaps between game frames
FORCE_REFRESH_INTERVAL = 0.15  # re-send a live force so DirectInput never drops it
TICK_INTERVAL = 0.016          # actuator loop period
SELF_TEST_FORCE = 4500         # right/left kick that confirms the wheel is wired up

# Process orchestration.
BRIDGE_STARTUP_DELAY = 1.5
BRIDGE_SHUTDOWN_TIMEOUT = 3.0
