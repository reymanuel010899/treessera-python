"""Broker execution evidence is consumed as opaque authoritative data."""

import pytest

from treessera.evidence import consume_execution_attestation


def _attestation():
    return {
        "attestation_id": "att-1",
        "task_id": "task-1",
        "user_principal_id": "user:alice",
        "agent_principal_id": "agent:calendar",
        "credential_id": "credential:google",
        "capability_id": "calendar.create",
        "approved_payload_hash": "a" * 64,
        "provider_receipt": {
            "provider": "google",
            "provider_id": "evt-1",
        },
        "idempotency_key": "idem-1",
        "executed_at": 1_700_000_000,
        "outcome": "completed",
        "broker_key_id": "broker-key-1",
        "material_hashes": {"summary": "b" * 64},
        "signature": "c2lnbmF0dXJl",
    }


def test_consumer_accepts_and_detaches_broker_attestation():
    source = _attestation()
    consumed = consume_execution_attestation(source)
    source["provider_receipt"]["provider_id"] = "tampered"

    assert consumed["provider_receipt"]["provider_id"] == "evt-1"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value.pop("signature"),
        lambda value: value.update({"provider_receipt": "evt-1"}),
        lambda value: value.update({"executed_at": "now"}),
        lambda value: value.update({"material_hashes": []}),
        lambda value: value.update({"agent_authored": True}),
    ],
)
def test_consumer_rejects_unknown_or_incomplete_shapes(mutate):
    value = _attestation()
    mutate(value)

    with pytest.raises(ValueError):
        consume_execution_attestation(value)
