"""Invoice and InvoiceLineItem ORM models with integer-paise money storage."""

from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.currency import from_paise, to_paise
from app.database import Base
from app.models.types import EmbeddingVector


class InvoiceStatus(str, Enum):
    """Lifecycle states for an invoice in the processing pipeline."""

    RECEIVED = "received"
    PROCESSING = "processing"
    REVIEW_REQUIRED = "review_required"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPORTED = "exported"
    FAILED = "failed"


class Invoice(Base):
    """Processed invoice record with paise-exact INR amounts."""

    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id"), default=1, nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(64), default="application/pdf", nullable=False)

    status: Mapped[str] = mapped_column(
        String(32), default=InvoiceStatus.RECEIVED.value, nullable=False, index=True
    )

    vendor_id: Mapped[int | None] = mapped_column(
        ForeignKey("vendors.id"), nullable=True, index=True
    )
    vendor_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vendor_gstin: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    buyer_gstin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    place_of_supply: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    invoice_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    due_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    po_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    grn_number: Mapped[str | None] = mapped_column(String(64), nullable=True)

    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    exchange_rate: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), default=Decimal("1.000000"), nullable=False
    )
    exchange_rate_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exchange_rate_date: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Money stored strictly as integer paise (1 INR = 100 paise)
    subtotal_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cgst_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sgst_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    igst_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cess_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    tcs_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    round_off_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    total_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    inr_total_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    bank_details: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    bank_details_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    irn: Mapped[str | None] = mapped_column(String(128), nullable=True)
    eway_bill_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    qr_present: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Compliance & TDS fields (Milestone 3)
    tds_section: Mapped[str | None] = mapped_column(String(16), nullable=True)
    tds_amount_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    net_payable_paise: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    gstr2b_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    itc_at_risk_paise: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    compliance_results: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    extracted_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    validation_results: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    three_way_match: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    anomaly_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    anomaly_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision_reasons: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(64), nullable=True)

    export_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    export_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(EmbeddingVector(384), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    vendor = relationship("Vendor", back_populates="invoices")
    line_items = relationship(
        "InvoiceLineItem", back_populates="invoice", cascade="all, delete-orphan"
    )
    audit_logs = relationship(
        "AuditLog", back_populates="invoice", cascade="all, delete-orphan"
    )

    @property
    def subtotal(self) -> Decimal | None:
        return from_paise(self.subtotal_paise) if self.subtotal_paise is not None else None

    @subtotal.setter
    def subtotal(self, value: Decimal | int | str | None) -> None:
        self.subtotal_paise = to_paise(value) if value is not None else None

    @property
    def cgst(self) -> Decimal | None:
        return from_paise(self.cgst_paise) if self.cgst_paise is not None else None

    @cgst.setter
    def cgst(self, value: Decimal | int | str | None) -> None:
        self.cgst_paise = to_paise(value) if value is not None else None

    @property
    def sgst(self) -> Decimal | None:
        return from_paise(self.sgst_paise) if self.sgst_paise is not None else None

    @sgst.setter
    def sgst(self, value: Decimal | int | str | None) -> None:
        self.sgst_paise = to_paise(value) if value is not None else None

    @property
    def igst(self) -> Decimal | None:
        return from_paise(self.igst_paise) if self.igst_paise is not None else None

    @igst.setter
    def igst(self, value: Decimal | int | str | None) -> None:
        self.igst_paise = to_paise(value) if value is not None else None

    @property
    def total(self) -> Decimal | None:
        return from_paise(self.total_paise) if self.total_paise is not None else None

    @total.setter
    def total(self, value: Decimal | int | str | None) -> None:
        self.total_paise = to_paise(value) if value is not None else None


class InvoiceLineItem(Base):
    """Extracted line item belonging to an invoice."""

    __tablename__ = "invoice_line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    hsn_sac: Mapped[str | None] = mapped_column(String(16), nullable=True)
    description: Mapped[str] = mapped_column(String(512), nullable=False)
    qty: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    rate_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tax_percent: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("18.00"), nullable=False
    )
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)

    invoice = relationship("Invoice", back_populates="line_items")

    @property
    def rate(self) -> Decimal:
        return from_paise(self.rate_paise)

    @property
    def amount(self) -> Decimal:
        return from_paise(self.amount_paise)
