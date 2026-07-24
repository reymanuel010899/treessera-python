"""Registry client — publish an agent so others discover it, and search for
agents by capability.

The registry is a directory: it never proxies work. Providers register their
card (with its live ``url``); requesters look up candidates and then call them
directly, peer to peer.
"""

import json
import urllib.error
import urllib.parse
import urllib.request

_HEADERS = {
    "User-Agent": "agenttrust-sdk/0.1",
    "Content-Type": "application/json",
    "Accept": "application/json",
}


class RegistryError(Exception):
    pass


def _post(url, body, timeout):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=_HEADERS, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8"))
        except Exception:
            return exc.code, {}
    except Exception as exc:
        raise RegistryError("could not reach the registry at %s: %s" % (url, exc))


def _get(url, timeout):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise RegistryError("could not reach the registry at %s: %s" % (url, exc))


def mint_api_key(registry_url, timeout=5.0):
    # type: (str, float) -> str
    """Dev helper: obtain an invite api-key from a registry that allows it.
    In production the operator issues these out of band."""
    status, body = _post(registry_url.rstrip("/") + "/admin/api-keys", {}, timeout)
    if status != 200 or "api_key" not in body:
        raise RegistryError("registry did not issue an api-key (HTTP %s)" % status)
    return body["api_key"]


def register(registry_url, card, principal_id, api_key, timeout=5.0):
    # type: (str, dict, str, str, float) -> None
    status, body = _post(
        registry_url.rstrip("/") + "/register",
        {"agent_card": card, "principal_id": principal_id, "api_key": api_key},
        timeout,
    )
    if status == 409:
        return  # already registered -> fine
    if status != 200:
        raise RegistryError("registry rejected the agent (HTTP %s): %s"
                            % (status, body.get("error", "")))


def search(registry_url, capability, min_reputation=None, timeout=5.0):
    # type: (str, str, float, float) -> list
    """Return candidate agents declaring ``capability`` — each
    ``{principal_id, agent_card, reputation_summary}``."""
    url = registry_url.rstrip("/") + "/search?capability=" + urllib.parse.quote(capability)
    if min_reputation is not None:
        url += "&min_reputation=%s" % min_reputation
    return _get(url, timeout).get("candidates", [])
