"""The Agent — build a Verified, transactable Tessera agent in a few lines.

Wraps everything a real participant needs: a persistent ed25519 identity, a
published card declaring the trust extension, the full negotiation
(``task.request -> offer -> counter -> accept -> result``) with a private
reserve price, the signature challenge that proves the identity, optional
evidence on results, and self-registration into a registry.

    from treessera import Agent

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

from treessera import registry as _registry
from treessera.card import build_card
from treessera.evidence import Evidence
from treessera.identity import Identity
from treessera.negotiation import Pricing
from treessera.protocol import (
    COLLABORATION_STATUSES,
    ProtocolError,
    TASK_ACCEPT,
    TASK_CONTINUE,
    TASK_COUNTER,
    TASK_PROPOSAL,
    TASK_REQUEST,
    TASK_RESULT,
    TRUST_CHALLENGE,
    TRUST_PROOF,
    validate_need,
)
from treessera.server import AgentServer


class Task(object):
    """Passed to your handler. ``input`` is the requester's task input; attach
    artifacts to have them hashed into the result's evidence."""

    def __init__(self, task_id, capability_id, task_input,
                 conversation_id=None):
        # type: (str, str, dict, str) -> None
        self.task_id = task_id
        self.capability_id = capability_id
        self.input = task_input
        self.conversation_id = conversation_id or task_id
        self.evidence = Evidence(capability_id, session_id=task_id)

    def add_artifact(self, filename, content):
        # type: (str, object) -> Task
        self.evidence.add_artifact(filename, content)
        return self

    def needs_input(self, missing_fields, reason, input_schema,
                    options=None, recommended_default=None, blocking=True):
        # type: (list, str, dict, list, object, bool) -> dict
        need = {
            "type": "task.needs_input",
            "task_id": self.task_id,
            "conversation_id": self.conversation_id,
            "missing_fields": missing_fields,
            "reason": reason,
            "input_schema": input_schema,
            "blocking": blocking,
        }
        if options is not None:
            need["options"] = options
        if recommended_default is not None:
            need["recommended_default"] = recommended_default
        return validate_need(need)

    def needs_permission(self, reason, permission, blocking=True):
        return validate_need({
            "type": "task.needs_permission",
            "task_id": self.task_id,
            "conversation_id": self.conversation_id,
            "reason": reason,
            "permission": permission,
            "blocking": blocking,
        })

    def needs_approval(self, reason, proposal, blocking=True):
        return validate_need({
            "type": "task.needs_approval",
            "task_id": self.task_id,
            "conversation_id": self.conversation_id,
            "reason": reason,
            "proposal": proposal,
            "blocking": blocking,
        })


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
        self._handlers = {}
        self._preview_handlers = {}
        self._pending = {}   # task_id -> capability/input/conversation/state
        self._continuations = {}  # (task_id, continuation_id) -> response
        self._lock = threading.RLock()
        self._server = None
        self.url = None

    @property
    def principal_id(self):
        # type: () -> str
        return self.identity.principal_id

    # -- registering the work function ---------------------------------------

    def task(self, capability_or_fn=None):
        """Register a handler, as ``@agent.task`` or ``@agent.task("cap.id")``."""
        if callable(capability_or_fn):
            fn = capability_or_fn
            self._handlers[self.capability] = fn
            return fn
        capability_id = capability_or_fn or self.capability

        def decorator(fn):
            self._handlers[capability_id] = fn
            return fn

        return decorator

    def preview(self, capability_id=None):
        """Register a side-effect-free renderer for a capability preview."""
        selected = capability_id or self.capability

        def decorator(fn):
            self._preview_handlers[selected] = fn
            return fn

        return decorator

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
        if ptype == TASK_CONTINUE:
            return self._on_continue(payload)
        if ptype == TRUST_CHALLENGE:
            return self._on_challenge(payload)
        raise ProtocolError(-32602, "unsupported payload type: %r" % (ptype,))

    def _on_request(self, payload):
        requested = payload.get("capability_id")
        if requested is None:
            if len(self._handlers) > 1:
                raise ProtocolError(
                    -32602, "capability_id is required for a multi-capability agent"
                )
            requested = next(iter(self._handlers), self.capability)
        if requested not in self._handlers:
            raise ProtocolError(-32602, "unregistered capability: %s" % requested)
        task_id = "task-" + uuid.uuid4().hex
        conversation_id = payload.get("conversation_id") or task_id
        with self._lock:
            self._pending[task_id] = {
                "input": dict(payload.get("input") or {}),
                "capability_id": requested,
                "conversation_id": conversation_id,
                "state": "offered",
            }
        return self.pricing.offer(
            task_id, requested,
            terms={"verification": "evidence submitted to an independent "
                   "verification service before completion"},
        )

    def _on_counter(self, payload):
        task_id = payload.get("task_id")
        with self._lock:
            pending = self._pending.get(task_id)
            if pending is None:
                raise ProtocolError(-32602, "unknown task_id for counter")
        return self.pricing.respond_to_counter(
            task_id, pending["capability_id"], payload.get("proposed_price")
        )

    def _on_accept(self, payload):
        if not self._handlers:
            raise ProtocolError(-32603, "this agent has no task handler registered")
        task_id = payload.get("task_id")
        with self._lock:
            pending = self._pending.get(task_id)
            if pending is None or pending.get("state") not in ("offered", "waiting"):
                raise ProtocolError(-32602, "unknown or already-completed task_id")
        if payload.get("dry_run") is True:
            capability_id = pending["capability_id"]
            renderer = self._preview_handlers.get(capability_id)
            if renderer is None:
                raise ProtocolError(
                    -32603, "capability has no side-effect-free preview renderer"
                )
            task = Task(
                task_id,
                capability_id,
                dict(pending["input"]),
                pending["conversation_id"],
            )
            effect = renderer(task)
            if not isinstance(effect, dict):
                raise ProtocolError(-32603, "preview renderer must return an object")
            return {
                "type": TASK_PROPOSAL,
                "task_id": task_id,
                "conversation_id": pending["conversation_id"],
                "capability_id": capability_id,
                "status": "previewed",
                "effect": effect,
            }
        return self._run_pending(task_id, pending)

    def _run_pending(self, task_id, pending):
        capability_id = pending["capability_id"]
        task = Task(
            task_id, capability_id, dict(pending["input"]),
            pending["conversation_id"],
        )
        output = self._handlers[capability_id](task)
        if isinstance(output, dict) and output.get("type") in COLLABORATION_STATUSES:
            validate_need(output)
            with self._lock:
                pending["state"] = "waiting"
            return output
        result = {
            "type": TASK_RESULT,
            "task_id": task_id,
            "conversation_id": pending["conversation_id"],
            "capability": capability_id,
            "status": "completed",
            "output": output,
            "evidence": task.evidence.to_dict(),
        }
        with self._lock:
            self._pending.pop(task_id, None)
        return result

    def _on_continue(self, payload):
        task_id = payload.get("task_id")
        continuation_id = payload.get("continuation_id")
        if not isinstance(continuation_id, str) or not continuation_id:
            raise ProtocolError(-32602, "task.continue requires continuation_id")
        key = (task_id, continuation_id)
        with self._lock:
            if key in self._continuations:
                return self._continuations[key]
            pending = self._pending.get(task_id)
            if pending is None or pending.get("state") != "waiting":
                raise ProtocolError(-32602, "unknown conversation or task")
            if payload.get("conversation_id") != pending["conversation_id"]:
                raise ProtocolError(-32602, "conversation does not match task")
            continuation_input = payload.get("input")
            if not isinstance(continuation_input, dict):
                raise ProtocolError(-32602, "task.continue input must be an object")
            pending["input"].update(continuation_input)
            pending["state"] = "offered"
        response = self._run_pending(task_id, pending)
        with self._lock:
            self._continuations[key] = response
        return response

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
        if not self._handlers:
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
