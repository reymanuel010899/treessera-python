import pytest

from treessera.client import Client, ClientError, RemoteAgent
from treessera.protocol import TASK_OFFER, TASK_REQUEST, payload_of_request, wrap_result


def _remote():
    return RemoteAgent({
        "name": "Assistant",
        "url": "https://agent.example/a2a",
        "skills": [{
            "id": "calendar.create",
            "inputSchema": {
                "type": "object",
                "required": ["title"],
                "properties": {"title": {"type": "string", "minLength": 1}},
                "additionalProperties": False,
            },
        }],
    })


def test_negotiate_sends_capability_and_validates_input_before_transport(monkeypatch):
    client = Client()
    agent = _remote()
    seen = []

    def call(_agent, payload):
        seen.append(payload)
        return wrap_result({
            "type": TASK_OFFER,
            "task_id": "task-1",
            "capability": "calendar.create",
            "price": 1,
            "currency": "USD",
        }, "req-1")

    monkeypatch.setattr(client, "_call", call)
    offer = client.negotiate(
        agent, {"title": "Interview"}, capability_id="calendar.create"
    )

    assert offer["task_id"] == "task-1"
    assert seen[0]["type"] == TASK_REQUEST
    assert seen[0]["capability_id"] == "calendar.create"

    with pytest.raises(ClientError, match="title"):
        client.negotiate(agent, {}, capability_id="calendar.create")
    assert len(seen) == 1


def test_unknown_capability_fails_before_transport(monkeypatch):
    client = Client()
    agent = _remote()
    monkeypatch.setattr(
        client, "_call", lambda *_: pytest.fail("transport must not run")
    )
    with pytest.raises(ClientError, match="not declared"):
        client.negotiate(agent, {}, capability_id="email.send")
