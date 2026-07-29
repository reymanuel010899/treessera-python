"""Tessera SDK — build and consume Verified, transactable A2A agents.

Two entry points cover almost everything:

* :class:`Agent` — the provider. Give it a capability, a price, and a work
  function; it mints a persistent signed identity, publishes a card, negotiates,
  proves itself under challenge, and self-registers::

      from treessera import Agent

      agent = Agent(name="Terraform Bot", description="Generates Terraform",
                    capability="terraform.generate", list_price=45, min_price=30,
                    registry_url="https://registry.example", keys_dir="./keys")

      @agent.task
      def handle(task):
          return {"main.tf": generate(task.input)}

      agent.run(port=8100)

* :class:`Client` — the requester. Discover, cryptographically verify, negotiate,
  and delegate — peer to peer, never through the registry::

      from treessera import Client

      client = Client(registry_url="https://registry.example")
      agent = client.discover("terraform.generate")[0]
      result = client.delegate(agent, {"provider": "aws"}, max_price=40)

Everything below the two facades (Identity, Pricing, Evidence, the protocol
constants) is exported too, for advanced or clean-room use.
"""

from treessera.card import build_card
from treessera.client import Client, ClientError, RemoteAgent
from treessera.config import (
    A2A_PROTOCOL_VERSION,
    PRINCIPAL_PREFIX,
    SDK_VERSION,
    TRUST_EXTENSION_URI,
    WELL_KNOWN_CARD_PATH,
)
from treessera.evidence import (
    Evidence,
    consume_execution_attestation,
    sha256_hex,
)
from treessera.identity import (
    Identity,
    derive_principal_id,
    principal_matches_pubkey,
    verify_signature,
)
from treessera.negotiation import Pricing
from treessera.protocol import (
    A2A_METHOD,
    ProtocolError,
    TASK_ACCEPT,
    TASK_CONTINUE,
    TASK_COUNTER,
    TASK_NEEDS_APPROVAL,
    TASK_NEEDS_INPUT,
    TASK_NEEDS_PERMISSION,
    TASK_OFFER,
    TASK_PROGRESS,
    TASK_PROPOSAL,
    TASK_REQUEST,
    TASK_RESULT,
    TRUST_CHALLENGE,
    TRUST_PROOF,
)
from treessera.provider import Agent, Task
from treessera.server import AgentServer

__version__ = SDK_VERSION

__all__ = [
    # facades
    "Agent",
    "Task",
    "Client",
    "RemoteAgent",
    "ClientError",
    # identity + crypto
    "Identity",
    "derive_principal_id",
    "principal_matches_pubkey",
    "verify_signature",
    # building blocks
    "Pricing",
    "Evidence",
    "consume_execution_attestation",
    "sha256_hex",
    "build_card",
    "AgentServer",
    "ProtocolError",
    # protocol vocabulary
    "TASK_REQUEST",
    "TASK_OFFER",
    "TASK_COUNTER",
    "TASK_ACCEPT",
    "TASK_CONTINUE",
    "TASK_NEEDS_INPUT",
    "TASK_NEEDS_PERMISSION",
    "TASK_NEEDS_APPROVAL",
    "TASK_PROGRESS",
    "TASK_PROPOSAL",
    "TASK_RESULT",
    "TRUST_CHALLENGE",
    "TRUST_PROOF",
    "A2A_METHOD",
    # constants
    "TRUST_EXTENSION_URI",
    "A2A_PROTOCOL_VERSION",
    "SDK_VERSION",
    "PRINCIPAL_PREFIX",
    "WELL_KNOWN_CARD_PATH",
    "__version__",
]
