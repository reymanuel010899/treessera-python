"""The Tessera message vocabulary and its A2A/JSON-RPC envelope.

Tessera payloads ride *inside* the A2A transport: every call is a JSON-RPC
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
TASK_PROPOSAL = "task.proposal"
TASK_NEEDS_INPUT = "task.needs_input"
TASK_NEEDS_PERMISSION = "task.needs_permission"
TASK_NEEDS_APPROVAL = "task.needs_approval"
TASK_PROGRESS = "task.progress"
TASK_CONTINUE = "task.continue"
TRUST_CHALLENGE = "trust.challenge"
TRUST_PROOF = "trust.proof"

A2A_METHOD = "message/send"
A2A_EXTENSIONS_HEADER = "A2A-Extensions"


def _rid(prefix):
    # type: (str) -> str
    return "%s-%s" % (prefix, uuid.uuid4().hex)


def wrap_request(payload, request_id=None):
    # type: (dict, str) -> dict
    """Wrap a Tessera payload as an A2A ``message/send`` JSON-RPC request."""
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
    """Extract the Tessera payload from an inbound JSON-RPC request body."""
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


COLLABORATION_STATUSES = (
    TASK_NEEDS_INPUT,
    TASK_NEEDS_PERMISSION,
    TASK_NEEDS_APPROVAL,
    TASK_PROGRESS,
)


def validate_need(payload):
    # type: (dict) -> dict
    """Validate the stable collaboration envelope emitted by a provider."""
    if not isinstance(payload, dict) or payload.get("type") not in COLLABORATION_STATUSES:
        raise ProtocolError(-32602, "unsupported collaboration status")
    for field in ("task_id", "conversation_id", "reason"):
        if not isinstance(payload.get(field), str) or not payload[field]:
            raise ProtocolError(-32602, "collaboration need requires %s" % field)
    if payload["type"] == TASK_NEEDS_INPUT:
        missing = payload.get("missing_fields")
        if not isinstance(missing, list) or not missing or not all(
            isinstance(item, str) and item for item in missing
        ):
            raise ProtocolError(-32602, "task.needs_input requires missing_fields")
        schema = payload.get("input_schema")
        if not isinstance(schema, dict):
            raise ProtocolError(-32602, "task.needs_input requires input_schema")
    elif payload["type"] == TASK_NEEDS_PERMISSION:
        if not isinstance(payload.get("permission"), str) or not payload["permission"]:
            raise ProtocolError(-32602, "task.needs_permission requires permission")
    elif payload["type"] == TASK_NEEDS_APPROVAL:
        if not isinstance(payload.get("proposal"), dict):
            raise ProtocolError(-32602, "task.needs_approval requires proposal")
    elif payload["type"] == TASK_PROGRESS:
        progress = payload.get("progress")
        if not isinstance(progress, (int, float)) or not 0 <= progress <= 1:
            raise ProtocolError(-32602, "task.progress requires progress from 0 to 1")
    if "options" in payload and not isinstance(payload["options"], list):
        raise ProtocolError(-32602, "collaboration options must be a list")
    if "blocking" in payload and not isinstance(payload["blocking"], bool):
        raise ProtocolError(-32602, "collaboration blocking must be boolean")
    return payload
