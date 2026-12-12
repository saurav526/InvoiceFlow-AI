"""Stub Zoho Books connector behind the AccountingConnector interface."""

from typing import Any

from app.connectors.base import AccountingConnector, ExportResult


class ZohoBooksConnector(AccountingConnector):
    """Stub connector demonstrating multi-ERP extensibility."""

    def __init__(self, organization_id: str = "demo-org") -> None:
        self._organization_id = organization_id

    def export_invoice(self, invoice_payload: dict[str, Any]) -> ExportResult:
        invoice_id = invoice_payload.get("id", "unknown")
        return ExportResult(
            status="stub_ready",
            connector_name="ZohoBooks",
            external_id=f"ZOHO-BILL-{invoice_id}",
            message=(
                f"Stubbed Zoho Books bill payload prepared for org {self._organization_id}"
            ),
        )
