"""Protocol + brand constants — the ONE place the Tessera identity lives.

The trust-extension URI is a namespace identifier (compared as an exact
string), not a URL that gets fetched. It must match on both sides — an agent
declares it on its card, and the registry/verification service compare against
it — so change it here and everything (cards, verification, discovery) follows.
It can also be overridden per-process via the ``TREESSERA_URI`` env var without
touching code.
"""

import os

#: The A2A extension URI that marks an agent as a Tessera participant.
TRUST_EXTENSION_URI = os.environ.get(
    "TREESSERA_URI", "https://treessera.com/extensions/trust/v1"
)

#: A2A protocol version this SDK speaks.
A2A_PROTOCOL_VERSION = "0.3.0"

#: This SDK's version.
SDK_VERSION = "0.1.0"

#: Prefix for Tessera principal identifiers.
PRINCIPAL_PREFIX = "atp:principal:"

#: Where an agent publishes its card and where verifiers fetch it.
WELL_KNOWN_CARD_PATH = "/.well-known/agent-card.json"
