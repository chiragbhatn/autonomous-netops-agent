#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
from auth import authenticate, require_role, UserContext
from audit import record_event


PROPOSALS_DIR = Path("proposals")


def list_proposals():
    PROPOSALS_DIR.mkdir(exist_ok=True)
    files = sorted(PROPOSALS_DIR.glob("*.json"))
    if not files:
        print("No proposals found in proposals/")
        return
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            status = data.get("status", "unknown")
        except Exception:
            status = "invalid"
        print(f.name, "->", status)


def update_proposal(fname: str, user: UserContext, approve: bool, approver_name: str = None):
    """Approve or deny a proposal.

    Role is enforced here so the function is fail-safe regardless of caller:
    only an admin can change a proposal's review state. `user` is the
    authenticated UserContext; `approver_name` optionally overrides the display
    name recorded in `reviewed_by` (defaults to the user's username).
    """
    require_role(user, ["admin"])
    reviewer = approver_name or user.username

    path = PROPOSALS_DIR / fname
    if not path.exists():
        print("Proposal not found:", fname)
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    data["status"] = "approved" if approve else "denied"
    data["reviewed_by"] = reviewer or "unknown"
    data["approved_at"] = datetime.now(timezone.utc).isoformat()
    data["reviewed_at"] = data["approved_at"]
    data["reason"] = data.get("reason") or ("Approved by operator" if approve else "Denied by operator")
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(f"Proposal {fname} {'approved' if approve else 'denied'} by {data['reviewed_by']}")
    record_event(
        "proposal_approved" if approve else "proposal_denied",
        user=reviewer or "unknown",
        role=user.role,
        resource=str(path),
        result=data["status"],
    )


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", action="store_true", help="List proposals")
    parser.add_argument("--approve", metavar="FILENAME", help="Approve proposal filename")
    parser.add_argument("--deny", metavar="FILENAME", help="Deny proposal filename")
    parser.add_argument("--approver", metavar="NAME", help="Name of approver (optional)")
    parser.add_argument("--user", required=True, help="Username (chirag or vikas)")
    parser.add_argument("--api-key", required=True, help="API key/token for the user")
    args = parser.parse_args()

    user = authenticate(args.user, args.api_key)
    if not user:
        record_event("login_failure", user=args.user, role="unknown", resource="proposal_cli", result="denied")
        raise SystemExit("Authentication failed: invalid username or API key")
    record_event("login_success", user=user.username, role=user.role, resource="proposal_cli", result="ok")

    if args.list:
        list_proposals()
        return
    if args.approve:
        update_proposal(args.approve, user, True, approver_name=args.approver)
        return
    if args.deny:
        update_proposal(args.deny, user, False, approver_name=args.approver)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
