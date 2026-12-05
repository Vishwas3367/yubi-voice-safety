from __future__ import annotations

from enum import Enum
import hmac

from fastapi import Depends, Header, HTTPException, status

from voice_safety.core.config import get_settings


class Role(str, Enum):
    INGEST = "ingest"
    REVIEWER = "reviewer"
    ADMIN = "admin"


def _role_for_key(api_key: str | None) -> Role | None:
    settings = get_settings()
    if not api_key:
        return None
    candidates = (
        (settings.api_ingest_key, Role.INGEST),
        (settings.api_reviewer_key, Role.REVIEWER),
        (settings.api_admin_key, Role.ADMIN),
    )
    for expected, role in candidates:
        if expected and hmac.compare_digest(api_key, expected):
            return role
    return None


def get_role(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> Role:
    role = _role_for_key(x_api_key)
    if role is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key")
    return role


def require_roles(*allowed: Role):
    def checker(role: Role = Depends(get_role)) -> Role:
        if role == Role.ADMIN:
            return role
        if role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return role

    return checker
