"""Node 4: ML anomaly detection + real LLM explanation in INR (₹)."""

from decimal import Decimal
import time
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.core.currency import format_inr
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
    """Score invoice amount against vendor history and generate an LLM explanation in ₹."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    total_paise = int(invoice.inr_total_paise or invoice.total_paise or 0)
    total_rupees = total_paise / 100.0
    history_query = db.query(Invoice.total_paise).filter(
        Invoice.id != invoice_id,
        Invoice.total_paise.isnot(None),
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
            float(row[0]) / 100.0
            for row in history_query.filter(Invoice.vendor_id == invoice.vendor_id).all()
            if row[0] is not None
        ]
    elif invoice.vendor_gstin:
        history_amounts = [
            float(row[0]) / 100.0
            for row in history_query.filter(Invoice.vendor_gstin == invoice.vendor_gstin).all()
            if row[0] is not None
        ]
    else:
        history_amounts = []

    anomaly_res = detect_amount_anomaly(total_rupees, history_amounts)

    safe_vendor = sanitize_untrusted_text(invoice.vendor_name or "Unknown")
    amt_str = format_inr(total_paise)
    mean_str = (
        format_inr(int(anomaly_res.mean_amount * 100))
        if anomaly_res.mean_amount is not None
        else "N/A"
    )
    prompt = (
        f"In 1-2 concise sentences for an Indian AP accountant, explain this invoice amount "
        f"anomaly check: Vendor='{safe_vendor}', Invoice Total={amt_str}, "
        f"Anomaly Score={anomaly_res.score:.2f} (0=normal, 1=high risk), "
        f"Method={anomaly_res.method}, Historical Count={anomaly_res.history_count}, "
        f"Historical Mean={mean_str}."
    )
    provider = llm or get_llm_provider()
    llm_res = provider.generate_text(prompt)
    explanation = llm_res.data

    invoice.anomaly_score = Decimal(str(round(anomaly_res.score, 4)))
    invoice.anomaly_explanation = explanation
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    outputs = {
        "anomaly_score": anomaly_res.score,
        "method": anomaly_res.method,
        "history_count": anomaly_res.history_count,
        "mean_amount_inr": mean_str,
        "explanation": explanation,
    }
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="anomaly",
        inputs={"total_paise": total_paise, "history_count": anomaly_res.history_count},
        outputs=outputs,
        latency_ms=latency_ms,
        token_count=llm_res.token_count,
        cost_usd=llm_res.cost_usd,
        cost_inr=llm_res.cost_inr,
        model_name=llm_res.model_name,
    )
    return {
        "anomaly_score": anomaly_res.score,
        "anomaly_explanation": explanation,
    }
