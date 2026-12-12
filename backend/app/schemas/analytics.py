"""Dashboard analytics schemas."""

from pydantic import BaseModel


class VendorSpendItem(BaseModel):
    """Aggregated spend for a single vendor."""

    vendor_name: str
    total_spend: float
    invoice_count: int


class DashboardAnalytics(BaseModel):
    """KPI metrics and vendor spend chart data."""

    total_invoices: int
    processed_invoices: int
    auto_approved_count: int
    review_required_count: int
    rejected_count: int
    auto_approval_rate: float
    hours_saved_estimate: float
    errors_caught: int
    total_spend: float
    spend_by_vendor: list[VendorSpendItem]
