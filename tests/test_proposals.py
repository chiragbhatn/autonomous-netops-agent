import json
from pathlib import Path

import scripts.approve_proposal as proposal_cli


def test_update_proposal_adds_review_metadata(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    proposals_dir = tmp_path / "proposals"
    proposals_dir.mkdir()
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

    monkeypatch.setattr(proposal_cli, "PROPOSALS_DIR", proposals_dir)
    proposal_cli.update_proposal("CHG-402.json", "chirag", True)

    updated = json.loads(proposal_file.read_text(encoding="utf-8"))
    assert updated["status"] == "approved"
    assert updated["reviewed_by"] == "chirag"
    assert updated["reviewed_at"]
    assert updated["reason"] == "Ticket not approved"
