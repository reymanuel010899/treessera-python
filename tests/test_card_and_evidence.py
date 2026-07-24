"""Card construction and evidence hashing."""

from agenttrust.card import build_card
from agenttrust.config import TRUST_EXTENSION_URI
from agenttrust.evidence import Evidence, sha256_hex


def _trust_ext(card):
    exts = card["capabilities"]["extensions"]
    return next(e for e in exts if e["uri"] == TRUST_EXTENSION_URI)


def test_card_declares_trust_extension_with_principal():
    card = build_card("Bot", "desc", "http://x:1", "atp:principal:bot:abc",
                      skills=[{"id": "terraform.generate"}])
    ext = _trust_ext(card)
    assert ext["params"]["principal_id"] == "atp:principal:bot:abc"


def test_card_includes_verification_url_when_given():
    card = build_card("Bot", "d", "u", "pid", skills=["a.b"],
                      verification_url="http://verify:8080")
    assert _trust_ext(card)["params"]["verification_service_url"] == "http://verify:8080"


def test_string_skill_is_normalized():
    card = build_card("Bot", "d", "u", "pid", skills=["terraform.generate"])
    assert card["skills"][0] == {"id": "terraform.generate", "name": "terraform.generate"}


def test_requires_auth_adds_security_scheme():
    card = build_card("Bot", "d", "u", "pid", skills=["a.b"], requires_auth=True)
    assert "bearer" in card["securitySchemes"]


def test_evidence_hashes_artifacts():
    ev = Evidence("terraform.generate", session_id="s1")
    ev.add_artifact("main.tf", "resource {}")
    out = ev.to_dict()
    assert out["session_id"] == "s1"
    assert out["capability_id"] == "terraform.generate"
    assert out["artifact_hashes"]["main.tf"] == sha256_hex("resource {}")


def test_sha256_stable_for_str_and_bytes():
    assert sha256_hex("abc") == sha256_hex(b"abc")
