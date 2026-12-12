"""User activity tracking service for authentication and operational audit trail."""

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.activity import UserActivityLog


def record_user_activity(
    db: Session,
    email: str,
    event_type: str,
    user_id: int | None = None,
    organization_id: int | None = None,
    request: Request | None = None,
    details: dict[str, Any] | None = None,
) -> UserActivityLog:
    """Persist a user activity event (signup, login, logout, approval, export)."""
    ip_addr = request.client.host if request and request.client else None
    ua = request.headers.get("user-agent") if request else None
    entry = UserActivityLog(
        organization_id=organization_id,
        user_id=user_id,
        email=email,
        event_type=event_type,
        ip_address=ip_addr,
        user_agent=ua[:500] if ua else None,
        details=details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
