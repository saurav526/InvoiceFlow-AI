"""Node 4: ML anomaly detection + short LLM explanation."""

import time
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.ml.anomaly_detector import detect_amount_anomaly
from app.models.invoice import Invoice, InvoiceStatus
from app.security.injection_guard import sanitize_untrusted_text
from app.services.audit import record_audit_log
from app.services.llm import LLMProvider, get_llm_provider


def run_anomaly_node(
    state: InvoiceGraphState,
    db: Session,
    llm: LLMProvider | None = None,
) -> dict[str, Any]:
    """Score invoice amount against vendor history and generate a short explanation."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    total = float(invoice.total or 0.0)
    history_query = db.query(Invoice.total).filter(
        Invoice.id != invoice_id,
        Invoice.total.isnot(None),
        Invoice.status.in_(
            [
                InvoiceStatus.APPROVED.value,
                InvoiceStatus.EXPORTED.value,
                InvoiceStatus.REVIEW_REQUIRED.value,
            ]
        ),
    )
    if invoice.vendor_id is not None:
        history_amounts = [
            float(row[0])
            for row in history_query.filter(Invoice.vendor_id == invoice.vendor_id).all()
            if row[0] is not None
        ]
    elif invoice.vendor_gstin:
        history_amounts = [
            float(row[0])
            for row in history_query.filter(Invoice.vendor_gstin == invoice.vendor_gstin).all()
            if row[0] is not None
        ]
    else:
        history_amounts = []
    anomaly_res = detect_amount_anomaly(total, history_amounts)

    token_count = 0
    cost_usd = 0.0
    safe_vendor = sanitize_untrusted_text(invoice.vendor_name or "Unknown")
    prompt = (
        f"In 1-2 concise sentences for an Indian AP accountant, explain this invoice amount "
        f"anomaly check: Vendor='{safe_vendor}', Invoice Total={total:.2f} INR, "
        f"Anomaly Score={anomaly_res.score:.2f} (0=normal, 1=high risk), "
        f"Method={anomaly_res.method}, Historical Count={anomaly_res.history_count}, "
        f"Historical Mean={anomaly_res.mean_amount}."
    )
    try:
        provider = llm or get_llm_provider()
        llm_res = provider.generate_text(prompt)
        explanation = llm_res.data
        token_count = llm_res.token_count
        cost_usd = llm_res.cost_usd
    except Exception:
        if anomaly_res.history_count == 0:
            explanation = (
                f"No prior invoice history for {invoice.vendor_name}; "
                f"assigned baseline score {anomaly_res.score:.2f}."
            )
        else:
            explanation = (
                f"Amount {total:.2f} INR scored {anomaly_res.score:.2f} via "
                f"{anomaly_res.method} against {anomaly_res.history_count} prior invoices "
                f"(mean {anomaly_res.mean_amount:.2f} INR)."
            )

    invoice.anomaly_score = anomaly_res.score
    invoice.anomaly_explanation = explanation
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    outputs = {
        "anomaly_score": anomaly_res.score,
        "method": anomaly_res.method,
        "history_count": anomaly_res.history_count,
        "mean_amount": anomaly_res.mean_amount,
        "explanation": explanation,
    }
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="anomaly",
        inputs={"total": total, "history_count": anomaly_res.history_count},
        outputs=outputs,
        latency_ms=latency_ms,
        token_count=token_count,
        cost_usd=cost_usd,
    )
    return {
        "anomaly_score": anomaly_res.score,
        "anomaly_explanation": explanation,
    }
