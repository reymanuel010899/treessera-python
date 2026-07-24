"""Protocol + brand constants — the ONE place to change when the domain lands.

The trust-extension URI is a namespace identifier (compared as an exact
string), not a URL that gets fetched. When you register your domain, change
``TRUST_EXTENSION_URI`` here and everything — cards, verification, discovery —
follows. It can also be overridden per-process via the ``AGENTTRUST_URI`` env
var without touching code.
"""

import os

#: The A2A extension URI that marks an agent as an AgentTrust participant.
#: Swap the host for your own domain when it's live (e.g. provenant.ai).
TRUST_EXTENSION_URI = os.environ.get(
    "AGENTTRUST_URI", "https://agenttrust.example/extensions/trust/v1"
)

#: A2A protocol version this SDK speaks.
A2A_PROTOCOL_VERSION = "0.3.0"

#: This SDK's version.
SDK_VERSION = "0.1.0"

#: Prefix for AgentTrust principal identifiers.
PRINCIPAL_PREFIX = "atp:principal:"

#: Where an agent publishes its card and where verifiers fetch it.
WELL_KNOWN_CARD_PATH = "/.well-known/agent-card.json"
