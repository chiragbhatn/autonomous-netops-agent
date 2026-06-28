from __future__ import annotations

from pathlib import Path
from typing import Iterable

from auth import UserContext


def can_review_proposals(user: UserContext | None) -> bool:
    return bool(user and user.role == "admin")


def role_label(user: UserContext | None) -> str:
    if not user:
        return "Not signed in"
    return f"{user.username} ({user.role})"


def list_proposal_files(proposals_dir: Path) -> list[Path]:
    proposals_dir.mkdir(exist_ok=True)
    return sorted(proposals_dir.glob("*.json"))


def visible_review_actions(user: UserContext | None) -> Iterable[str]:
    if can_review_proposals(user):
        return ("Approve", "Deny")
    return ()
