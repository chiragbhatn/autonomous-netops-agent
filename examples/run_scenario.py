import argparse
import os
import sys
import json
# ensure project root is on sys.path so local packages import correctly when
# running the script directly (python examples/run_scenario.py)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from dotenv import load_dotenv
import importlib
from auth import authenticate
from audit import record_event


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--intent", required=True, help="Natural language intent")
    parser.add_argument("--user", required=True, help="Username (chirag or vikas)")
    parser.add_argument("--api-key", required=True, help="API key/token for the user")
    args = parser.parse_args()

    user = authenticate(args.user, args.api_key)
    if not user:
        record_event("login_failure", user=args.user, role="unknown", resource="scenario_runner", result="denied")
        raise SystemExit("Authentication failed: invalid username or API key")
    os.environ["APP_USER_ROLE"] = user.role
    os.environ["APP_USERNAME"] = user.username
    record_event("login_success", user=user.username, role=user.role, resource="scenario_runner", result="ok")

    # dynamic imports to avoid top-level import issues
    itsm_mod = importlib.import_module("tools.itsm")
    net_mod = importlib.import_module("tools.network_cli")
    know_mod = importlib.import_module("tools.knowledge")
    ipam_mod = importlib.import_module("tools.ipam")
    agent_mod = importlib.import_module("agent.agent")

    itsm = itsm_mod.ITSMQueryTool()
    network = net_mod.NetworkCLITool()
    knowledge = know_mod.KnowledgeRetrievalTool()
    ipam = ipam_mod.IPAMQueryTool()

    agent = agent_mod.AutonomousAgent(itsm, network, knowledge, ipam_tool=ipam)
    result = agent.run(args.intent)

    print("--- Advisory ---")
    print(result["advisory"])
    print(f"--- User: {user.username} ({user.role}) ---")
    print("--- Trace JSON saved to trace.json ---")
    with open("trace.json", "w", encoding="utf-8") as f:
        json.dump(result["trace"], f, indent=2)


if __name__ == "__main__":
    main()
