"""Billing, configurable ₹ plans, GST subscription invoices, and usage metering endpoints."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.organization import BillingInvoice, Organization
from app.models.user import User, UserRole
from app.services.billing import (
    create_test_checkout,
    ensure_default_plans,
    get_monthly_usage_count,
)

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    """Test-mode subscription checkout payload."""

    plan: str
    provider: str = "razorpay"


@router.get("/plans")
def list_billing_plans(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """Return configurable ₹ subscription plans with 18% GST breakdown."""
    plans = ensure_default_plans(db)
    return [
        {
            "code": p.code,
            "name": p.name,
            "monthly_price_paise": p.monthly_price_paise,
            "monthly_invoice_limit": p.monthly_invoice_limit,
            "gst_rate_pct": p.gst_rate_pct,
            "gst_amount_paise": int(round(p.monthly_price_paise * (p.gst_rate_pct / 100.0))),
            "total_with_gst_paise": p.monthly_price_paise
            + int(round(p.monthly_price_paise * (p.gst_rate_pct / 100.0))),
        }
        for p in plans
    ]


@router.get("/invoices")
def list_billing_invoices(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List GST-compliant subscription invoices for the organization."""
    rows = (
        db.query(BillingInvoice)
        .filter(BillingInvoice.organization_id == current_user.organization_id)
        .order_by(BillingInvoice.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "invoice_number": r.invoice_number,
            "plan_code": r.plan_code,
            "sac_code": r.sac_code,
            "base_amount_paise": r.base_amount_paise,
            "gst_rate_pct": r.gst_rate_pct,
            "gst_amount_paise": r.gst_amount_paise,
            "total_paise": r.total_paise,
            "provider": r.provider,
            "payment_ref": r.payment_ref,
            "created_at": r.created_at,
        }
        for r in rows
    ]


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
    """Upgrade organization plan via Razorpay test-mode checkout and issue GST invoice."""
    return create_test_checkout(
        db=db,
        organization_id=current_user.organization_id,
        plan=payload.plan,
        provider=payload.provider,
    )
