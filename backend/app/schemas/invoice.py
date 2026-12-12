"""Invoice extraction, validation, and API response schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExtractedLineItem(BaseModel):
    """Single extracted invoice line item."""

    description: str = Field(..., description="Item or service description")
    qty: float = Field(..., ge=0, description="Quantity")
    rate: float = Field(..., ge=0, description="Unit rate before tax")
    tax_percent: float = Field(default=18.0, ge=0, le=100, description="GST percentage")
    amount: float = Field(..., ge=0, description="Line total before tax (qty * rate)")


class FieldConfidences(BaseModel):
    """Per-field extraction confidence scores between 0.0 and 1.0."""

    vendor_name: float = Field(default=0.9, ge=0.0, le=1.0)
    vendor_gstin: float = Field(default=0.9, ge=0.0, le=1.0)
    invoice_number: float = Field(default=0.9, ge=0.0, le=1.0)
    invoice_date: float = Field(default=0.9, ge=0.0, le=1.0)
    due_date: float = Field(default=0.85, ge=0.0, le=1.0)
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
    invoice_number: str
    invoice_date: str = Field(..., description="ISO date YYYY-MM-DD")
    due_date: str | None = Field(default=None, description="ISO date YYYY-MM-DD")
    po_number: str | None = Field(default=None, description="Optional Purchase Order number")
    line_items: list[ExtractedLineItem]
    subtotal: float = Field(..., ge=0)
    cgst: float = Field(default=0.0, ge=0)
    sgst: float = Field(default=0.0, ge=0)
    igst: float = Field(default=0.0, ge=0)
    total: float = Field(..., ge=0)
    currency: str = Field(default="INR")
    confidences: FieldConfidences = Field(default_factory=FieldConfidences)


class AuditLogRead(BaseModel):
    """Serialized agent node execution trace."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    node_name: str
    inputs: dict[str, Any] | None
    outputs: dict[str, Any] | None
    latency_ms: float
    token_count: int
    cost_usd: float
    model_name: str | None = None
    status: str
    created_at: datetime


class LineItemRead(BaseModel):
    """Serialized invoice line item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    description: str
    qty: float
    rate: float
    tax_percent: float
    amount: float


class InvoiceSummary(BaseModel):
    """Lightweight invoice item for list and queue views."""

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
    total: float | None
    anomaly_score: float | None
    export_status: str | None
    created_at: datetime
    updated_at: datetime


class InvoiceDetail(InvoiceSummary):
    """Full invoice detail including extracted data, validations, and agent trace."""

    file_path: str
    file_hash: str
    mime_type: str
    po_number: str | None
    subtotal: float | None
    cgst: float | None
    sgst: float | None
    igst: float | None
    extracted_data: dict[str, Any] | None
    validation_results: dict[str, Any] | None
    anomaly_explanation: str | None
    decision_reasons: list[str] | None
    export_path: str | None
    error_message: str | None
    reviewed_by: str | None
    line_items: list[LineItemRead] = []
    audit_logs: list[AuditLogRead] = []


class InvoiceEditRequest(BaseModel):
    """Human-in-the-loop edits to extracted invoice fields."""

    vendor_name: str | None = None
    vendor_gstin: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number: str | None = None
    subtotal: float | None = None
    cgst: float | None = None
    sgst: float | None = None
    igst: float | None = None
    total: float | None = None


class DecisionActionRequest(BaseModel):
    """Approve or reject action payload."""

    comment: str | None = None
