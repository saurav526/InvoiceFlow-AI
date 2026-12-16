"""Dashboard analytics, cash-flow forecast, and INR cost observability endpoints."""

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, load_only

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.database import get_db
from app.ml.forecaster import build_cash_flow_forecast
from app.models.audit_log import AuditLog
from app.models.invoice import Invoice, InvoiceStatus
from app.models.user import User
from app.models.vendor_correction import VendorCorrection
from app.schemas.analytics import DashboardAnalytics, VendorSpendItem

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/dashboard", response_model=DashboardAnalytics)
def get_dashboard_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardAnalytics:
    """Compute operational KPIs and vendor spend breakdown in integer paise."""
    invoices = (
        db.query(Invoice)
        .options(
            load_only(
                Invoice.id,
                Invoice.status,
                Invoice.reviewed_by,
                Invoice.validation_results,
                Invoice.anomaly_score,
                Invoice.itc_at_risk_paise,
                Invoice.inr_total_paise,
                Invoice.total_paise,
                Invoice.vendor_name,
                Invoice.net_payable_paise,
            )
        )
        .filter(Invoice.organization_id == current_user.organization_id)
        .all()
    )
    total_invoices = len(invoices)

    processed_statuses = {
        InvoiceStatus.REVIEW_REQUIRED.value,
        InvoiceStatus.APPROVED.value,
        InvoiceStatus.REJECTED.value,
        InvoiceStatus.EXPORTED.value,
    }
    processed = [inv for inv in invoices if inv.status in processed_statuses]
    auto_approved = [
        inv
        for inv in invoices
        if inv.status in {InvoiceStatus.APPROVED.value, InvoiceStatus.EXPORTED.value}
        and inv.reviewed_by is None
    ]
    review_required = [
        inv for inv in invoices if inv.status == InvoiceStatus.REVIEW_REQUIRED.value
    ]
    rejected = [inv for inv in invoices if inv.status == InvoiceStatus.REJECTED.value]

    errors_caught = 0
    vendor_totals: dict[str, list[int]] = defaultdict(list)
    total_spend_paise = 0
    itc_at_risk_paise = 0
    upcoming_payables_paise = 0

    for inv in processed:
        val = inv.validation_results or {}
        if val and not val.get("all_passed", True):
            errors_caught += 1
        elif float(inv.anomaly_score or 0) > 0.65:
            errors_caught += 1

        itc_at_risk_paise += int(inv.itc_at_risk_paise or 0)
        amt_paise = inv.inr_total_paise if inv.inr_total_paise is not None else inv.total_paise
        if inv.status != InvoiceStatus.REJECTED.value and amt_paise is not None:
            v_name = inv.vendor_name or "Unknown Vendor"
            vendor_totals[v_name].append(int(amt_paise))
            total_spend_paise += int(amt_paise)
            if inv.status in (InvoiceStatus.APPROVED.value, InvoiceStatus.REVIEW_REQUIRED.value):
                upcoming_payables_paise += int(inv.net_payable_paise or amt_paise)

    processed_count = len(processed)
    auto_rate = (len(auto_approved) / processed_count * 100.0) if processed_count > 0 else 0.0
    hours_saved = round(len(auto_approved) * 0.10, 1)
    manual_cost_paise = get_settings().manual_invoice_cost_paise
    inr_saved_paise = len(auto_approved) * manual_cost_paise

    spend_by_vendor = sorted(
        [
            VendorSpendItem(
                vendor_name=name,
                total_spend_paise=sum(amounts),
                invoice_count=len(amounts),
            )
            for name, amounts in vendor_totals.items()
        ],
        key=lambda x: x.total_spend_paise,
        reverse=True,
    )[:8]

    return DashboardAnalytics(
        total_invoices=total_invoices,
        processed_invoices=processed_count,
        auto_approved_count=len(auto_approved),
        review_required_count=len(review_required),
        rejected_count=len(rejected),
        auto_approval_rate=round(auto_rate, 1),
        hours_saved_estimate=hours_saved,
        inr_saved_estimate_paise=inr_saved_paise,
        errors_caught=errors_caught,
        total_spend_paise=total_spend_paise,
        itc_at_risk_paise=itc_at_risk_paise,
        upcoming_payables_paise=upcoming_payables_paise,
        spend_by_vendor=spend_by_vendor,
    )


