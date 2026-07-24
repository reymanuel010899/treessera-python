"""The AgentTrust message vocabulary and its A2A/JSON-RPC envelope.

AgentTrust payloads ride *inside* the A2A transport: every call is a JSON-RPC
``message/send`` whose message carries a single ``data`` part, and the payload's
``type`` discriminates it. This module owns the constants and the (un)wrapping
so the rest of the SDK — and any third party — never hand-rolls the envelope.
"""

import uuid

# -- payload types (the negotiation + trust vocabulary) ----------------------

TASK_REQUEST = "task.request"
TASK_OFFER = "task.offer"
TASK_COUNTER = "task.counter"
TASK_ACCEPT = "task.accept"
TASK_RESULT = "task.result"
TRUST_CHALLENGE = "trust.challenge"
TRUST_PROOF = "trust.proof"

A2A_METHOD = "message/send"
A2A_EXTENSIONS_HEADER = "A2A-Extensions"


def _rid(prefix):
    # type: (str) -> str
    return "%s-%s" % (prefix, uuid.uuid4().hex)


def wrap_request(payload, request_id=None):
    # type: (dict, str) -> dict
    """Wrap an AgentTrust payload as an A2A ``message/send`` JSON-RPC request."""
    return {
        "jsonrpc": "2.0",
        "id": request_id or _rid("req"),
        "method": A2A_METHOD,
        "params": {"message": {
            "kind": "message",
            "messageId": _rid("msg"),
            "role": "user",
            "parts": [{"kind": "data", "data": payload}],
        }},
    }


def wrap_result(payload, request_id):
    # type: (dict, object) -> dict
    """Wrap a handler's payload as a JSON-RPC result message."""
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "kind": "message",
            "messageId": _rid("msg"),
            "role": "agent",
            "parts": [{"kind": "data", "data": payload}],
        },
    }


def wrap_error(code, message, request_id):
    # type: (int, str, object) -> dict
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def data_part(message):
    # type: (dict) -> dict
    """Pull the single ``data`` part out of an A2A message (request or result)."""
    for part in (message or {}).get("parts") or []:
        if isinstance(part, dict) and part.get("kind") == "data":
            data = part.get("data")
            if isinstance(data, dict):
                return data
    return {}


def payload_of_request(body):
    # type: (dict) -> dict
    """Extract the AgentTrust payload from an inbound JSON-RPC request body."""
    message = ((body or {}).get("params") or {}).get("message") or {}
    return data_part(message)


def payload_of_result(envelope):
    # type: (dict) -> dict
    """Extract the payload from a JSON-RPC response envelope."""
    return data_part((envelope or {}).get("result") or {})


class ProtocolError(Exception):
    """A malformed or unsupported request; carries a JSON-RPC error code."""

    def __init__(self, code, message):
        # type: (int, str) -> None
        super(ProtocolError, self).__init__(message)
        self.code = code
        self.message = message
