"""Dashboard analytics schemas with paise-exact INR amounts."""

from pydantic import BaseModel


class VendorSpendItem(BaseModel):
    """Aggregated spend for a single vendor in integer paise."""

    vendor_name: str
    total_spend_paise: int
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
    inr_saved_estimate_paise: int
    errors_caught: int
    total_spend_paise: int
    itc_at_risk_paise: int = 0
    upcoming_payables_paise: int = 0
    spend_by_vendor: list[VendorSpendItem]
