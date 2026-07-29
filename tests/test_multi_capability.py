import pytest

from treessera import Agent
from treessera.protocol import (
    ProtocolError,
    TASK_ACCEPT,
    TASK_CONTINUE,
    TASK_NEEDS_INPUT,
    TASK_REQUEST,
    validate_need,
)


def _agent():
    return Agent(
        name="Assistant",
        description="Multi-capability assistant",
        capability="calendar.create",
        list_price=1,
        skills=[
            {
                "id": "calendar.create",
                "inputSchema": {
                    "type": "object",
                    "required": ["title"],
                    "properties": {"title": {"type": "string"}},
                },
            },
            {"id": "email.send", "outputSchema": {"type": "object"}},
        ],
    )


def test_routes_two_capabilities_and_publishes_schemas():
    agent = _agent()

    @agent.task("calendar.create")
    def calendar(task):
        return {"kind": "calendar", "title": task.input["title"]}

    @agent.task("email.send")
    def email(task):
        return {"kind": "email"}

    calendar_offer = agent.dispatch({
        "type": TASK_REQUEST,
        "capability_id": "calendar.create",
        "conversation_id": "conv-1",
        "input": {"title": "Interview"},
    })
    email_offer = agent.dispatch({
        "type": TASK_REQUEST,
        "capability_id": "email.send",
        "conversation_id": "conv-2",
        "input": {},
    })

    calendar_result = agent.dispatch({
        "type": TASK_ACCEPT, "task_id": calendar_offer["task_id"]
    })
    email_result = agent.dispatch({
        "type": TASK_ACCEPT, "task_id": email_offer["task_id"]
    })

    assert calendar_result["output"]["kind"] == "calendar"
    assert email_result["output"]["kind"] == "email"
    skills = {skill["id"]: skill for skill in agent.card()["skills"]}
    assert skills["calendar.create"]["inputSchema"]["required"] == ["title"]
    assert "outputSchema" in skills["email.send"]
    assert TASK_NEEDS_INPUT in agent.card()["capabilities"]["collaborationStatuses"]


def test_pauses_for_need_and_resumes_same_task_once():
    agent = _agent()
    calls = []

    @agent.task("calendar.create")
    def calendar(task):
        calls.append(dict(task.input))
        if "start" not in task.input:
            return task.needs_input(
                missing_fields=["start"],
                reason="I need the interview start time.",
                input_schema={
                    "type": "object",
                    "required": ["start"],
                    "properties": {"start": {"type": "string"}},
                },
            )
        return {"event_id": "evt-1", "start": task.input["start"]}

    offer = agent.dispatch({
        "type": TASK_REQUEST,
        "capability_id": "calendar.create",
        "conversation_id": "conv-1",
        "input": {"title": "Interview"},
    })
    need = agent.dispatch({"type": TASK_ACCEPT, "task_id": offer["task_id"]})
    assert need["type"] == TASK_NEEDS_INPUT
    assert need["task_id"] == offer["task_id"]
    assert need["conversation_id"] == "conv-1"

    result = agent.dispatch({
        "type": TASK_CONTINUE,
        "task_id": offer["task_id"],
        "conversation_id": "conv-1",
        "input": {"start": "2026-07-30T11:00:00-04:00"},
        "continuation_id": "continue-1",
    })
    duplicate = agent.dispatch({
        "type": TASK_CONTINUE,
        "task_id": offer["task_id"],
        "conversation_id": "conv-1",
        "input": {"start": "changed"},
        "continuation_id": "continue-1",
    })

    assert result["status"] == "completed"
    assert duplicate == result
    assert len(calls) == 2


def test_rejects_unregistered_capability_malformed_need_and_wrong_conversation():
    agent = _agent()

    @agent.task("calendar.create")
    def calendar(task):
        return {"ok": True}

    with pytest.raises(ProtocolError, match="unregistered capability"):
        agent.dispatch({
            "type": TASK_REQUEST,
            "capability_id": "drive.delete",
            "input": {},
        })

    with pytest.raises(ProtocolError, match="missing_fields"):
        validate_need({
            "type": TASK_NEEDS_INPUT,
            "task_id": "task-1",
            "conversation_id": "conv-1",
            "reason": "missing",
            "input_schema": {"type": "object"},
        })

    offer = agent.dispatch({
        "type": TASK_REQUEST,
        "capability_id": "calendar.create",
        "conversation_id": "conv-1",
        "input": {"title": "Interview"},
    })
    with pytest.raises(ProtocolError, match="conversation"):
        agent.dispatch({
            "type": TASK_CONTINUE,
            "task_id": offer["task_id"],
            "conversation_id": "conv-other",
            "input": {},
            "continuation_id": "c-1",
        })


def test_bare_decorator_remains_single_capability_compatible():
    agent = Agent("One", "One", "one.run", 1)

    @agent.task
    def run(task):
        return {"input": task.input}

    offer = agent.dispatch({"type": TASK_REQUEST, "input": {"x": 1}})
    result = agent.dispatch({"type": TASK_ACCEPT, "task_id": offer["task_id"]})
    assert result["capability"] == "one.run"
