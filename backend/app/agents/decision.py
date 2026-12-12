"""Node 5: Decision/Approval agent routing to auto-approve or human review."""

import time
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.core.config import get_settings
from app.core.currency import format_inr
from app.models.invoice import Invoice, InvoiceStatus
from app.models.settings import SystemSettings
from app.services.audit import record_audit_log


def evaluate_decision(
    confidences: dict[str, float],
    validation_results: dict[str, Any],
    anomaly_score: float,
    total_paise: int,
    confidence_threshold: float,
    anomaly_threshold: float,
    auto_approve_enabled: bool,
    max_auto_approve_paise: int,
) -> tuple[str, list[str]]:
    """Determine whether an invoice can be auto-approved or requires human review."""
    reasons: list[str] = []

    if not auto_approve_enabled:
        reasons.append("Auto-approval is disabled in system settings")

    if total_paise > max_auto_approve_paise:
        reasons.append(
            f"Invoice total ({format_inr(total_paise)}) exceeds max auto-approve limit "
            f"({format_inr(max_auto_approve_paise)})"
        )

    low_conf_fields = [
        f"{field} ({score:.2f} < {confidence_threshold:.2f})"
        for field, score in confidences.items()
        if score < confidence_threshold
    ]
    if low_conf_fields:
        reasons.append(f"Low extraction confidence: {', '.join(low_conf_fields)}")

    if not validation_results.get("gstin_valid", False):
        reasons.append(validation_results.get("gstin_message", "Invalid GSTIN"))

    if not validation_results.get("arithmetic_valid", False):
        for err in validation_results.get("arithmetic_errors", ["Arithmetic check failed"]):
            reasons.append(err)

    if not validation_results.get("dates_valid", False):
        for err in validation_results.get("date_errors", ["Date sanity check failed"]):
            reasons.append(err)

    if validation_results.get("is_duplicate", False):
        for err in validation_results.get("duplicate_reasons", ["Potential duplicate invoice"]):
            reasons.append(err)

    if not validation_results.get("po_valid", True):
        reasons.append(validation_results.get("po_message", "PO mismatch"))

    if validation_results.get("injection_detected", False):
        hits = validation_results.get("injection_hits", ["Prompt injection detected"])
        reasons.append(f"Security alert: {'; '.join(hits)}")

    if validation_results.get("bank_fraud_alert", False):
        reasons.append(
            str(validation_results.get("bank_fraud_message", "Bank account details changed"))
        )

    if anomaly_score > anomaly_threshold:
        reasons.append(
            f"High anomaly score ({anomaly_score:.2f} > {anomaly_threshold:.2f})"
        )

    if reasons:
        return InvoiceStatus.REVIEW_REQUIRED.value, reasons

    return (
        InvoiceStatus.APPROVED.value,
        ["All confidence, deterministic GST validation, and anomaly checks passed"],
    )


def get_or_create_settings(db: Session, organization_id: int = 1) -> SystemSettings:
    """Return the SystemSettings row for an organization, creating defaults if missing."""
    row = (
        db.query(SystemSettings)
        .filter(SystemSettings.organization_id == organization_id)
        .first()
    )
    if row is None:
        cfg = get_settings()
        row = SystemSettings(
            organization_id=organization_id,
            confidence_threshold=cfg.default_confidence_threshold,
            anomaly_threshold=cfg.default_anomaly_threshold,
            auto_approve_enabled=True,
            max_auto_approve_amount=cfg.default_max_auto_approve_paise / 100.0,
            max_auto_approve_paise=cfg.default_max_auto_approve_paise,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def run_decision_node(state: InvoiceGraphState, db: Session) -> dict[str, Any]:
    """Evaluate thresholds, validations, and anomaly score to route invoice."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    sys_settings = get_or_create_settings(db, organization_id=invoice.organization_id)
    confidences = state.get("extracted_data", {}).get("confidences", {})
    validation_results = state.get("validation_results", {})
    anomaly_score = float(state.get("anomaly_score", 0.0))
    total_paise = int(invoice.inr_total_paise or invoice.total_paise or 0)

    decision, reasons = evaluate_decision(
        confidences=confidences,
        validation_results=validation_results,
        anomaly_score=anomaly_score,
        total_paise=total_paise,
        confidence_threshold=sys_settings.confidence_threshold,
        anomaly_threshold=sys_settings.anomaly_threshold,
        auto_approve_enabled=sys_settings.auto_approve_enabled,
        max_auto_approve_paise=sys_settings.max_auto_approve_paise,
    )

    invoice.status = decision
    invoice.decision_reasons = reasons
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    outputs = {"decision": decision, "reasons": reasons}
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="decision",
        inputs={
            "confidence_threshold": sys_settings.confidence_threshold,
            "anomaly_threshold": sys_settings.anomaly_threshold,
            "anomaly_score": anomaly_score,
            "total_paise": total_paise,
        },
        outputs=outputs,
        latency_ms=latency_ms,
    )
    return {"decision": decision, "decision_reasons": reasons}
