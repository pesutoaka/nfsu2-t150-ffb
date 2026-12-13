"""Entry point: play nfsrevived.com/mw/ in an app window with real force feedback.

Run ``python launch_nfsmw_ffb.py`` (or ``Launch_NFSMW.bat``). The
implementation lives in ``ffb_bridge/launcher.py``.
"""

import sys

from ffb_bridge.launcher import main

if __name__ == "__main__":
    sys.exit(main("nfsmw"))
