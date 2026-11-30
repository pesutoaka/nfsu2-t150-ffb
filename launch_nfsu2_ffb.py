"""Entry point: play nfsu2.xyz in an app window with T150 force feedback.

Run ``python launch_nfsu2_ffb.py`` (or ``Launch_NFSU2.bat``). The
implementation lives in ``t150_ffb/launcher.py``.
"""

import sys

from t150_ffb.launcher import main

if __name__ == "__main__":
    sys.exit(main())
