"""Cash-flow forecasting: weekly payables projection, crunch flags, and payment advice."""

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from app.core.currency import format_inr
from app.models.invoice import Invoice, InvoiceStatus
from app.models.vendor import Vendor


def build_cash_flow_forecast(
    db: Session,
    organization_id: int | None = None,
    weeks: int = 8,
    weekly_budget_limit: float = 200000.0,
) -> dict[str, Any]:
    """Forecast upcoming payables by week and generate payment timing suggestions."""
    today = date.today()
    query = db.query(Invoice).filter(
        Invoice.status.in_(
            [
                InvoiceStatus.APPROVED.value,
                InvoiceStatus.REVIEW_REQUIRED.value,
                InvoiceStatus.EXPORTED.value,
            ]
        ),
        Invoice.total_paise.isnot(None),
    )
    if organization_id is not None and hasattr(Invoice, "organization_id"):
        query = query.filter(Invoice.organization_id == organization_id)

    invoices = query.all()
    vendors_by_id = {v.id: v for v in db.query(Vendor).all()}

    weekly_buckets: dict[int, float] = defaultdict(float)
    suggestions: list[dict[str, Any]] = []

    for inv in invoices:
        paise = int(inv.inr_total_paise or inv.total_paise or 0)
        amount = paise / 100.0
        due_str = inv.due_date or inv.invoice_date
        try:
            due = date.fromisoformat(due_str) if due_str else today + timedelta(days=14)
        except ValueError:
            due = today + timedelta(days=14)

        delta_days = max(0, (due - today).days)
        week_idx = min(weeks - 1, delta_days // 7)
        weekly_buckets[week_idx] += amount

        vendor = vendors_by_id.get(inv.vendor_id) if inv.vendor_id else None
        discount_pct = vendor.early_pay_discount_pct if vendor else 0.0
        if discount_pct > 0:
            savings_paise = int(paise * (discount_pct / 100.0))
            suggestions.append(
                {
                    "invoice_id": inv.id,
                    "invoice_number": inv.invoice_number or inv.original_filename,
                    "vendor_name": inv.vendor_name or "Unknown",
                    "amount_paise": paise,
                    "due_date": due.isoformat(),
                    "recommendation": "pay_early",
                    "inr_saved_or_lost_paise": savings_paise,
                    "reason": (
                        f"Capture {discount_pct:.1f}% early-pay discount "
                        f"(save {format_inr(savings_paise)})"
                    ),
                }
            )
        elif delta_days > 14 and weekly_buckets[week_idx] > weekly_budget_limit * 0.8:
            suggestions.append(
                {
                    "invoice_id": inv.id,
                    "invoice_number": inv.invoice_number or inv.original_filename,
                    "vendor_name": inv.vendor_name or "Unknown",
                    "amount_paise": paise,
                    "due_date": due.isoformat(),
                    "recommendation": "defer_to_due",
                    "reason": "Defer payment until due date to smooth weekly cash outflow",
                }
            )

    vals = [weekly_buckets[w] for w in range(weeks)]
    mean_week = float(np.mean(vals)) if any(vals) else 0.0

    forecast_series: list[dict[str, Any]] = []
    crunch_weeks: list[str] = []
    for w in range(weeks):
        week_start = today + timedelta(days=w * 7)
        label = f"W{w + 1} ({week_start.strftime('%d %b')})"
        amt = round(weekly_buckets[w], 2)
        is_crunch = amt > weekly_budget_limit or (mean_week > 0 and amt > mean_week * 1.6)
        if is_crunch:
            crunch_weeks.append(label)
        forecast_series.append(
            {
                "week": label,
                "projected_payables": amt,
                "budget_limit": weekly_budget_limit,
                "cash_crunch_risk": is_crunch,
            }
        )

    return {
        "weekly_forecast": forecast_series,
        "crunch_weeks": crunch_weeks,
        "total_upcoming_payables": round(sum(vals), 2),
        "suggestions": suggestions[:10],
    }
