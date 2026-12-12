"""Dashboard analytics endpoint."""

from collections import defaultdict

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.ml.forecaster import build_cash_flow_forecast
from app.models.audit_log import AuditLog
from app.models.invoice import Invoice, InvoiceStatus
from app.models.user import User
from app.schemas.analytics import DashboardAnalytics, VendorSpendItem

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/dashboard", response_model=DashboardAnalytics)
def get_dashboard_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardAnalytics:
    """Compute operational KPIs and vendor spend breakdown."""
    invoices = (
        db.query(Invoice)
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
    vendor_totals: dict[str, list[float]] = defaultdict(list)
    total_spend = 0.0

    for inv in processed:
        val = inv.validation_results or {}
        if val and not val.get("all_passed", True):
            errors_caught += 1
        elif (inv.anomaly_score or 0.0) > 0.65:
            errors_caught += 1

        if inv.status != InvoiceStatus.REJECTED.value and inv.total is not None:
            v_name = inv.vendor_name or "Unknown Vendor"
            vendor_totals[v_name].append(float(inv.total))
            total_spend += float(inv.total)

    processed_count = len(processed)
    auto_rate = (len(auto_approved) / processed_count * 100.0) if processed_count > 0 else 0.0
    # Estimate ~6 minutes (0.10 hr) saved per auto-approved invoice
    hours_saved = round(len(auto_approved) * 0.10, 1)

    spend_by_vendor = sorted(
        [
            VendorSpendItem(
                vendor_name=name,
                total_spend=round(sum(amounts), 2),
                invoice_count=len(amounts),
            )
            for name, amounts in vendor_totals.items()
        ],
        key=lambda x: x.total_spend,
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
        errors_caught=errors_caught,
        total_spend=round(total_spend, 2),
        spend_by_vendor=spend_by_vendor,
    )


@router.get("/cash-flow")
def get_cash_flow_forecast(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return 8-week payables forecast, crunch risk flags, and payment suggestions."""
    return build_cash_flow_forecast(db=db, organization_id=current_user.organization_id)


@router.get("/costs")
def get_cost_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return LLM cost per invoice, latency per node, and model usage breakdown."""
    inv_ids = [
        row[0]
        for row in db.query(Invoice.id)
        .filter(Invoice.organization_id == current_user.organization_id)
        .all()
    ]
    if not inv_ids:
        return {
            "total_cost_usd": 0.0,
            "avg_cost_per_invoice_usd": 0.0,
            "total_tokens": 0,
            "latency_by_node": [],
            "model_usage": [],
        }

    logs = db.query(AuditLog).filter(AuditLog.invoice_id.in_(inv_ids)).all()
    total_cost = sum(float(lg.cost_usd or 0.0) for lg in logs)
    total_tokens = sum(int(lg.token_count or 0) for lg in logs)

    node_latencies: dict[str, list[float]] = defaultdict(list)
    model_stats: dict[str, dict[str, Any]] = {}
    for lg in logs:
        node_latencies[lg.node_name].append(float(lg.latency_ms or 0.0))
        if lg.model_name:
            m = model_stats.setdefault(
                lg.model_name, {"model_name": lg.model_name, "calls": 0, "tokens": 0, "cost_usd": 0.0}
            )
            m["calls"] += 1
            m["tokens"] += int(lg.token_count or 0)
            m["cost_usd"] = round(m["cost_usd"] + float(lg.cost_usd or 0.0), 6)

    latency_by_node = [
        {"node_name": k, "avg_latency_ms": round(sum(v) / len(v), 2)}
        for k, v in node_latencies.items()
    ]
    return {
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_invoice_usd": round(total_cost / len(inv_ids), 6),
        "total_tokens": total_tokens,
        "latency_by_node": latency_by_node,
        "model_usage": list(model_stats.values()),
    }
