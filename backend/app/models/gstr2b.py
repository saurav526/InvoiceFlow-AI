"""GSTR-2B filing record ORM model for GST portal reconciliation."""

from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class GSTR2BRecord(Base):
    """Supplier invoice entry imported from GSTR-2B JSON/CSV."""

    __tablename__ = "gstr2b_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_gstin: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    invoice_number: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    invoice_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    taxable_value_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    tax_amount_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    total_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    return_period: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
