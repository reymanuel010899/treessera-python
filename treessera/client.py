"""The requester side — discover, verify, negotiate, and delegate work.

A requester never proxies through the registry: it looks up candidates, calls
each agent *directly* at its card ``url``, proves the agent's identity with a
signature challenge, negotiates a price, and delegates the task. This is the
peer-to-peer half of Tessera.

    from treessera import Client

    client = Client(registry_url="https://registry.example")
    agent = client.discover("terraform.generate")[0]      # a RemoteAgent
    if client.verify(agent):                               # cryptographic proof
        result = client.delegate(agent, {"provider": "aws"}, max_price=40)
        print(result["output"])
"""

import base64
import json
import os
import urllib.error
import urllib.request

import jsonschema

from treessera import registry as _registry
from treessera.config import TRUST_EXTENSION_URI, WELL_KNOWN_CARD_PATH
from treessera.identity import principal_matches_pubkey, verify_signature
from treessera.protocol import (
    TASK_ACCEPT,
    TASK_COUNTER,
    TASK_OFFER,
    TASK_PROPOSAL,
    TASK_REQUEST,
    TASK_RESULT,
    TRUST_CHALLENGE,
    TRUST_PROOF,
    payload_of_result,
    wrap_request,
)

_HEADERS = {
    "User-Agent": "treessera-sdk/0.1",
    "Content-Type": "application/json",
    "Accept": "application/json",
}


class ClientError(Exception):
    pass


class RemoteAgent(object):
    """A discovered agent: its card plus the endpoints derived from it. Kept
    small and serializable so a requester can cache or pass it around."""

    def __init__(self, card, reputation=None):
        # type: (dict, dict) -> None
        self.card = card or {}
        self.name = self.card.get("name", "")
        self.reputation = reputation or {}
        self.endpoint_url = self.card.get("url") or ""
        self.principal_id = _principal_of(self.card)
        self.verified = False   # flips true once verify() proves the identity

    @property
    def declares_trust(self):
        # type: () -> bool
        return bool(self.principal_id)

    def capabilities(self):
        # type: () -> list
        return [s.get("id") for s in self.card.get("skills") or [] if s.get("id")]


