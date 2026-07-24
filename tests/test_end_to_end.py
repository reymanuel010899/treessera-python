"""Full loop over real HTTP: a live Agent server, driven by a real Client.

Proves the whole protocol works end to end — card fetch, signature challenge,
negotiation with a counter, accept, and evidence — and that the copy-attack is
blocked at the client's verify() step.
"""

import pytest

from agenttrust.client import Client, ClientError
from agenttrust.provider import Agent


@pytest.fixture
def live_agent():
    agent = Agent(name="Terraform Bot", description="Generates Terraform",
                  capability="terraform.generate", list_price=45, min_price=30)

    @agent.task
    def handle(task):
        tf = "resource \"%s_instance\" \"web\" {}" % (task.input or {}).get("provider", "aws")
        task.add_artifact("main.tf", tf)
        return {"main.tf": tf}

    server = agent.run(port=0, background=True)  # port 0 -> OS picks a free port
    try:
        yield agent, server.url
    finally:
        agent.stop()


def test_fetch_card_exposes_principal_and_capabilities(live_agent):
    agent, url = live_agent
    remote = Client().fetch_card(url)
    assert remote.principal_id == agent.principal_id
    assert "terraform.generate" in remote.capabilities()


def test_verify_passes_for_honest_agent(live_agent):
    _, url = live_agent
    client = Client()
    remote = client.fetch_card(url)
    assert client.verify(remote) is True
    assert remote.verified is True


def test_verify_rejects_forged_principal(live_agent):
    """Swap the card's principal_id for a copied one the server can't sign for."""
    _, url = live_agent
    client = Client()
    remote = client.fetch_card(url)
    for ext in remote.card["capabilities"]["extensions"]:
        if "params" in ext and "principal_id" in ext["params"]:
            ext["params"]["principal_id"] = "atp:principal:attacker:deadbeefdeadbeef"
    remote.principal_id = "atp:principal:attacker:deadbeefdeadbeef"
    assert client.verify(remote) is False


def test_delegate_negotiates_and_returns_evidence(live_agent):
    _, url = live_agent
    client = Client()
    remote = client.fetch_card(url)
    result = client.delegate(remote, {"provider": "gcp"}, max_price=40, counter_price=35)
    assert result["type"] == "task.result"
    assert "gcp" in result["output"]["main.tf"]
    assert result["evidence"]["artifact_hashes"]


def test_delegate_refuses_unverified_by_default(live_agent):
    _, url = live_agent
    client = Client()
    remote = client.fetch_card(url)
    remote.principal_id = "atp:principal:fake:0000000000000000"
    for ext in remote.card["capabilities"]["extensions"]:
        if "params" in ext and "principal_id" in ext["params"]:
            ext["params"]["principal_id"] = remote.principal_id
    with pytest.raises(ClientError):
        client.delegate(remote, {"provider": "aws"}, max_price=50)


def test_negotiation_declines_when_over_budget_and_no_counter(live_agent):
    _, url = live_agent
    client = Client()
    remote = client.fetch_card(url)
    client.verify(remote)
    # list price 45, budget 20, and a counter below the 30 reserve -> held at 45
    with pytest.raises(ClientError):
        client.negotiate(remote, {}, max_price=20, counter_price=10)
