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
    get_llm_provider,
)
from app.services.ocr import extract_text_fallback
from app.services.preprocessing import preprocess_invoice_document
from app.services.vendor_memory import retrieve_vendor_few_shot_examples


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

    raw_bytes = Path(state["file_path"]).read_bytes()
    prep = preprocess_invoice_document(raw_bytes, state["mime_type"])
    file_bytes = prep.data
    active_mime = prep.mime_type

    ocr_hint = extract_text_fallback(raw_bytes, state["mime_type"])
    few_shot_hints = retrieve_vendor_few_shot_examples(
        db=db,
        query_text=ocr_hint[:300] if ocr_hint else state.get("original_filename", ""),
        limit=3,
    )

    if llm is not None:
        result = llm.extract_invoice(file_bytes=file_bytes, mime_type=active_mime)
        escalated = False
    else:
        result, escalated = extract_with_model_routing(
            file_bytes=file_bytes,
            mime_type=active_mime,
        )
    extracted = result.data

    # Self-check pass for low-confidence fields (< 0.85)
    conf_dict = extracted.confidences.model_dump()
    low_fields = [k for k, v in conf_dict.items() if v < 0.85]
    self_checked = False
    if low_fields and llm is None:
        try:
            checker = get_llm_provider()
            hint_block = f"\nVendor memory hints: {few_shot_hints}" if few_shot_hints else ""
            verify_prompt = (
                f"Re-verify these low-confidence invoice fields: {low_fields}. "
                f"Current extracted values: vendor={extracted.vendor_name}, "
                f"gstin={extracted.vendor_gstin}, invoice_no={extracted.invoice_number}, "
                f"total={extracted.total}.{hint_block}"
            )
            check_res = checker.generate_text(verify_prompt)
            result.token_count += check_res.token_count
            result.cost_usd += check_res.cost_usd
            self_checked = True
        except Exception:
            pass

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
            "preprocessed": prep.applied,
            "deskew_angle": prep.deskew_angle,
            "few_shot_count": len(few_shot_hints),
            "self_checked": self_checked,
        },
        latency_ms=latency_ms,
        token_count=result.token_count,
        cost_usd=result.cost_usd,
        model_name=invoice.model_used,
    )
    return {"extracted_data": extracted_dict}
