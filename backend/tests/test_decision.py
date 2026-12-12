"""Unit tests for Decision/Approval routing logic."""

from app.agents.decision import evaluate_decision
from app.models.invoice import InvoiceStatus

ALL_PASS_VALIDATION = {
    "gstin_valid": True,
    "arithmetic_valid": True,
    "dates_valid": True,
    "is_duplicate": False,
    "po_valid": True,
}


def test_auto_approve_when_all_checks_pass() -> None:
    decision, reasons = evaluate_decision(
        confidences={"vendor_name": 0.96, "total": 0.95},
        validation_results=ALL_PASS_VALIDATION,
        anomaly_score=0.20,
        total_paise=2500000,
        confidence_threshold=0.85,
        anomaly_threshold=0.65,
        auto_approve_enabled=True,
        max_auto_approve_paise=10000000,
    )
    assert decision == InvoiceStatus.APPROVED.value
    assert len(reasons) == 1


def test_low_confidence_routes_to_review() -> None:
    decision, reasons = evaluate_decision(
        confidences={"vendor_name": 0.96, "total": 0.62},
        validation_results=ALL_PASS_VALIDATION,
        anomaly_score=0.10,
        total_paise=1000000,
        confidence_threshold=0.85,
        anomaly_threshold=0.65,
        auto_approve_enabled=True,
        max_auto_approve_paise=10000000,
    )
    assert decision == InvoiceStatus.REVIEW_REQUIRED.value
    assert any("Low extraction confidence" in r for r in reasons)


def test_high_anomaly_routes_to_review() -> None:
    decision, reasons = evaluate_decision(
        confidences={"vendor_name": 0.95, "total": 0.95},
        validation_results=ALL_PASS_VALIDATION,
        anomaly_score=0.88,
        total_paise=1000000,
        confidence_threshold=0.85,
        anomaly_threshold=0.65,
        auto_approve_enabled=True,
        max_auto_approve_paise=10000000,
    )
    assert decision == InvoiceStatus.REVIEW_REQUIRED.value
    assert any("High anomaly score" in r for r in reasons)


def test_validation_failure_routes_to_review() -> None:
    bad_val = dict(ALL_PASS_VALIDATION, gstin_valid=False, gstin_message="Bad GSTIN")
    decision, reasons = evaluate_decision(
        confidences={"vendor_name": 0.99},
        validation_results=bad_val,
        anomaly_score=0.1,
        total_paise=500000,
        confidence_threshold=0.85,
        anomaly_threshold=0.65,
        auto_approve_enabled=True,
        max_auto_approve_paise=10000000,
    )
    assert decision == InvoiceStatus.REVIEW_REQUIRED.value
    assert "Bad GSTIN" in reasons
