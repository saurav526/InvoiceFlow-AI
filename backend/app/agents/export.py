"""Node 6: Accounting export node using MockTallyConnector."""

import time
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.connectors.base import AccountingConnector
from app.connectors.mock_tally import MockTallyConnector
from app.models.invoice import Invoice, InvoiceStatus
from app.services.audit import record_audit_log


def export_invoice_record(
    db: Session,
    invoice: Invoice,
    connector: AccountingConnector | None = None,
) -> dict[str, Any]:
    """Export an approved invoice via the configured accounting connector."""
    start = time.perf_counter()
    active_connector = connector or MockTallyConnector()
    payload = {
        "id": invoice.id,
        "vendor_name": invoice.vendor_name,
        "vendor_gstin": invoice.vendor_gstin,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "due_date": invoice.due_date,
        "currency": invoice.currency,
        "subtotal": float(invoice.subtotal or 0),
        "cgst": float(invoice.cgst or 0),
        "sgst": float(invoice.sgst or 0),
        "igst": float(invoice.igst or 0),
        "total": float(invoice.total or 0),
    }
    res = active_connector.export_invoice(payload)

    invoice.export_status = res.status
    invoice.export_path = res.export_path
    invoice.status = InvoiceStatus.EXPORTED.value
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    outputs = {
        "export_status": res.status,
        "connector": res.connector_name,
        "export_path": res.export_path,
        "external_id": res.external_id,
        "message": res.message,
    }
    record_audit_log(
        db=db,
        invoice_id=invoice.id,
        node_name="export",
        inputs={"invoice_id": invoice.id, "invoice_number": invoice.invoice_number},
        outputs=outputs,
        latency_ms=latency_ms,
    )
    return {
        "export_status": res.status,
        "export_path": res.export_path or "",
    }


def run_export_node(state: InvoiceGraphState, db: Session) -> dict[str, Any]:
    """LangGraph node wrapper for exporting approved invoices."""
    invoice = db.get(Invoice, state["invoice_id"])
    if invoice is None:
        raise ValueError(f"Invoice {state['invoice_id']} not found")
    return export_invoice_record(db=db, invoice=invoice)
