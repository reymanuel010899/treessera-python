"""The A2A JSON-RPC HTTP server (stdlib only).

Serves the agent card and health endpoint over GET, and dispatches
``message/send`` POSTs to the agent's payload handler. Kept deliberately thin
and dependency-free so an agent has no web-framework requirement.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agenttrust.config import WELL_KNOWN_CARD_PATH
from agenttrust.protocol import (
    A2A_METHOD,
    ProtocolError,
    payload_of_request,
    wrap_error,
    wrap_result,
)


class AgentServer(object):
    """Runs an agent's HTTP surface. ``card_fn() -> dict`` and
    ``dispatch_fn(payload) -> dict`` are supplied by the Agent."""

    def __init__(self, host, port, card_fn, dispatch_fn):
        # type: (str, int, object, object) -> None
        self._httpd = ThreadingHTTPServer((host, port), _make_handler(card_fn, dispatch_fn))
        self.host, self.port = self._httpd.server_address
        self.url = "http://%s:%d" % (self.host, self.port)
        self._thread = None

    def serve_forever(self):
        # type: () -> None
        self._httpd.serve_forever()

    def start_background(self):
        # type: () -> None
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def shutdown(self):
        # type: () -> None
        self._httpd.shutdown()


def _make_handler(card_fn, dispatch_fn):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, body):
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == WELL_KNOWN_CARD_PATH:
                return self._send(200, card_fn())
            if self.path == "/healthz":
                return self._send(200, {"status": "ok"})
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            except ValueError:
                return self._send(200, wrap_error(-32700, "parse error", None))
            request_id = body.get("id")
            if body.get("method") != A2A_METHOD:
                return self._send(200, wrap_error(-32601, "method not found: %r" % body.get("method"), request_id))
            payload = payload_of_request(body)
            try:
                result = dispatch_fn(payload)
            except ProtocolError as exc:
                return self._send(200, wrap_error(exc.code, exc.message, request_id))
            except Exception as exc:  # never leak a stack trace to the wire
                return self._send(200, wrap_error(-32603, "internal error: %s" % exc, request_id))
            return self._send(200, wrap_result(result, request_id))

    return Handler
