"""Node 1: Ingestion node for invoice file verification and status initialization."""

import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.models.invoice import Invoice, InvoiceStatus
from app.services.audit import record_audit_log


def run_ingestion_node(
    state: InvoiceGraphState,
    db: Session,
) -> dict[str, Any]:
    """Verify the uploaded invoice file exists and mark status as processing."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    file_path = Path(invoice.file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Invoice file missing at {file_path}")

    invoice.status = InvoiceStatus.PROCESSING.value
    invoice.error_message = None
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    outputs = {
        "status": invoice.status,
        "file_path": str(file_path),
        "file_size_bytes": file_path.stat().st_size,
    }
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="ingestion",
        inputs={"invoice_id": invoice_id, "original_filename": invoice.original_filename},
        outputs=outputs,
        latency_ms=latency_ms,
    )
    return {
        "file_path": str(file_path),
        "mime_type": invoice.mime_type,
        "original_filename": invoice.original_filename,
    }
