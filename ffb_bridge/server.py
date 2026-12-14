"""HTTP endpoint that accepts force samples from the in-page shim."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, ports


class _CorsHandler(BaseHTTPRequestHandler):
    """Base handler carrying the permissive CORS answer the shim needs."""

    protocol_version = "HTTP/1.1"

    def _respond(self, status: int, body: bytes = b"OK") -> None:
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def log_message(self, format, *args) -> None:
        return


def _read_force_magnitude(handler) -> int:
    """Extract ``mag`` from a ``{"cmd": "force"}`` body, tolerating junk."""
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return 0
    try:
        payload = json.loads(handler.rfile.read(length).decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        print("[Bridge] Ignoring malformed force payload")
        return 0
    if not isinstance(payload, dict) or payload.get("cmd") != "force":
        return 0
    try:
        return int(payload.get("mag", 0))
    except (TypeError, ValueError):
        return 0


def build_handler(state, on_client=None):
    """Bind the shared force state into a per-request handler class."""

    class ForceHandler(_CorsHandler):
        def do_OPTIONS(self):
            self._respond(204, b"")

        def do_GET(self):
            self._respond(200)

        def do_POST(self):
            magnitude = _read_force_magnitude(self)
            if state.submit(magnitude) and on_client is not None:
                on_client()
            self._respond(200)

    return ForceHandler


def create_server(state, host: str = None, port: int = None, on_client=None):
    """Build the HTTP server, climbing to the next free port when one is busy."""
    handler = build_handler(state, on_client)
    bind_host = config.HOST if host is None else host
    bind_port = config.PORT if port is None else port
    tries = config.PORT_TRIES if config.AUTO_PORT else 1
    last_error = None
    for candidate in ports.candidates(bind_port, tries):
        try:
            return ThreadingHTTPServer((bind_host, candidate), handler)
        except OSError as error:
            last_error = error
    raise last_error
