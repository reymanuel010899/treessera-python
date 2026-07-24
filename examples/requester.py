"""The other half: discover (or connect), verify, and delegate work.

Start ``terraform_agent.py`` first, then run this. With no registry, we connect
to the agent directly by URL; with a registry, swap ``fetch_card`` for
``discover("terraform.generate")[0]``.

    python requester.py
"""

from agenttrust import Client

client = Client()   # add registry_url=... to use discovery instead of a direct URL


def main():
    agent = client.fetch_card("http://127.0.0.1:8100")
    print("Found:", agent.name, "->", agent.principal_id)

    # Cryptographic proof the agent holds the key behind its principal_id.
    if not client.verify(agent):
        print("Agent could not be verified — refusing to transact.")
        return
    print("Verified ✔  (signature challenge passed)")

    # Negotiate + accept in one call. Refuses unverified agents by default.
    result = client.delegate(agent, {"provider": "aws"}, max_price=40, counter_price=35)
    print("Result:", result["output"])
    print("Evidence:", result["evidence"]["artifact_hashes"])


if __name__ == "__main__":
    main()
