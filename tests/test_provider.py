"""Provider dispatch, exercised directly (no network)."""

import pytest

from agenttrust.identity import principal_matches_pubkey, verify_signature
from agenttrust.protocol import (
    ProtocolError,
    TASK_ACCEPT,
    TASK_COUNTER,
    TASK_OFFER,
    TASK_REQUEST,
    TASK_RESULT,
    TRUST_CHALLENGE,
    TRUST_PROOF,
)
from agenttrust.provider import Agent


def make_agent():
    a = Agent(name="Terraform Bot", description="d", capability="terraform.generate",
              list_price=45, min_price=30)

    @a.task
    def handle(task):
        task.add_artifact("main.tf", "resource {}")
        return {"input_seen": task.input, "ok": True}

    return a


def test_request_returns_offer_with_task_id():
    a = make_agent()
    offer = a.dispatch({"type": TASK_REQUEST, "input": {"provider": "aws"}})
    assert offer["type"] == TASK_OFFER
    assert offer["price"] == 45
    assert offer["task_id"]


def test_full_request_accept_flow_runs_handler_and_returns_evidence():
    a = make_agent()
    offer = a.dispatch({"type": TASK_REQUEST, "input": {"provider": "gcp"}})
    result = a.dispatch({"type": TASK_ACCEPT, "task_id": offer["task_id"]})
    assert result["type"] == TASK_RESULT
    assert result["output"]["input_seen"] == {"provider": "gcp"}
    assert "main.tf" in result["evidence"]["artifact_hashes"]


def test_counter_above_reserve_is_honored():
    a = make_agent()
    offer = a.dispatch({"type": TASK_REQUEST, "input": {}})
    resp = a.dispatch({"type": TASK_COUNTER, "task_id": offer["task_id"], "proposed_price": 35})
    assert resp["price"] == 35


def test_accept_unknown_task_is_rejected():
    a = make_agent()
    with pytest.raises(ProtocolError):
        a.dispatch({"type": TASK_ACCEPT, "task_id": "nope"})


def test_accept_is_single_use():
    a = make_agent()
    offer = a.dispatch({"type": TASK_REQUEST, "input": {}})
    a.dispatch({"type": TASK_ACCEPT, "task_id": offer["task_id"]})
    with pytest.raises(ProtocolError):
        a.dispatch({"type": TASK_ACCEPT, "task_id": offer["task_id"]})


def test_challenge_produces_valid_proof():
    a = make_agent()
    proof = a.dispatch({"type": TRUST_CHALLENGE, "nonce": "abc123"})
    assert proof["type"] == TRUST_PROOF
    assert proof["principal_id"] == a.principal_id
    assert principal_matches_pubkey(proof["principal_id"], proof["public_key"])
    assert verify_signature(proof["public_key"], b"abc123", proof["signature"])


def test_challenge_requires_nonce():
    a = make_agent()
    with pytest.raises(ProtocolError):
        a.dispatch({"type": TRUST_CHALLENGE})


def test_unknown_payload_type_rejected():
    a = make_agent()
    with pytest.raises(ProtocolError):
        a.dispatch({"type": "task.nonsense"})


def test_run_without_handler_raises():
    a = Agent(name="x", description="d", capability="c", list_price=1)
    with pytest.raises(RuntimeError):
        a.run(port=0)
