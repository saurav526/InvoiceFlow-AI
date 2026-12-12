"""System threshold settings schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SettingsRead(BaseModel):
    """Current threshold configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    confidence_threshold: float
    anomaly_threshold: float
    auto_approve_enabled: bool
    max_auto_approve_paise: int
    po_tolerance_pct: float
    updated_at: datetime


class SettingsUpdate(BaseModel):
    """Update threshold configuration."""

    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    anomaly_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    auto_approve_enabled: bool | None = None
    max_auto_approve_paise: int | None = Field(default=None, ge=0)
    po_tolerance_pct: float | None = Field(default=None, ge=0.0, le=50.0)
