"""Entry point for the Windows DirectInput force-feedback server.

Run it directly with ``python t150_ffb_bridge.py``; the launcher starts it for
you as part of a normal session. The implementation lives in ``ffb_bridge/``.
"""

from ffb_bridge.bridge import main

if __name__ == "__main__":
    main()
