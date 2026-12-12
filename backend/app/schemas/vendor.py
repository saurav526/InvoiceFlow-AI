"""Vendor CRUD schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class VendorCreate(BaseModel):
    """Payload to create a vendor."""

    name: str = Field(..., min_length=1, max_length=255)
    gstin: str = Field(..., min_length=15, max_length=15)
    email: str | None = None
    category: str | None = None
    early_pay_discount_pct: float = 0.0
    is_msme: bool = False
    udyam_number: str | None = None
    bank_account_number: str | None = None
    bank_ifsc: str | None = None
    upi_id: str | None = None


class VendorUpdate(BaseModel):
    """Payload to partially update a vendor."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    gstin: str | None = Field(default=None, min_length=15, max_length=15)
    email: str | None = None
    category: str | None = None
    early_pay_discount_pct: float | None = None
    is_msme: bool | None = None
    udyam_number: str | None = None
    bank_account_number: str | None = None
    bank_ifsc: str | None = None
    upi_id: str | None = None


class VendorRead(BaseModel):
    """Vendor response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    gstin: str
    email: str | None
    category: str | None
    early_pay_discount_pct: float = 0.0
    is_msme: bool = False
    udyam_number: str | None = None
    bank_ifsc: str | None = None
    upi_id: str | None = None
    risk_score: int = 10
    created_at: datetime
