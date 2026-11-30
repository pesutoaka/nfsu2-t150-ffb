"""DirectInput bridge: force samples in over HTTP, wheel motor out."""

from __future__ import annotations

import threading

from . import config
from .control import ForceActuator
from .server import create_server
from .state import ForceState
from .wheel import ForceFeedbackWheel


def _announce_client() -> None:
    print("[Bridge] Chrome connected!")


def main() -> None:
    state = ForceState()
    wheel = ForceFeedbackWheel()
    server = create_server(state, on_client=_announce_client)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[Bridge] Listening on http://{config.HOST}:{config.PORT} ...")

    actuator = ForceActuator(wheel, state)
    try:
        actuator.run()
    except KeyboardInterrupt:
        print("\n[Bridge] Stopping...")
    finally:
        actuator.stop()
        wheel.close()
        server.shutdown()
