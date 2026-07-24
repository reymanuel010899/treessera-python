"""Agent identity — the ed25519 keypair that makes an agent *provable*.

The private key never leaves the process; only the public key and a derived
``principal_id`` are ever shared. The id is cryptographically bound to the key
(``atp:principal:<label>:sha256(b64_pubkey)[:16]``) so a verifier can confirm a
presented public key really belongs to a claimed id — this is what the
signature challenge relies on.
"""

import base64
import hashlib
import os
import re

import nacl.exceptions
import nacl.signing

from agenttrust.config import PRINCIPAL_PREFIX

_KEY_FILENAME = "principal.key"
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _b64(raw):
    # type: (bytes) -> str
    return base64.b64encode(raw).decode("ascii")


def _slug(label):
    # type: (str) -> str
    s = _SLUG_RE.sub("-", (label or "agent").lower()).strip("-")
    return s or "agent"


def derive_principal_id(public_key_b64, label="agent"):
    # type: (str, str) -> str
    """Bind a principal id to a public key. The label is cosmetic; only the
    trailing hash is verified, so the id cannot be forged for a key you do not
    hold."""
    digest = hashlib.sha256(public_key_b64.encode("ascii")).hexdigest()[:16]
    return "%s%s:%s" % (PRINCIPAL_PREFIX, _slug(label), digest)


def principal_matches_pubkey(principal_id, public_key_b64):
    # type: (str, str) -> bool
    """True iff ``public_key_b64`` is the key ``principal_id`` was derived
    from. Supports the raw-pubkey form (``principal_id`` == the base64 key)
    for compatibility with user principals."""
    if not isinstance(principal_id, str) or not isinstance(public_key_b64, str):
        return False
    digest = hashlib.sha256(public_key_b64.encode("ascii")).hexdigest()[:16]
    return principal_id.endswith(":" + digest) or principal_id == public_key_b64


class Identity(object):
    """An agent's ed25519 identity, loaded from — or created once in — a
    directory. Reuse the same ``keys_dir`` across restarts to keep a stable
    ``principal_id`` (and therefore stable reputation)."""

    def __init__(self, signing_key, label="agent"):
        # type: (nacl.signing.SigningKey, str) -> None
        self._sk = signing_key
        self.public_key_b64 = _b64(bytes(signing_key.verify_key))
        self.principal_id = derive_principal_id(self.public_key_b64, label)

    # -- construction ---------------------------------------------------------

    @classmethod
    def generate(cls, label="agent"):
        # type: (str) -> Identity
        return cls(nacl.signing.SigningKey.generate(), label)

    @classmethod
    def load_or_create(cls, keys_dir, label="agent"):
        # type: (str, str) -> Identity
        """Load the key from ``keys_dir`` if present, else create it once. The
        directory gets a ``.gitignore`` so the private key can never be
        committed."""
        os.makedirs(keys_dir, exist_ok=True)
        gitignore = os.path.join(keys_dir, ".gitignore")
        if not os.path.exists(gitignore):
            with open(gitignore, "w") as fh:
                fh.write("*\n")
        path = os.path.join(keys_dir, _KEY_FILENAME)
        if os.path.exists(path):
            with open(path, "rb") as fh:
                seed = base64.b64decode(fh.read().strip())
            return cls(nacl.signing.SigningKey(seed), label)
        sk = nacl.signing.SigningKey.generate()
        with open(path, "wb") as fh:
            fh.write(base64.b64encode(bytes(sk)))
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return cls(sk, label)

    # -- signing --------------------------------------------------------------

    def sign(self, message):
        # type: (bytes) -> str
        """Return the base64 signature over ``message``."""
        return _b64(self._sk.sign(message).signature)

    def sign_text(self, text):
        # type: (str) -> str
        return self.sign(text.encode("utf-8"))


def verify_signature(public_key_b64, message, signature_b64):
    # type: (str, bytes, str) -> bool
    """Verify an ed25519 signature; never raises — returns False on any
    problem."""
    try:
        vk = nacl.signing.VerifyKey(base64.b64decode(public_key_b64))
        vk.verify(message, base64.b64decode(signature_b64))
        return True
    except (ValueError, TypeError, nacl.exceptions.BadSignatureError,
            nacl.exceptions.CryptoError):
        return False
