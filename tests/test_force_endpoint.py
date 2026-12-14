"""The local force endpoint the shim and the CDP relay post to."""

import http.client
import json
import socket
import threading
import time
import unittest

from ffb_bridge import config
from ffb_bridge.server import create_server
from ffb_bridge.state import ForceState


class ForceEndpointTest(unittest.TestCase):
    def setUp(self):
        self.state = ForceState()
        self.client_contacts = 0
        self.server = create_server(self.state, port=0, on_client=self._count_client)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.host, self.port = self.server.server_address[:2]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _count_client(self):
        self.client_contacts += 1

    def request(self, method, body=None, path=config.FORCE_PATH, headers=None):
        connection = http.client.HTTPConnection(self.host, self.port, timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def post_force(self, magnitude):
        body = json.dumps({"cmd": "force", "mag": magnitude})
        return self.request("POST", body=body, headers={"Content-Type": "application/json"})

    def test_force_sample_reaches_the_state(self):
        status, _headers, body = self.post_force(1234)

        self.assertEqual(status, 200)
        self.assertEqual(body, b"OK")
        self.assertEqual(self.state.target(), 1234)

    def test_first_contact_is_announced_once(self):
        self.post_force(100)
        self.post_force(200)

        self.assertEqual(self.client_contacts, 1)
        self.assertEqual(self.state.target(), 200)

    def test_malformed_payload_is_accepted_and_treated_as_zero(self):
        self.post_force(1234)
        status, _headers, _body = self.request("POST", body="{not json")

        self.assertEqual(status, 200)
        time.sleep(config.FORCE_HOLD_WINDOW + 0.02)
        self.assertEqual(self.state.target(), 0)

    def test_unknown_command_is_treated_as_zero(self):
        status, _headers, _body = self.request(
            "POST", body=json.dumps({"cmd": "something-else", "mag": 500})
        )

        self.assertEqual(status, 200)
        time.sleep(config.FORCE_HOLD_WINDOW + 0.02)
        self.assertEqual(self.state.target(), 0)

    def test_options_preflight_answers_with_cors_and_no_body(self):
        status, headers, body = self.request("OPTIONS")

        self.assertEqual(status, 204)
        self.assertEqual(body, b"")
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        self.assertEqual(headers["Access-Control-Allow-Private-Network"], "true")

    def test_get_is_accepted(self):
        status, _headers, body = self.request("GET")

        self.assertEqual(status, 200)
        self.assertEqual(body, b"OK")


@unittest.skipUnless(config.AUTO_PORT, "auto port is off in .env")
class BusyPortTest(unittest.TestCase):
    def test_a_busy_port_moves_the_server_to_the_next_one(self):
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind((config.HOST, 0))
        blocker.listen(1)
        busy = blocker.getsockname()[1]
        self.addCleanup(blocker.close)

        server = create_server(ForceState(), port=busy)
        self.addCleanup(server.server_close)

        self.assertNotEqual(server.server_address[1], busy)


if __name__ == "__main__":
    unittest.main()
