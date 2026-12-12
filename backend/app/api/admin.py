"""Admin endpoints for managing organizations and users."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.database import get_db
from app.models.activity import UserActivityLog
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.schemas.auth import UserRead
from app.services.auth import hash_password
from app.services.billing import PLAN_LIMITS

router = APIRouter(prefix="/admin", tags=["admin"])


class OrgCreate(BaseModel):
    """Create a new tenant organization."""

    name: str
    slug: str
    plan: str = "free"


class OrgRead(BaseModel):
    """Serialized organization."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    plan: str
    monthly_invoice_limit: int
    subscription_status: str
    created_at: datetime


class AdminUserCreate(BaseModel):
    """Create a user inside an organization."""

    email: EmailStr
    password: str
    full_name: str
    role: str = UserRole.ACCOUNTANT.value
    organization_id: int | None = None


@router.get("/organizations", response_model=list[OrgRead])
def list_organizations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> list[Organization]:
    """List the current user's organization (strictly tenant-scoped)."""
    return (
        db.query(Organization)
        .filter(Organization.id == current_user.organization_id)
        .order_by(Organization.id.asc())
        .all()
    )


@router.post("/organizations", response_model=OrgRead, status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrgCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> Organization:
    """Create a new tenant organization."""
    if db.query(Organization).filter(Organization.slug == payload.slug).first():
        raise HTTPException(status_code=409, detail="Organization slug already exists")
    org = Organization(
        name=payload.name,
        slug=payload.slug,
        plan=payload.plan,
        monthly_invoice_limit=PLAN_LIMITS.get(payload.plan, 50),
    )
    db.add(org)
    db.commit()
    db.refresh(org)
    return org


@router.get("/users", response_model=list[UserRead])
def list_org_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> list[User]:
    """List users belonging to the admin's organization."""
    return (
        db.query(User)
        .filter(User.organization_id == current_user.organization_id)
        .order_by(User.id.asc())
        .all()
    )


@router.post("/users", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_org_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> User:
    """Create a new user strictly inside the current user's organization."""
    if (
        payload.organization_id is not None
        and payload.organization_id != current_user.organization_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot create users in another organization.",
        )
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        organization_id=current_user.organization_id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/activity")
def list_user_activity(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> list[dict[str, object]]:
    """Return recent authentication and operational activity logs for the organization."""
    rows = (
        db.query(UserActivityLog)
        .filter(UserActivityLog.organization_id == current_user.organization_id)
        .order_by(UserActivityLog.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": r.id,
            "email": r.email,
            "event_type": r.event_type,
            "ip_address": r.ip_address,
            "details": r.details,
            "created_at": r.created_at,
        }
        for r in rows
    ]
