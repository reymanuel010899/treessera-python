"""The A2A agent card — the public identity + capability descriptor an agent
publishes at ``/.well-known/agent-card.json``.

The card is what makes an agent discoverable and callable. Declaring the trust
extension (with the agent's ``principal_id``) is what makes it eligible for the
Verified tier; the SDK always includes it.
"""

from treessera.config import A2A_PROTOCOL_VERSION, TRUST_EXTENSION_URI
from treessera.protocol import COLLABORATION_STATUSES


def build_card(name, description, url, principal_id, skills,
               version="0.1.0", verification_url=None, requires_auth=False):
    # type: (str, str, str, str, list, str, str, bool) -> dict
    """Build the A2A card. ``skills`` is a list of ``{"id", "name"?,
    "description"?, "tags"?}`` — the ``id`` is the capability the agent offers
    (dot-namespaced), and the registry indexes discovery off it."""
    trust_params = {"principal_id": principal_id}
    if verification_url:
        trust_params["verification_service_url"] = verification_url

    card = {
        "name": name,
        "description": description,
        "url": url,
        "version": version,
        "protocolVersion": A2A_PROTOCOL_VERSION,
        "preferredTransport": "JSONRPC",
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
            "collaborationStatuses": list(COLLABORATION_STATUSES),
            "extensions": [
                {
                    "uri": TRUST_EXTENSION_URI,
                    "description": "Tessera: signed identity, negotiated "
                    "work, machine-checkable evidence, independent "
                    "verification, and provable per-capability reputation.",
                    "required": False,
                    "params": trust_params,
                }
            ],
        },
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [_normalize_skill(s) for s in skills],
    }
    if requires_auth:
        card["securitySchemes"] = {"bearer": {"type": "http", "scheme": "bearer"}}
        card["security"] = [{"bearer": []}]
    return card


def _normalize_skill(skill):
    # type: (object) -> dict
    if isinstance(skill, str):
        return {"id": skill, "name": skill}
    s = dict(skill)
    s.setdefault("name", s.get("id", ""))
    for schema_name in ("inputSchema", "outputSchema"):
        if schema_name in s and not isinstance(s[schema_name], dict):
            raise ValueError("%s must be a JSON Schema object" % schema_name)
    return s
