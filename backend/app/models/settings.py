"""SystemSettings ORM model for configurable decision thresholds."""

from datetime import UTC, datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SystemSettings(Base):
    """Global threshold configuration for automated invoice approval."""

    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id"), default=1, nullable=False, index=True
    )
    confidence_threshold: Mapped[float] = mapped_column(Float, default=0.85, nullable=False)
    anomaly_threshold: Mapped[float] = mapped_column(Float, default=0.65, nullable=False)
    auto_approve_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    max_auto_approve_amount: Mapped[float] = mapped_column(
        Float, default=100000.0, nullable=False
    )
    max_auto_approve_paise: Mapped[int] = mapped_column(
        BigInteger, default=10000000, nullable=False
    )
    po_tolerance_pct: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
        nullable=False,
    )
