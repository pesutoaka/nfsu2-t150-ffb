"""DirectInput bridge: force samples in over HTTP, wheel motor out.

The composition root. It names no wheel model: the device layer picks one from
the attached hardware and reports which profile it settled on.
"""

from __future__ import annotations

import threading

from . import config, ports
from .control import ForceActuator
from .server import create_server
from .state import ForceState
from .wheels.directinput import DirectInputForceFeedbackWheel


def _announce_client() -> None:
    print("[Bridge] Chrome connected!")


def main() -> None:
    state = ForceState()
    wheel = DirectInputForceFeedbackWheel()
    print(
        f"[Bridge] Wheel profile: {wheel.profile.display_name} "
        f"(force range +/-{wheel.profile.max_force})"
    )
    server = create_server(state, on_client=_announce_client)
    port = server.server_address[1]
    ports.write_port(config.PORT_FILE, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    if port != config.PORT:
        print(f"[Bridge] Port {config.PORT} is busy; using {port} instead.")
    print(f"[Bridge] Listening on http://{config.HOST}:{port} ...")

    actuator = ForceActuator(wheel, state)
    try:
        actuator.run()
    except KeyboardInterrupt:
        print("\n[Bridge] Stopping...")
    finally:
        actuator.stop()
        wheel.close()
        server.shutdown()
        ports.clear_port(config.PORT_FILE)
