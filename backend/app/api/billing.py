"""Billing, usage metering, and subscription endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.services.billing import create_test_checkout, get_monthly_usage_count

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    """Test-mode subscription checkout payload."""

    plan: str
    provider: str = "razorpay"


@router.get("/usage")
def get_billing_usage(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return current organization's plan, monthly usage, and quota."""
    org = db.get(Organization, current_user.organization_id)
    used = get_monthly_usage_count(db, current_user.organization_id)
    return {
        "organization_id": current_user.organization_id,
        "organization_name": org.name if org else "Default",
        "plan": org.plan if org else "free",
        "monthly_invoice_limit": org.monthly_invoice_limit if org else 50,
        "invoices_used_this_month": used,
        "billing_provider": org.billing_provider if org else "razorpay",
        "subscription_status": org.subscription_status if org else "active",
    }


@router.post("/checkout")
def checkout_subscription(
    payload: CheckoutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> dict[str, Any]:
    """Upgrade organization plan via Stripe/Razorpay test-mode checkout."""
    return create_test_checkout(
        db=db,
        organization_id=current_user.organization_id,
        plan=payload.plan,
        provider=payload.provider,
    )