@router.get("/cash-flow")
def get_cash_flow_forecast(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return 8-week payables forecast in paise/₹, crunch risk flags, and payment suggestions."""
    return build_cash_flow_forecast(db=db, organization_id=current_user.organization_id)


@router.get("/costs")
def get_cost_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return LLM cost per invoice in ₹, latency per node, and model usage breakdown."""
    inv_ids = [
        row[0]
        for row in db.query(Invoice.id)
        .filter(Invoice.organization_id == current_user.organization_id)
        .all()
    ]
    if not inv_ids:
        return {
            "total_cost_inr": 0.0,
            "avg_cost_per_invoice_inr": 0.0,
            "total_tokens": 0,
            "latency_by_node": [],
            "model_usage": [],
        }

    logs = db.query(AuditLog).filter(AuditLog.invoice_id.in_(inv_ids)).all()
    total_cost_inr = sum(float(lg.cost_inr or 0.0) for lg in logs)
    total_tokens = sum(int(lg.token_count or 0) for lg in logs)

    node_latencies: dict[str, list[float]] = defaultdict(list)
    model_stats: dict[str, dict[str, Any]] = {}
    for lg in logs:
        node_latencies[lg.node_name].append(float(lg.latency_ms or 0.0))
        if lg.model_name:
            m = model_stats.setdefault(
                lg.model_name,
                {"model_name": lg.model_name, "calls": 0, "tokens": 0, "cost_inr": 0.0},
            )
            m["calls"] += 1
            m["tokens"] += int(lg.token_count or 0)
            m["cost_inr"] = round(m["cost_inr"] + float(lg.cost_inr or 0.0), 4)

    latency_by_node = [
        {"node_name": k, "avg_latency_ms": round(sum(v) / len(v), 2)}
        for k, v in node_latencies.items()
    ]
    return {
        "total_cost_inr": round(total_cost_inr, 4),
        "avg_cost_per_invoice_inr": round(total_cost_inr / len(inv_ids), 4),
        "total_tokens": total_tokens,
        "latency_by_node": latency_by_node,
        "model_usage": list(model_stats.values()),
    }


@router.get("/active-learning")
def get_active_learning_queue(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Surface fields with lowest confidence and highest human correction frequency."""
    invoices = (
        db.query(Invoice)
        .filter(Invoice.organization_id == current_user.organization_id)
        .order_by(Invoice.created_at.desc())
        .limit(100)
        .all()
    )
    field_scores: dict[str, list[float]] = defaultdict(list)
    low_conf_invoices: list[dict[str, Any]] = []

    for inv in invoices:
        confs = (inv.extracted_data or {}).get("confidences", {})
        if not isinstance(confs, dict):
            continue
        min_field = None
        min_val = 1.0
        for fname, val in confs.items():
            fval = float(val)
            field_scores[fname].append(fval)
            if fval < min_val:
                min_val = fval
                min_field = fname
        if min_val < 0.85 and min_field:
            low_conf_invoices.append(
                {
                    "invoice_id": inv.id,
                    "invoice_number": inv.invoice_number or inv.original_filename,
                    "vendor_name": inv.vendor_name,
                    "weakest_field": min_field,
                    "confidence": round(min_val, 3),
                }
            )

    corrections = db.query(VendorCorrection).all()
    correction_counts: dict[str, int] = defaultdict(int)
    for c in corrections:
        correction_counts[c.field_name] += 1

    field_summary_raw: list[tuple[str, float, int]] = [
        (
            fname,
            round(sum(vals) / len(vals), 3),
            correction_counts.get(fname, 0),
        )
        for fname, vals in field_scores.items()
    ]
    field_summary_raw.sort(key=lambda t: (t[1], -t[2]))
    field_summary = [
        {"field_name": fname, "avg_confidence": avg_c, "correction_count": corr_c}
        for fname, avg_c, corr_c in field_summary_raw
    ]

    return {
        "field_uncertainty": field_summary,
        "queue": low_conf_invoices[:20],
    }
