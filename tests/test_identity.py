"""Identity + signature-challenge crypto — the core of the Verified tier."""

from agenttrust.identity import (
    Identity,
    derive_principal_id,
    principal_matches_pubkey,
    verify_signature,
)


def test_generate_binds_principal_to_pubkey():
    ident = Identity.generate("terraform")
    assert ident.principal_id.startswith("atp:principal:terraform:")
    assert principal_matches_pubkey(ident.principal_id, ident.public_key_b64)


def test_principal_id_is_deterministic_from_pubkey():
    ident = Identity.generate("x")
    assert derive_principal_id(ident.public_key_b64, "x") == ident.principal_id


def test_signature_roundtrips():
    ident = Identity.generate()
    sig = ident.sign_text("nonce-123")
    assert verify_signature(ident.public_key_b64, b"nonce-123", sig)


def test_wrong_message_fails_verification():
    ident = Identity.generate()
    sig = ident.sign_text("nonce-123")
    assert not verify_signature(ident.public_key_b64, b"tampered", sig)


def test_copied_principal_cannot_be_signed_for():
    """The whole attack the challenge blocks: an attacker copies a victim's
    principal_id but holds a different key. Binding check catches it."""
    victim = Identity.generate("victim")
    attacker = Identity.generate("attacker")
    # attacker presents victim's id but can only sign with its own key
    assert not principal_matches_pubkey(victim.principal_id, attacker.public_key_b64)


def test_load_or_create_is_stable(tmp_path):
    d = str(tmp_path / "keys")
    a = Identity.load_or_create(d, "bot")
    b = Identity.load_or_create(d, "bot")
    assert a.principal_id == b.principal_id
    assert a.public_key_b64 == b.public_key_b64


def test_verify_signature_never_raises_on_garbage():
    assert verify_signature("not-base64!!", b"x", "also-bad") is False
