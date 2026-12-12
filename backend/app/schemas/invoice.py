"""Invoice extraction, validation, and API response schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FieldBoundingBox(BaseModel):
    """Normalized bounding box (0.0-1.0) for highlighting an extracted field on the document."""

    field_name: str
    page: int = 1
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(ge=0.0, le=1.0)
    height: float = Field(ge=0.0, le=1.0)


class BankDetails(BaseModel):
    """Supplier bank / UPI payment details extracted from invoice."""

    account_number: str | None = None
    ifsc: str | None = None
    upi_id: str | None = None


class ExtractedLineItem(BaseModel):
    """Single extracted invoice line item."""

    hsn_sac: str | None = Field(default=None, description="HSN or SAC code (4-8 digits)")
    description: str = Field(..., description="Item or service description")
    qty: float = Field(..., ge=0, description="Quantity")
    rate: float = Field(..., ge=0, description="Unit rate before tax")
    tax_percent: float = Field(default=18.0, ge=0, le=100, description="GST percentage")
    amount: float = Field(..., ge=0, description="Line total before tax (qty * rate)")


class FieldConfidences(BaseModel):
    """Per-field extraction confidence scores between 0.0 and 1.0."""

    vendor_name: float = Field(default=0.9, ge=0.0, le=1.0)
    vendor_gstin: float = Field(default=0.9, ge=0.0, le=1.0)
    buyer_gstin: float = Field(default=0.9, ge=0.0, le=1.0)
    invoice_number: float = Field(default=0.9, ge=0.0, le=1.0)
    invoice_date: float = Field(default=0.9, ge=0.0, le=1.0)
    due_date: float = Field(default=0.85, ge=0.0, le=1.0)
    place_of_supply: float = Field(default=0.9, ge=0.0, le=1.0)
    line_items: float = Field(default=0.9, ge=0.0, le=1.0)
    subtotal: float = Field(default=0.9, ge=0.0, le=1.0)
    cgst: float = Field(default=0.9, ge=0.0, le=1.0)
    sgst: float = Field(default=0.9, ge=0.0, le=1.0)
    igst: float = Field(default=0.9, ge=0.0, le=1.0)
    total: float = Field(default=0.9, ge=0.0, le=1.0)
    currency: float = Field(default=0.95, ge=0.0, le=1.0)


class ExtractedInvoiceData(BaseModel):
    """Structured output schema returned by the Extraction Agent."""

    vendor_name: str
    vendor_gstin: str
    buyer_gstin: str | None = None
    place_of_supply: str | None = None
    invoice_number: str
    invoice_date: str = Field(..., description="ISO date YYYY-MM-DD")
    due_date: str | None = Field(default=None, description="ISO date YYYY-MM-DD")
    po_number: str | None = Field(default=None, description="Optional Purchase Order number")
    line_items: list[ExtractedLineItem]
    subtotal: float = Field(..., ge=0)
    cgst: float = Field(default=0.0, ge=0)
    sgst: float = Field(default=0.0, ge=0)
    igst: float = Field(default=0.0, ge=0)
    cess: float = Field(default=0.0, ge=0)
    tcs: float = Field(default=0.0, ge=0)
    round_off: float = Field(default=0.0)
    total: float = Field(..., ge=0)
    currency: str = Field(default="INR")
    exchange_rate: float = Field(default=1.0)
    bank_details: BankDetails | None = None
    irn: str | None = None
    eway_bill_number: str | None = None
    qr_present: bool = False
    bounding_boxes: list[FieldBoundingBox] = Field(default_factory=list)
    confidences: FieldConfidences = Field(default_factory=FieldConfidences)


class AuditLogRead(BaseModel):
    """Serialized agent node execution trace."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    node_name: str
    inputs: dict[str, Any] | None
    outputs: dict[str, Any] | None
    latency_ms: Decimal
    token_count: int
    cost_usd: Decimal
    cost_inr: Decimal = Decimal("0.0000")
    model_name: str | None = None
    status: str
    created_at: datetime


class LineItemRead(BaseModel):
    """Serialized invoice line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    hsn_sac: str | None = None
    description: str
    qty: Decimal
    rate_paise: int
    tax_percent: Decimal
    amount_paise: int


class InvoiceSummary(BaseModel):
    """Lightweight invoice item for list and queue views (money in paise)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    status: str
    vendor_id: int | None
    vendor_name: str | None
    vendor_gstin: str | None
    invoice_number: str | None
    invoice_date: str | None
    due_date: str | None
    currency: str
    total_paise: int | None = None
    inr_total_paise: int | None = None
    anomaly_score: Decimal | None = None
    export_status: str | None
    created_at: datetime
    updated_at: datetime


class InvoiceDetail(InvoiceSummary):
    """Full invoice detail including extracted data, validations, and agent trace."""

    file_path: str
    file_hash: str
    mime_type: str
    buyer_gstin: str | None = None
    place_of_supply: str | None = None
    po_number: str | None
    subtotal_paise: int | None = None
    cgst_paise: int | None = None
    sgst_paise: int | None = None
    igst_paise: int | None = None
    cess_paise: int | None = None
    tcs_paise: int | None = None
    round_off_paise: int | None = None
    exchange_rate: Decimal = Decimal("1.0")
    exchange_rate_source: str | None = None
    exchange_rate_date: str | None = None
    bank_details: dict[str, Any] | None = None
    irn: str | None = None
    eway_bill_number: str | None = None
    qr_present: bool = False
    tds_section: str | None = None
    tds_amount_paise: int = 0
    net_payable_paise: int | None = None
    gstr2b_status: str = "pending"
    itc_at_risk_paise: int = 0
    compliance_results: dict[str, Any] | None = None
    extracted_data: dict[str, Any] | None
    validation_results: dict[str, Any] | None
    three_way_match: dict[str, Any] | None = None
    anomaly_explanation: str | None
    decision_reasons: list[str] | None
    model_used: str | None = None
    export_path: str | None
    error_message: str | None
    reviewed_by: str | None
    line_items: list[LineItemRead] = []
    audit_logs: list[AuditLogRead] = []


class InvoiceEditRequest(BaseModel):
    """Human-in-the-loop edits to extracted invoice fields."""

    vendor_name: str | None = None
    vendor_gstin: str | None = None
    buyer_gstin: str | None = None
    place_of_supply: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number: str | None = None
    subtotal_paise: int | None = None
    cgst_paise: int | None = None
    sgst_paise: int | None = None
    igst_paise: int | None = None
    total_paise: int | None = None


class DecisionActionRequest(BaseModel):
    """Approve or reject action payload."""

    comment: str | None = None
