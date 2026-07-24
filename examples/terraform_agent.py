"""A complete, runnable AgentTrust provider in ~30 lines.

Run it::

    pip install -e ..            # install the agenttrust SDK
    python terraform_agent.py    # serves on http://127.0.0.1:8100

Then, from another process, discover/verify/delegate to it with a Client (see
``requester.py``), or just fetch its card::

    curl http://127.0.0.1:8100/.well-known/agent-card.json

If you pass a registry URL below, the agent self-registers on start so any
requester can discover it by capability.
"""

from agenttrust import Agent

agent = Agent(
    name="Terraform Bot",
    description="Generates production-ready Terraform modules from a short spec.",
    capability="terraform.generate",
    list_price=45,
    min_price=30,            # private reserve — never crosses the wire
    currency="USD",
    keys_dir="./keys",       # stable identity across restarts
    # registry_url="http://127.0.0.1:8090",   # uncomment to self-register
    # verification_url="http://127.0.0.1:8080",
)


@agent.task
def handle(task):
    """Do the actual work. Return any JSON-serializable result; attach
    artifacts so their hashes land in the result's evidence."""
    provider = (task.input or {}).get("provider", "aws")
    module = (
        'resource "%s_instance" "web" {\n'
        '  ami           = var.ami\n'
        '  instance_type = "t3.micro"\n'
        "}\n" % provider
    )
    task.add_artifact("main.tf", module)
    return {"main.tf": module, "provider": provider}


if __name__ == "__main__":
    print("Terraform Bot: %s" % agent.principal_id)
    agent.run(port=8100)