class Client(object):
    def __init__(self, registry_url=None, auth_token=None, timeout=10.0):
        # type: (str, str, float) -> None
        self.registry_url = registry_url
        self.auth_token = auth_token
        self.timeout = timeout

    # -- discovery ------------------------------------------------------------

    def discover(self, capability, min_reputation=None):
        # type: (str, float) -> list
        """Find agents offering ``capability`` via the registry. Returns
        RemoteAgents, best-reputation first (order as the registry ranks them)."""
        if not self.registry_url:
            raise ClientError("no registry_url configured for discovery")
        candidates = _registry.search(self.registry_url, capability, min_reputation, self.timeout)
        return [RemoteAgent(c.get("agent_card"), c.get("reputation_summary")) for c in candidates]

    def fetch_card(self, url):
        # type: (str) -> RemoteAgent
        """Fetch an agent card directly by URL (base or full well-known URL) —
        for connecting to an agent you already know, no registry involved."""
        card = _get_json(_card_url(url), self.timeout)
        return RemoteAgent(card)

    # -- verification (the cryptographic proof) -------------------------------

    def verify(self, agent, nonce=None):
        # type: (RemoteAgent, str) -> bool
        """Prove the agent holds the private key behind its ``principal_id``.

        Sends a random nonce as a ``trust.challenge`` and checks the returned
        ``trust.proof``: (a) the public key hashes to the declared principal_id
        (binding) AND (b) the signature over the nonce validates. A copied
        principal_id fails — the attacker cannot sign for a key it doesn't hold.
        Never raises; returns False on any failure. Sets ``agent.verified``.
        """
        if not agent.declares_trust:
            return False
        nonce = nonce or _nonce()
        try:
            envelope = self._call(agent, {"type": TRUST_CHALLENGE, "nonce": nonce})
        except ClientError:
            return False
        proof = payload_of_result(envelope)
        if proof.get("type") != TRUST_PROOF:
            return False
        public_key = proof.get("public_key")
        signature = proof.get("signature")
        if not isinstance(public_key, str) or not isinstance(signature, str):
            return False
        bound = principal_matches_pubkey(agent.principal_id, public_key)
        signed = verify_signature(public_key, nonce.encode("utf-8"), signature)
        agent.verified = bool(bound and signed)
        return agent.verified

    # -- negotiation + delegation ---------------------------------------------

    def negotiate(self, agent, task_input, max_price=None, counter_price=None,
                  capability_id=None):
        # type: (RemoteAgent, dict, float, float, str) -> dict
        """Run the negotiation and return an accepted offer dict
        (``{task_id, price, ...}``), or raise ClientError if no acceptable
        price is reached.

        Sends ``task.request`` -> receives ``task.offer``. If the offer exceeds
        ``max_price`` and a ``counter_price`` is given, sends one
        ``task.counter``; a single counter round is the whole surface. The final
        price must be <= ``max_price`` (when set) or the deal is declined."""
        capability_id = capability_id or self._single_capability(agent)
        skill = self._skill(agent, capability_id)
        if skill is None:
            raise ClientError(
                "capability %r is not declared by agent %r"
                % (capability_id, agent.name)
            )
        schema = skill.get("inputSchema")
        if isinstance(schema, dict):
            try:
                jsonschema.Draft7Validator(schema).validate(task_input)
            except jsonschema.ValidationError as exc:
                path = ".".join(str(item) for item in exc.absolute_path)
                location = path or exc.validator or "input"
                raise ClientError("invalid input at %s: %s" % (location, exc.message))
        offer = self._expect(
            self._call(agent, {
                "type": TASK_REQUEST,
                "capability_id": capability_id,
                "input": task_input,
            }),
            TASK_OFFER, "task.offer",
        )
        if max_price is not None and offer.get("price", 0) > max_price:
            proposed = counter_price if counter_price is not None else max_price
            offer = self._expect(
                self._call(agent, {
                    "type": TASK_COUNTER,
                    "task_id": offer.get("task_id"),
                    "proposed_price": proposed,
                }),
                TASK_OFFER, "task.offer (counter response)",
            )
        if max_price is not None and offer.get("price", 0) > max_price:
            raise ClientError(
                "no acceptable price: agent held %s %s, budget was %s"
                % (offer.get("price"), offer.get("currency", ""), max_price))
        return offer

    @staticmethod
    def _skill(agent, capability_id):
        for skill in agent.card.get("skills") or []:
            if skill.get("id") == capability_id:
                return skill
        return None

    @staticmethod
    def _single_capability(agent):
        capabilities = agent.capabilities()
        if len(capabilities) != 1:
            raise ClientError("capability_id is required for this agent")
        return capabilities[0]

    def accept(self, agent, offer, dry_run=False):
        # type: (RemoteAgent, dict) -> dict
        """Accept an offer and collect the result payload (includes evidence)."""
        return self._expect(
            self._call(agent, {
                "type": TASK_ACCEPT,
                "task_id": offer.get("task_id"),
                "dry_run": bool(dry_run),
            }),
            TASK_PROPOSAL if dry_run else TASK_RESULT,
            "task.proposal" if dry_run else "task.result",
        )

    def preview(self, agent, task_input, capability_id=None, max_price=None,
                counter_price=None):
        """Negotiate then request a side-effect-free provider proposal."""
        offer = self.negotiate(
            agent,
            task_input,
            max_price=max_price,
            counter_price=counter_price,
            capability_id=capability_id,
        )
        return self.accept(agent, offer, dry_run=True)

    def delegate(self, agent, task_input, max_price=None, counter_price=None,
                 require_verified=True, capability_id=None):
        # type: (RemoteAgent, dict, float, float, bool, str) -> dict
        """The whole happy path: (verify) -> negotiate -> accept. Returns the
        result payload. By default refuses to transact with an unverified agent
        — the Verified tier is what makes a result trustworthy."""
        if require_verified and not agent.verified and not self.verify(agent):
            raise ClientError(
                "agent %r is not Verified — refusing to transact "
                "(pass require_verified=False to override)" % (agent.name,))
        offer = self.negotiate(
            agent, task_input, max_price, counter_price, capability_id
        )
        return self.accept(agent, offer)

    # -- transport ------------------------------------------------------------

    def _call(self, agent, payload):
        # type: (RemoteAgent, dict) -> dict
        if not agent.endpoint_url:
            raise ClientError("agent %r has no callable url" % (agent.name,))
        request = wrap_request(payload)
        headers = dict(_HEADERS)
        headers["X-A2A-Extensions"] = TRUST_EXTENSION_URI
        if self.auth_token:
            headers["Authorization"] = "Bearer " + self.auth_token
        data = json.dumps(request).encode("utf-8")
        req = urllib.request.Request(agent.endpoint_url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                envelope = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise ClientError("agent returned HTTP %s calling %s" % (exc.code, agent.endpoint_url))
        except Exception as exc:
            raise ClientError("could not reach agent at %s: %s" % (agent.endpoint_url, exc))
        if isinstance(envelope, dict) and envelope.get("error"):
            err = envelope["error"]
            raise ClientError("agent error %s: %s" % (err.get("code"), err.get("message")))
        return envelope

    def _expect(self, envelope, ptype, label):
        # type: (dict, str, str) -> dict
        payload = payload_of_result(envelope)
        if payload.get("type") != ptype:
            raise ClientError("expected %s, got %r" % (label, payload.get("type")))
        return payload


def _principal_of(card):
    # type: (dict) -> str
    for ext in ((card or {}).get("capabilities") or {}).get("extensions") or []:
        if isinstance(ext, dict) and ext.get("uri") == TRUST_EXTENSION_URI:
            return (ext.get("params") or {}).get("principal_id") or ""
    return ""


def _card_url(url):
    # type: (str) -> str
    url = url.rstrip("/")
    if url.endswith(WELL_KNOWN_CARD_PATH):
        return url
    return url + WELL_KNOWN_CARD_PATH


def _get_json(url, timeout):
    # type: (str, float) -> dict
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": _HEADERS["User-Agent"]})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise ClientError("could not fetch agent card at %s: %s" % (url, exc))


def _nonce():
    # type: () -> str
    return base64.urlsafe_b64encode(os.urandom(24)).decode("ascii").rstrip("=")
