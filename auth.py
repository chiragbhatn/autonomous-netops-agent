"""Simple two-user RBAC helper for the prototype.

Roles:
- chirag -> admin
- vikas -> read_only

Credentials are loaded from environment variables so they can be stored in `.env`.
App/user authentication uses API keys or tokens:
- chirag -> admin
- vikas -> read_only
"""

from dataclasses import dataclass
import os
from typing import Optional


@dataclass(frozen=True)
class UserContext:
    username: str
    role: str


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) else default


def load_user_catalog():
    """Return username->(api_key, role) mapping from environment.

    Defaults are aligned to the assignment's two users.
    """
    return {
        _env("ADMIN_USERNAME", "chirag"): {
            "api_key": _env("CHIRAG_API_KEY", "chirag-admin-token"),
            "role": "admin",
        },
        _env("READONLY_USERNAME", "vikas"): {
            "api_key": _env("VIKAS_API_KEY", "vikas-readonly-token"),
            "role": "read_only",
        },
    }


def authenticate(username: str, api_key: str) -> Optional[UserContext]:
    catalog = load_user_catalog()
    record = catalog.get(username)
    if not record:
        return None
    if api_key != record["api_key"]:
        return None
    return UserContext(username=username, role=record["role"])


def require_role(user: UserContext, allowed_roles):
    if user.role not in allowed_roles:
        raise PermissionError(
            f"User '{user.username}' with role '{user.role}' is not allowed. Required: {allowed_roles}"
        )


def is_admin(user: UserContext) -> bool:
    return user.role == "admin"
