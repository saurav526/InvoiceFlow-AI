"""Node 2: Vision-capable LLM structured extraction agent."""

import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.models.invoice import Invoice, InvoiceLineItem
from app.models.vendor import Vendor
from app.services.audit import record_audit_log
from app.services.embeddings import compute_text_embedding
from app.services.llm import (
    LLMProvider,
    extract_with_model_routing,
)


def run_extraction_node(
    state: InvoiceGraphState,
    db: Session,
    llm: LLMProvider | None = None,
) -> dict[str, Any]:
    """Extract structured GST invoice fields with per-field confidence scores."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    file_bytes = Path(state["file_path"]).read_bytes()
    if llm is not None:
        result = llm.extract_invoice(file_bytes=file_bytes, mime_type=state["mime_type"])
        escalated = False
    else:
        result, escalated = extract_with_model_routing(
            file_bytes=file_bytes,
            mime_type=state["mime_type"],
        )
    extracted = result.data

    # Match existing vendor by GSTIN if present
    clean_gstin = extracted.vendor_gstin.strip().upper()
    vendor = db.query(Vendor).filter(Vendor.gstin == clean_gstin).first()

    invoice.vendor_id = vendor.id if vendor else None
    invoice.vendor_name = extracted.vendor_name.strip()
    invoice.vendor_gstin = clean_gstin
    invoice.invoice_number = extracted.invoice_number.strip()
    invoice.invoice_date = extracted.invoice_date.strip()
    invoice.due_date = extracted.due_date.strip() if extracted.due_date else None
    invoice.po_number = extracted.po_number.strip() if extracted.po_number else None
    invoice.currency = extracted.currency.strip().upper() or "INR"
    invoice.subtotal = float(extracted.subtotal)
    invoice.cgst = float(extracted.cgst)
    invoice.sgst = float(extracted.sgst)
    invoice.igst = float(extracted.igst)
    invoice.total = float(extracted.total)

    extracted_dict = extracted.model_dump()
    invoice.extracted_data = extracted_dict
    invoice.model_used = result.model_name or "gemini-2.5-flash"
    invoice.embedding = compute_text_embedding(
        f"{invoice.vendor_name} {invoice.vendor_gstin} {invoice.invoice_number}"
    )

    # Replace line items idempotently
    invoice.line_items.clear()
    for item in extracted.line_items:
        invoice.line_items.append(
            InvoiceLineItem(
                description=item.description,
                qty=item.qty,
                rate=item.rate,
                tax_percent=item.tax_percent,
                amount=item.amount,
            )
        )
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="extraction",
        inputs={"file_path": state["file_path"], "mime_type": state["mime_type"]},
        outputs={
            "vendor_name": invoice.vendor_name,
            "vendor_gstin": invoice.vendor_gstin,
            "invoice_number": invoice.invoice_number,
            "total": invoice.total,
            "line_item_count": len(extracted.line_items),
            "model_used": invoice.model_used,
            "escalated": escalated,
        },
        latency_ms=latency_ms,
        token_count=result.token_count,
        cost_usd=result.cost_usd,
        model_name=invoice.model_used,
    )
    return {"extracted_data": extracted_dict}
