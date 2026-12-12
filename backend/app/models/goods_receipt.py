"""Goods Receipt Note (GRN) ORM model for three-way matching."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class GoodsReceipt(Base):
    """Goods receipt record linked to a Purchase Order."""

    __tablename__ = "goods_receipts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    grn_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    po_id: Mapped[int] = mapped_column(
        ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    received_amount: Mapped[float] = mapped_column(Float, nullable=False)
    received_date: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    purchase_order = relationship("PurchaseOrder", back_populates="goods_receipts")
