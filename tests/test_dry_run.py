import pytest

from treessera import Agent
from treessera.client import Client, ClientError, RemoteAgent
from treessera.protocol import TASK_ACCEPT, TASK_OFFER, TASK_PROPOSAL, wrap_result


def test_provider_preview_uses_separate_renderer_and_performs_no_side_effect():
    agent = Agent("Calendar", "Calendar", "calendar.create", 1)
    effects = []

    @agent.task
    def execute(task):
        effects.append(task.input)
        return {"event_id": "evt-1"}

    @agent.preview("calendar.create")
    def preview(task):
        return {
            "summary": task.input["title"],
            "start": task.input["start"],
        }

    offer = agent.dispatch({
        "type": "task.request",
        "capability_id": "calendar.create",
        "input": {"title": "Interview", "start": "2026-07-30T11:00:00-04:00"},
    })
    proposal = agent.dispatch({
        "type": TASK_ACCEPT,
        "task_id": offer["task_id"],
        "dry_run": True,
    })

    assert proposal["type"] == TASK_PROPOSAL
    assert proposal["effect"]["summary"] == "Interview"
    assert effects == []

    result = agent.dispatch({"type": TASK_ACCEPT, "task_id": offer["task_id"]})
    assert result["status"] == "completed"
    assert len(effects) == 1


def test_preview_fails_closed_without_renderer():
    agent = Agent("Calendar", "Calendar", "calendar.create", 1)

    @agent.task
    def execute(task):
        return {"event_id": "evt-1"}

    offer = agent.dispatch({"type": "task.request", "input": {}})
    with pytest.raises(Exception, match="preview renderer"):
        agent.dispatch({
            "type": TASK_ACCEPT,
            "task_id": offer["task_id"],
            "dry_run": True,
        })


def test_client_preview_sends_dry_run_and_validates_schema(monkeypatch):
    agent = RemoteAgent({
        "name": "Calendar",
        "url": "https://agent.example",
        "skills": [{
            "id": "calendar.create",
            "inputSchema": {
                "type": "object",
                "required": ["title"],
                "properties": {"title": {"type": "string"}},
            },
        }],
    })
    client = Client()
    seen = []

    def call(_agent, payload):
        seen.append(payload)
        if payload["type"] == "task.request":
            return wrap_result({
                "type": TASK_OFFER,
                "task_id": "task-1",
                "capability_id": "calendar.create",
                "price": 1,
                "currency": "USD",
            }, "req-1")
        return wrap_result({
            "type": TASK_PROPOSAL,
            "task_id": "task-1",
            "capability_id": "calendar.create",
            "status": "previewed",
            "effect": {"summary": "Interview"},
        }, "req-2")

    monkeypatch.setattr(client, "_call", call)
    proposal = client.preview(
        agent, {"title": "Interview"}, capability_id="calendar.create"
    )

    assert proposal["type"] == TASK_PROPOSAL
    assert seen[1]["dry_run"] is True

    with pytest.raises(ClientError, match="title"):
        client.preview(agent, {}, capability_id="calendar.create")
