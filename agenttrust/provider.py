"""The Agent — build a Verified, transactable AgentTrust agent in a few lines.

Wraps everything a real participant needs: a persistent ed25519 identity, a
published card declaring the trust extension, the full negotiation
(``task.request -> offer -> counter -> accept -> result``) with a private
reserve price, the signature challenge that proves the identity, optional
evidence on results, and self-registration into a registry.

    from agenttrust import Agent

    agent = Agent(
        name="Terraform Bot",
        description="Generates Terraform modules",
        capability="terraform.generate",
        list_price=45, min_price=30,
        registry_url="https://registry.example",
        keys_dir="./keys",
    )

    @agent.task
    def handle(task):
        tf = generate(task.input)
        task.add_artifact("main.tf", tf)
        return {"main.tf": tf}

    agent.run(port=8100)
"""

import threading
import uuid

from agenttrust import registry as _registry
from agenttrust.card import build_card
from agenttrust.evidence import Evidence
from agenttrust.identity import Identity
from agenttrust.negotiation import Pricing
from agenttrust.protocol import (
    ProtocolError,
    TASK_ACCEPT,
    TASK_COUNTER,
    TASK_REQUEST,
    TASK_RESULT,
    TRUST_CHALLENGE,
    TRUST_PROOF,
)
from agenttrust.server import AgentServer


class Task(object):
    """Passed to your handler. ``input`` is the requester's task input; attach
    artifacts to have them hashed into the result's evidence."""

    def __init__(self, task_id, capability_id, task_input):
        # type: (str, str, dict) -> None
        self.task_id = task_id
        self.capability_id = capability_id
        self.input = task_input
        self.evidence = Evidence(capability_id, session_id=task_id)

    def add_artifact(self, filename, content):
        # type: (str, object) -> Task
        self.evidence.add_artifact(filename, content)
        return self


class Agent(object):
    def __init__(self, name, description, capability, list_price, min_price=None,
                 currency="USD", registry_url=None, verification_url=None,
                 api_key=None, keys_dir=None, skills=None, requires_auth=False,
                 auth_tokens=None):
        # type: (...) -> None
        self.name = name
        self.description = description
        self.capability = capability
        self.pricing = Pricing(list_price, min_price, currency)
        self.registry_url = registry_url
        self.verification_url = verification_url
        self.api_key = api_key
        self.requires_auth = requires_auth
        self._auth_tokens = set(auth_tokens or [])
        self.identity = Identity.load_or_create(keys_dir, name) if keys_dir else Identity.generate(name)
        # skills default to the single declared capability
        self._skills = skills or [{"id": capability, "name": capability}]
        self._handler = None
        self._pending = {}   # task_id -> input, kept between offer and accept
        self._lock = threading.RLock()
        self._server = None
        self.url = None

    @property
    def principal_id(self):
        # type: () -> str
        return self.identity.principal_id

    # -- registering the work function ---------------------------------------

    def task(self, fn):
        """Decorator: register the function that does the work. It receives a
        :class:`Task` and returns the result (any JSON-serializable value)."""
        self._handler = fn
        return fn

    # -- card ----------------------------------------------------------------

    def card(self):
        # type: () -> dict
        return build_card(
            name=self.name, description=self.description, url=self.url or "",
            principal_id=self.principal_id, skills=self._skills,
            verification_url=self.verification_url, requires_auth=self.requires_auth,
        )

    # -- protocol dispatch ----------------------------------------------------

    def dispatch(self, payload):
        # type: (dict) -> dict
        if not isinstance(payload, dict):
            raise ProtocolError(-32602, "data part must be a JSON object")
        ptype = payload.get("type")
        if ptype == TASK_REQUEST:
            return self._on_request(payload)
        if ptype == TASK_COUNTER:
            return self._on_counter(payload)
        if ptype == TASK_ACCEPT:
            return self._on_accept(payload)
        if ptype == TRUST_CHALLENGE:
            return self._on_challenge(payload)
        raise ProtocolError(-32602, "unsupported payload type: %r" % (ptype,))

    def _on_request(self, payload):
        task_id = "task-" + uuid.uuid4().hex
        with self._lock:
            self._pending[task_id] = payload.get("input")
        return self.pricing.offer(
            task_id, self.capability,
            terms={"verification": "evidence submitted to an independent "
                   "verification service before completion"},
        )

    def _on_counter(self, payload):
        task_id = payload.get("task_id")
        with self._lock:
            if task_id not in self._pending:
                raise ProtocolError(-32602, "unknown task_id for counter")
        return self.pricing.respond_to_counter(task_id, self.capability, payload.get("proposed_price"))

    def _on_accept(self, payload):
        if self._handler is None:
            raise ProtocolError(-32603, "this agent has no task handler registered")
        task_id = payload.get("task_id")
        with self._lock:
            if task_id not in self._pending:
                raise ProtocolError(-32602, "unknown or already-completed task_id")
            task_input = self._pending.pop(task_id)
        task = Task(task_id, self.capability, task_input)
        output = self._handler(task)
        return {
            "type": TASK_RESULT,
            "task_id": task_id,
            "capability": self.capability,
            "status": "completed",
            "output": output,
            "evidence": task.evidence.to_dict(),
        }

    def _on_challenge(self, payload):
        """Prove possession of the private key — this is what makes the Verified
        tier a proof, not a claim."""
        nonce = payload.get("nonce")
        if not isinstance(nonce, str) or not nonce:
            raise ProtocolError(-32602, "trust.challenge requires a string 'nonce'")
        return {
            "type": TRUST_PROOF,
            "principal_id": self.principal_id,
            "public_key": self.identity.public_key_b64,
            "signature": self.identity.sign_text(nonce),
        }

    # -- registration + serving ----------------------------------------------

    def register(self):
        # type: () -> bool
        """Publish the card to the configured registry. Returns False (rather
        than raising) if no registry is configured or registration fails, so a
        local demo still serves."""
        if not self.registry_url:
            return False
        api_key = self.api_key
        try:
            if not api_key:
                api_key = _registry.mint_api_key(self.registry_url)
            _registry.register(self.registry_url, self.card(), self.principal_id, api_key)
            return True
        except _registry.RegistryError:
            return False

    def run(self, port=8100, host="127.0.0.1", background=False):
        # type: (int, str, bool) -> AgentServer
        """Start serving: bind the port, publish the card, self-register, and
        answer negotiation + challenges. Blocks unless ``background=True``."""
        if self._handler is None:
            raise RuntimeError("register a task handler with @agent.task before run()")
        self._server = AgentServer(host, port, self.card, self.dispatch)
        self.url = self._server.url
        self.register()
        if background:
            self._server.start_background()
            return self._server
        try:
            self._server.serve_forever()
        except KeyboardInterrupt:
            pass
        return self._server

    def stop(self):
        # type: () -> None
        if self._server:
            self._server.shutdown()
