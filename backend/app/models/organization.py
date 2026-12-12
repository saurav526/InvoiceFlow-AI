"""Organization and UsageEvent ORM models for multi-tenancy and billing."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Organization(Base):
    """Tenant organization owning users, vendors, invoices, and subscription plan."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    plan: Mapped[str] = mapped_column(String(32), default="free", nullable=False)
    monthly_invoice_limit: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    billing_provider: Mapped[str] = mapped_column(String(32), default="razorpay", nullable=False)
    subscription_status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class BillingPlan(Base):
    """Configurable ₹ subscription plan (Starter, Growth, Business)."""

    __tablename__ = "billing_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    monthly_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_invoice_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    gst_rate_pct: Mapped[float] = mapped_column(Float, default=18.0, nullable=False)


class BillingInvoice(Base):
    """GST-compliant subscription invoice generated on plan checkout."""

    __tablename__ = "billing_invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    plan_code: Mapped[str] = mapped_column(String(32), nullable=False)
    sac_code: Mapped[str] = mapped_column(String(16), default="998314", nullable=False)
    base_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    gst_rate_pct: Mapped[float] = mapped_column(Float, default=18.0, nullable=False)
    gst_amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="razorpay", nullable=False)
    payment_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class UsageEvent(Base):
    """Per-invoice usage metering event for billing and plan quota enforcement."""

    __tablename__ = "usage_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    invoice_id: Mapped[int | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(64), default="invoice_processed", nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
