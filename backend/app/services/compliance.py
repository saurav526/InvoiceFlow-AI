"""Deterministic India compliance engine: TDS, Section 17(5) ITC, MSME 43B(h), Bank Fraud, Vendor Risk."""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core.currency import format_inr
from app.models.invoice import Invoice, InvoiceStatus
from app.models.vendor import Vendor

SECTION_17_5_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("catering", "food", "beverage", "restaurant", "lunch", "dinner", "coffee"), "Food, beverages & outdoor catering (Sec 17(5)(b))"),
    (("car ", "motor vehicle", "sedan", "suv", "cab", "passenger transport"), "Motor vehicles for passenger transport (Sec 17(5)(a))"),
    (("club", "health", "fitness", "gym", "membership"), "Club, health & fitness membership (Sec 17(5)(b))"),
    (("construction", "renovation", "works contract", "civil work"), "Works contract / construction of immovable property (Sec 17(5)(c)/(d))"),
    (("gift", "free sample", "personal"), "Goods/services for personal consumption or gifts (Sec 17(5)(g)/(h))"),
]


def check_itc_eligibility(descriptions: list[str], hsn_codes: list[str | None]) -> tuple[bool, str]:
    """Check Section 17(5) blocked credit categories deterministically."""
    combined = " ".join(descriptions).lower()
    for keywords, reason in SECTION_17_5_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return False, f"Blocked credit: {reason}"
    for hsn in hsn_codes:
        if hsn and hsn.strip().startswith(("8703", "9963", "9954")):
            return False, f"Blocked credit: HSN/SAC {hsn} falls under Section 17(5) restricted category"
    return True, "Eligible for Input Tax Credit (ITC)"


def compute_tds(
    subtotal_paise: int,
    total_paise: int,
    vendor_category: str | None,
    descriptions: list[str],
) -> dict[str, Any]:
    """Determine likely TDS section, rate, threshold crossing, and net payable in paise."""
    text = f"{vendor_category or ''} {' '.join(descriptions)}".lower()

    section = "NONE"
    rate_pct = 0.0
    threshold_paise = 0

    if any(k in text for k in ("rent", "lease", "office space", "warehouse")):
        section = "194I"
        rate_pct = 10.0
        threshold_paise = 24000000  # ₹2,40,000
    elif any(k in text for k in ("saas", "software", "consult", "legal", "audit", "professional", "tech", "fintech")):
        section = "194J"
        rate_pct = 10.0
        threshold_paise = 3000000  # ₹30,000
    elif any(k in text for k in ("freight", "courier", "logistics", "cargo", "contract", "transport")):
        section = "194C"
        rate_pct = 2.0
        threshold_paise = 3000000  # ₹30,000
    elif subtotal_paise > 500000000:  # > ₹50 L goods purchase
        section = "194Q"
        rate_pct = 0.1
        threshold_paise = 500000000

    threshold_crossed = section != "NONE" and subtotal_paise >= threshold_paise
    tds_paise = int(round(subtotal_paise * (rate_pct / 100.0))) if threshold_crossed else 0
    net_payable_paise = max(0, total_paise - tds_paise)

    return {
        "tds_section": section,
        "tds_rate_pct": rate_pct if threshold_crossed else 0.0,
        "tds_threshold_paise": threshold_paise,
        "tds_threshold_crossed": threshold_crossed,
        "tds_amount_paise": tds_paise,
        "net_payable_paise": net_payable_paise,
    }


def check_msme_deadline(
    is_msme: bool,
    invoice_date_str: str | None,
    today: date | None = None,
) -> dict[str, Any]:
    """Track Section 43B(h) 45-day payment deadline for MSME suppliers."""
    if not is_msme or not invoice_date_str:
        return {"is_msme": is_msme, "days_remaining": None, "alert": None}
    try:
        inv_date = date.fromisoformat(invoice_date_str.strip())
    except ValueError:
        return {"is_msme": True, "days_remaining": None, "alert": "Invalid invoice date for MSME tracking"}

    ref = today or date.today()
    elapsed = (ref - inv_date).days
    remaining = 45 - elapsed
    alert = None
    if remaining < 0:
        alert = f"MSME Sec 43B(h) OVERDUE by {abs(remaining)} days — tax disallowance risk!"
    elif remaining <= 7:
        alert = f"MSME Sec 43B(h) URGENT: only {remaining} days remaining"
    return {"is_msme": True, "days_remaining": remaining, "alert": alert}


def check_bank_detail_change(
    vendor: Vendor | None,
    extracted_bank: dict[str, Any] | None,
) -> tuple[bool, str]:
    """Detect if invoice bank/IFSC/UPI details differ from vendor's verified baseline."""
    if not vendor or not extracted_bank:
        return False, "No bank detail change detected"

    new_acc = (extracted_bank.get("account_number") or "").strip()
    new_ifsc = (extracted_bank.get("ifsc") or "").strip().upper()
    new_upi = (extracted_bank.get("upi_id") or "").strip().lower()

    diffs: list[str] = []
    if vendor.bank_account_number and new_acc and new_acc != vendor.bank_account_number.strip():
        diffs.append("Bank account number changed")
    if vendor.bank_ifsc and new_ifsc and new_ifsc != vendor.bank_ifsc.strip().upper():
        diffs.append(f"IFSC changed ({vendor.bank_ifsc} -> {new_ifsc})")
    if vendor.upi_id and new_upi and new_upi != vendor.upi_id.strip().lower():
        diffs.append(f"UPI ID changed ({vendor.upi_id} -> {new_upi})")

    if diffs:
        return True, f"BANK FRAUD ALERT: {'; '.join(diffs)}"
    return False, "Bank details match vendor baseline"


def compute_vendor_risk_score(db: Session, vendor: Vendor) -> int:
    """Compute 0-100 risk score from anomalies, 2B misses, and validation failures."""
    invoices = (
        db.query(Invoice)
        .filter(
            Invoice.vendor_id == vendor.id,
            Invoice.organization_id == vendor.organization_id,
        )
        .all()
    )
    if not invoices:
        return 10

    score = 10
    for inv in invoices:
        if float(inv.anomaly_score or 0) > 0.65:
            score += 12
        val = inv.validation_results or {}
        if val and not val.get("all_passed", True):
            score += 10
        if inv.gstr2b_status == "missing_in_2b":
            score += 15
        if inv.status == InvoiceStatus.REJECTED.value:
            score += 15
    return min(100, score)


def format_tds_summary_line(tds: dict[str, Any]) -> str:
    """Human-readable summary of TDS computation in ₹."""
    if not tds.get("tds_threshold_crossed"):
        return f"No TDS deducted (section {tds.get('tds_section')}, below threshold)"
    return (
        f"Sec {tds['tds_section']} @ {tds['tds_rate_pct']}%: "
        f"TDS {format_inr(tds['tds_amount_paise'])}, "
        f"Net Payable {format_inr(tds['net_payable_paise'])}"
    )
