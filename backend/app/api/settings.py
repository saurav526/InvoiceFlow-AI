"""Threshold settings endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.agents.decision import get_or_create_settings
from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.settings import SystemSettings
from app.models.user import User, UserRole
from app.schemas.settings import SettingsRead, SettingsUpdate

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SettingsRead)
def read_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SystemSettings:
    """Get current decision threshold configuration for the user's organization."""
    return get_or_create_settings(db, organization_id=current_user.organization_id)


@router.patch("", response_model=SettingsRead)
def update_settings(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> SystemSettings:
    """Update decision thresholds (admin only)."""
    row = get_or_create_settings(db, organization_id=current_user.organization_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return row
