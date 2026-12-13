"""Entry point: play nfsu2.xyz in an app window with real force feedback.

Run ``python launch_nfsu2_ffb.py`` (or ``Launch_NFSU2.bat``). The
implementation lives in ``ffb_bridge/launcher.py``.
"""

import sys

from ffb_bridge.launcher import main

if __name__ == "__main__":
    sys.exit(main("nfsu2"))
