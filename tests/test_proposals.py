import json
from pathlib import Path

import pytest

import scripts.approve_proposal as proposal_cli
from auth import UserContext


ADMIN = UserContext(username="chirag", role="admin")
READONLY = UserContext(username="vikas", role="read_only")


def _write_pending(proposals_dir):
    proposals_dir.mkdir(exist_ok=True)
    proposal_file = proposals_dir / "CHG-402.json"
    proposal_file.write_text(
        json.dumps(
            {
                "status": "pending_review",
                "reason": "Ticket not approved",
                "created_by": "chirag",
                "created_at": "2026-06-24T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    return proposal_file


def test_update_proposal_adds_review_metadata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    proposals_dir = tmp_path / "proposals"
    proposal_file = _write_pending(proposals_dir)

    monkeypatch.setattr(proposal_cli, "PROPOSALS_DIR", proposals_dir)
    proposal_cli.update_proposal("CHG-402.json", ADMIN, True)

    updated = json.loads(proposal_file.read_text(encoding="utf-8"))
    assert updated["status"] == "approved"
    assert updated["reviewed_by"] == "chirag"
    assert updated["reviewed_at"]
    assert updated["reason"] == "Ticket not approved"


def test_update_proposal_blocks_read_only_user(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    proposals_dir = tmp_path / "proposals"
    proposal_file = _write_pending(proposals_dir)
    monkeypatch.setattr(proposal_cli, "PROPOSALS_DIR", proposals_dir)

    # Role is enforced inside update_proposal itself -> fail-safe regardless of caller.
    with pytest.raises(PermissionError):
        proposal_cli.update_proposal("CHG-402.json", READONLY, True)

    # The proposal must be untouched after the blocked attempt.
    unchanged = json.loads(proposal_file.read_text(encoding="utf-8"))
    assert unchanged["status"] == "pending_review"
