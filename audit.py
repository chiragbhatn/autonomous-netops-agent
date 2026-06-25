"""Tiny JSONL audit logger for the prototype.

Events are appended to `logs/audit.log` by default. The path can be overridden
with `AUDIT_LOG_PATH` in the environment.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


def _audit_path() -> Path:
    return Path(os.getenv("AUDIT_LOG_PATH", "logs/audit.log"))


def record_event(action: str, user: str = "system", role: str = "unknown", resource: str = "", result: str = "ok", **details: Any) -> None:
    path = _audit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user": user,
        "role": role,
        "action": action,
        "resource": resource,
        "result": result,
        "details": details,
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload) + "\n")
