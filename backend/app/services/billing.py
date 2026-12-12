"""Usage metering and Stripe/Razorpay test-mode subscription management."""

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.organization import Organization, UsageEvent

PLAN_LIMITS: dict[str, int] = {
    "free": 50,
    "pro": 1000,
    "enterprise": 50000,
}

PLAN_PRICES_INR: dict[str, int] = {
    "free": 0,
    "pro": 4999,
    "enterprise": 19999,
}


def get_or_create_default_org(db: Session) -> Organization:
    """Ensure default organization id=1 exists."""
    org = db.get(Organization, 1)
    if org is None:
        org = Organization(
            id=1,
            name="Acme India Pvt Ltd",
            slug="acme-india",
            plan="pro",
            monthly_invoice_limit=PLAN_LIMITS["pro"],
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
    """Create a Stripe or Razorpay test-mode subscription upgrade and apply plan limits."""
    if plan not in PLAN_LIMITS:
        raise HTTPException(status_code=400, detail=f"Unknown plan: {plan}")
    org = db.get(Organization, organization_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Organization not found")

    org.plan = plan
    org.monthly_invoice_limit = PLAN_LIMITS[plan]
    org.billing_provider = provider
    org.subscription_status = "active_test_mode"
    db.commit()
    db.refresh(org)

    return {
        "provider": provider,
        "mode": "test",
        "plan": org.plan,
        "monthly_invoice_limit": org.monthly_invoice_limit,
        "amount_inr": PLAN_PRICES_INR[plan],
        "checkout_url": f"https://test-checkout.{provider}.example/session/{org.slug}-{plan}",
        "status": "activated",
    }
