"""Evidence — the machine-checkable proof that a task result is real.

A result carries evidence (artifact hashes, self-checks) so an independent
verification service can confirm it before it counts toward reputation. This is
what makes Tessera reputation *provable* rather than self-reported.
"""

import hashlib
import json

import uuid


def sha256_hex(data):
    # type: (object) -> str
    if isinstance(data, str):
        data = data.encode("utf-8")
    elif not isinstance(data, (bytes, bytearray)):
        data = str(data).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


_ATTESTATION_FIELDS = {
    "attestation_id",
    "task_id",
    "user_principal_id",
    "agent_principal_id",
    "credential_id",
    "capability_id",
    "approved_payload_hash",
    "provider_receipt",
    "idempotency_key",
    "executed_at",
    "outcome",
    "broker_key_id",
    "material_hashes",
    "signature",
}


def consume_execution_attestation(value):
    """Validate and copy broker-authored evidence without re-authoring it.

    Signature verification remains the verifier's responsibility because the
    SDK intentionally has no broker signing keys. This consumer only accepts
    the authoritative shape and returns a detached JSON value.
    """
    if not isinstance(value, dict):
        raise ValueError("execution attestation must be an object")
    if set(value) != _ATTESTATION_FIELDS:
        raise ValueError("execution attestation has an unsupported shape")
    for field in _ATTESTATION_FIELDS - {
        "provider_receipt",
        "executed_at",
        "material_hashes",
    }:
        if not isinstance(value.get(field), str) or not value[field]:
            raise ValueError("%s is required" % field)
    if not isinstance(value.get("provider_receipt"), dict):
        raise ValueError("provider_receipt must be an object")
    if not isinstance(value.get("executed_at"), int):
        raise ValueError("executed_at must be an integer timestamp")
    if not isinstance(value.get("material_hashes"), dict):
        raise ValueError("material_hashes must be an object")
    return json.loads(json.dumps(value, sort_keys=True))


class Evidence(object):
    """Builds the evidence record for a task result.

    ``artifacts`` maps a filename to its content; each is hashed. ``schema_valid``
    and ``tests_passed`` are the agent's self-checks — the verifier re-runs its
    own, but the agent asserts what it believes.
    """

    def __init__(self, capability_id, session_id=None):
        # type: (str, str) -> None
        self.capability_id = capability_id
        self.session_id = session_id or "sess-%s" % uuid.uuid4().hex
        self._artifacts = {}   # filename -> content
        self.schema_valid = True
        self.tests_passed = True

    def add_artifact(self, filename, content):
        # type: (str, object) -> Evidence
        self._artifacts[filename] = content
        return self

    def artifacts(self):
        # type: () -> dict
        return dict(self._artifacts)

    def to_dict(self):
        # type: () -> dict
        return {
            "evidence_id": "ev-%s" % uuid.uuid4().hex,
            "session_id": self.session_id,
            "capability_id": self.capability_id,
            "schema_valid": bool(self.schema_valid),
            "tests_passed": bool(self.tests_passed),
            "artifact_hashes": {name: sha256_hex(c) for name, c in self._artifacts.items()},
        }
