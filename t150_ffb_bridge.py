"""Entry point for the Windows DirectInput force-feedback server.

Run it directly with ``python t150_ffb_bridge.py``; the launcher starts it for
you as part of a normal session. The implementation lives in ``t150_ffb/``.
"""

from t150_ffb.bridge import main

if __name__ == "__main__":
    main()
