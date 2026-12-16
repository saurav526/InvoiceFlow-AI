"""Authentication endpoints: signup, login, Google Sign-In, logout, and activity tracking."""

import re
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database import get_db
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.schemas.auth import LoginRequest, TokenResponse, UserRead
from app.services.activity import record_user_activity
from app.services.auth import create_access_token, hash_password, verify_password
from app.services.billing import PLAN_LIMITS

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupRequest(BaseModel):
    """Payload for registering a new user and organization."""

    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: str = Field(..., min_length=1, max_length=255)
    organization_name: str = Field(..., min_length=2, max_length=255)


class GoogleAuthRequest(BaseModel):
    """Google Identity ID token payload."""

    id_token: str = Field(..., min_length=10)
    organization_name: str | None = None


@router.post("/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new user & organization, log signup activity, and return JWT."""
    if db.query(User).filter(User.email == payload.email).first() is not None:
        raise HTTPException(status_code=409, detail="Email is already registered")

    base_slug = re.sub(r"[^a-z0-9]+", "-", payload.organization_name.lower()).strip("-") or "org"
    slug = base_slug
    counter = 1
    while db.query(Organization).filter(Organization.slug == slug).first() is not None:
        counter += 1
        slug = f"{base_slug}-{counter}"

    org = Organization(
        name=payload.organization_name.strip(),
        slug=slug,
        plan="free",
        monthly_invoice_limit=PLAN_LIMITS["free"],
    )
    db.add(org)
    db.flush()

    user = User(
        organization_id=org.id,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=UserRole.OWNER.value,
    )
    db.add(user)
    db.flush()

    record_user_activity(
        db=db,
        email=user.email,
        event_type="signup",
        user_id=user.id,
        organization_id=org.id,
        request=request,
        details={"organization": org.name, "role": user.role},
    )
    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate user with email/password, record activity log, and return JWT."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        record_user_activity(
            db=db,
            email=payload.email,
            event_type="login_failed",
            user_id=user.id if user else None,
            organization_id=user.organization_id if user else None,
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    record_user_activity(
        db=db,
        email=user.email,
        event_type="login",
        user_id=user.id,
        organization_id=user.organization_id,
        request=request,
    )
    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.post("/logout")
def logout(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Record explicit sign-out event in user_activity_logs."""
    record_user_activity(
        db=db,
        email=current_user.email,
        event_type="logout",
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        request=request,
    )
    return {"status": "logged_out"}


@router.get("/google/config")
def google_auth_config() -> dict[str, Any]:
    """Return Google Sign-In configuration status for the frontend."""
    settings = get_settings()
    return {
        "enabled": bool(settings.google_client_id),
        "client_id": settings.google_client_id or None,
    }


@router.post("/google", response_model=TokenResponse)
def google_signin(
    payload: GoogleAuthRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Verify Google ID token, provision or load user, record login, and return JWT."""
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured (set GOOGLE_CLIENT_ID in .env).",
        )

    resp = httpx.get(
        "https://oauth2.googleapis.com/tokeninfo",
        params={"id_token": payload.id_token},
        timeout=10.0,
    )
    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid Google ID token")
    info = resp.json()
    if info.get("aud") != settings.google_client_id:
        raise HTTPException(status_code=401, detail="Google token audience mismatch")

    email = str(info.get("email", "")).lower().strip()
    if not email:
        raise HTTPException(status_code=401, detail="Google token missing email")

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        org_name = payload.organization_name or f"{info.get('name', email.split('@')[0])} Org"
        base_slug = re.sub(r"[^a-z0-9]+", "-", org_name.lower()).strip("-") or "org"
        slug = base_slug
        idx = 1
        while db.query(Organization).filter(Organization.slug == slug).first() is not None:
            idx += 1
            slug = f"{base_slug}-{idx}"
        org = Organization(
            name=org_name,
            slug=slug,
            plan="free",
            monthly_invoice_limit=PLAN_LIMITS["free"],
        )
        db.add(org)
        db.commit()
        db.refresh(org)

        user = User(
            organization_id=org.id,
            email=email,
            hashed_password=hash_password(info.get("sub", email) + "_google_oauth"),
            full_name=str(info.get("name") or email),
            role=UserRole.OWNER.value,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    record_user_activity(
        db=db,
        email=user.email,
        event_type="google_login",
        user_id=user.id,
        organization_id=user.organization_id,
        request=request,
    )
    token = create_access_token(subject=user.email, role=user.role)
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.get("/me", response_model=UserRead)
def get_me(current_user: User = Depends(get_current_user)) -> User:
    """Return the currently authenticated user's profile."""
    return current_user
