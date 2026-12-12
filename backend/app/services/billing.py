"""Usage metering and configurable ₹ Razorpay test-mode subscription management."""

from datetime import datetime, timezone
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.currency import format_inr
from app.models.organization import BillingInvoice, BillingPlan, Organization, UsageEvent

PLAN_LIMITS: dict[str, int] = {
    "free": 50,
    "starter": 100,
    "growth": 1000,
    "business": 10000,
    "pro": 1000,
    "enterprise": 50000,
}

DEFAULT_PLANS: list[dict[str, Any]] = [
    {"code": "starter", "name": "Starter", "monthly_price_paise": 99900, "monthly_invoice_limit": 100, "gst_rate_pct": 18.0},
    {"code": "growth", "name": "Growth", "monthly_price_paise": 499900, "monthly_invoice_limit": 1000, "gst_rate_pct": 18.0},
    {"code": "business", "name": "Business", "monthly_price_paise": 1499900, "monthly_invoice_limit": 10000, "gst_rate_pct": 18.0},
]


def ensure_default_plans(db: Session) -> list[BillingPlan]:
    """Seed configurable ₹ plans into billing_plans if empty."""
    existing = db.query(BillingPlan).order_by(BillingPlan.monthly_price_paise.asc()).all()
    if existing:
        return existing
    for p in DEFAULT_PLANS:
        db.add(BillingPlan(**p))
    db.commit()
    return db.query(BillingPlan).order_by(BillingPlan.monthly_price_paise.asc()).all()


def get_or_create_default_org(db: Session) -> Organization:
    """Ensure default organization id=1 exists."""
    org = db.get(Organization, 1)
    if org is None:
        org = Organization(
            id=1,
            name="Acme India Pvt Ltd",
            slug="acme-india",
            plan="growth",
            monthly_invoice_limit=PLAN_LIMITS["growth"],
        )
        db.add(org)
        db.commit()
        db.refresh(org)
    return org


def get_monthly_usage_count(db: Session, organization_id: int) -> int:
    """Count invoice_processed events in the current calendar month for an organization."""
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = (
        db.query(func.coalesce(func.sum(UsageEvent.quantity), 0))
        .filter(
            UsageEvent.organization_id == organization_id,
            UsageEvent.event_type == "invoice_processed",
            UsageEvent.created_at >= month_start,
        )
        .scalar()
    )
    return int(total or 0)


def check_org_quota(db: Session, organization_id: int) -> None:
    """Verify the organization has not exceeded its monthly invoice plan limit."""
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    used = get_monthly_usage_count(db, organization_id)
    if used >= org.monthly_invoice_limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Monthly invoice limit reached ({used}/{org.monthly_invoice_limit}) "
                f"on '{org.plan}' plan. Upgrade to continue."
            ),
        )


def record_usage_event(
    db: Session,
    organization_id: int,
    invoice_id: int | None = None,
    event_type: str = "invoice_processed",
    quantity: int = 1,
    cost_usd: float = 0.0,
) -> UsageEvent:
    """Record a metered usage event for an organization."""
    ev = UsageEvent(
        organization_id=organization_id,
        invoice_id=invoice_id,
        event_type=event_type,
        quantity=quantity,
        cost_usd=cost_usd,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


def create_test_checkout(
    db: Session,
    organization_id: int,
    plan: str,
    provider: str = "razorpay",
) -> dict[str, Any]:
    """Upgrade organization plan via Razorpay test mode and issue a GST-compliant billing invoice."""
    plans = {p.code: p for p in ensure_default_plans(db)}
    plan_obj = plans.get(plan.lower().strip())
    if plan_obj is None:
        raise HTTPException(status_code=400, detail=f"Unknown plan: {plan}")

    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")

    base_paise = plan_obj.monthly_price_paise
    gst_paise = int(round(base_paise * (plan_obj.gst_rate_pct / 100.0)))
    total_paise = base_paise + gst_paise

    org.plan = plan_obj.code
    org.monthly_invoice_limit = plan_obj.monthly_invoice_limit
    org.billing_provider = provider
    org.subscription_status = "active_test_mode"

    pay_ref = f"rzp_test_{uuid.uuid4().hex[:10]}"
    inv_num = f"IF-BILL-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"
    bill_inv = BillingInvoice(
        organization_id=org.id,
        invoice_number=inv_num,
        plan_code=plan_obj.code,
        base_amount_paise=base_paise,
        gst_rate_pct=plan_obj.gst_rate_pct,
        gst_amount_paise=gst_paise,
        total_paise=total_paise,
        provider=provider,
        payment_ref=pay_ref,
    )
    db.add(bill_inv)
    db.commit()
    db.refresh(org)

    return {
        "provider": provider,
        "mode": "test",
        "plan": org.plan,
        "monthly_invoice_limit": org.monthly_invoice_limit,
        "base_amount_paise": base_paise,
        "gst_rate_pct": plan_obj.gst_rate_pct,
        "gst_amount_paise": gst_paise,
        "total_paise": total_paise,
        "total_display": format_inr(total_paise),
        "billing_invoice_number": inv_num,
        "payment_ref": pay_ref,
        "checkout_url": f"https://test-checkout.{provider}.example/session/{org.slug}-{plan_obj.code}",
        "status": "activated",
    }
