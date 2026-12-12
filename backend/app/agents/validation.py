"""Node 3: Deterministic validation agent (GSTIN, arithmetic, duplicates, dates, PO)."""

import re
import time
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.models.goods_receipt import GoodsReceipt
from app.models.invoice import Invoice, InvoiceStatus
from app.models.purchase_order import PurchaseOrder
from app.models.settings import SystemSettings
from app.schemas.invoice import ExtractedInvoiceData
from app.security.injection_guard import detect_prompt_injection
from app.services.audit import record_audit_log
from app.services.ocr import extract_text_fallback

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")


def compute_gstin_check_digit(gstin_prefix14: str) -> str:
    """Compute the 15th checksum character for a 14-character GSTIN prefix."""
    factor = 2
    total = 0
    mod = len(GSTIN_CHARS)
    for ch in reversed(gstin_prefix14.upper()):
        code_point = GSTIN_CHARS.index(ch)
        addend = factor * code_point
        factor = 1 if factor == 2 else 2
        addend = (addend // mod) + (addend % mod)
        total += addend
    remainder = total % mod
    check_code_point = (mod - remainder) % mod
    return GSTIN_CHARS[check_code_point]


def validate_gstin(gstin: str | None) -> tuple[bool, str]:
    """Validate Indian GSTIN format, state code, and mod-36 checksum."""
    if not gstin:
        return False, "Missing vendor GSTIN"
    cleaned = gstin.strip().upper()
    if not GSTIN_REGEX.match(cleaned):
        return False, f"Invalid GSTIN format: {cleaned}"

    state_code = int(cleaned[:2])
    if not (1 <= state_code <= 38 or state_code in (97, 99)):
        return False, f"Invalid GSTIN state code: {cleaned[:2]}"

    expected_check = compute_gstin_check_digit(cleaned[:14])
    if cleaned[14] != expected_check:
        return (
            False,
            f"GSTIN checksum mismatch (expected '{expected_check}', got '{cleaned[14]}')",
        )
    return True, "Valid GSTIN format and checksum"


def validate_arithmetic(
    data: ExtractedInvoiceData,
    tolerance: float = 1.0,
) -> tuple[bool, list[str]]:
    """Verify line items sum to subtotal, taxes are consistent, and total matches."""
    errors: list[str] = []
    if not data.line_items:
        errors.append("No line items extracted")
        return False, errors

    line_sum = 0.0
    expected_tax_from_lines = 0.0
    for idx, item in enumerate(data.line_items, start=1):
        calc_amount = round(item.qty * item.rate, 2)
        if abs(calc_amount - item.amount) > tolerance:
            errors.append(
                f"Line {idx} arithmetic mismatch: {item.qty} * {item.rate} = "
                f"{calc_amount}, got {item.amount}"
            )
        line_sum += item.amount
        expected_tax_from_lines += item.amount * (item.tax_percent / 100.0)

    if abs(line_sum - data.subtotal) > tolerance:
        errors.append(
            f"Subtotal mismatch: line items sum to {line_sum:.2f}, "
            f"invoice subtotal is {data.subtotal:.2f}"
        )

    if (data.cgst > 0 or data.sgst > 0) and data.igst > 0:
        errors.append("Both CGST/SGST and IGST are non-zero on the same invoice")

    if abs(data.cgst - data.sgst) > tolerance:
        errors.append(f"CGST ({data.cgst:.2f}) does not equal SGST ({data.sgst:.2f})")

    total_tax = data.cgst + data.sgst + data.igst
    if abs(total_tax - expected_tax_from_lines) > max(tolerance, data.subtotal * 0.01):
        errors.append(
            f"Tax mismatch: expected ~{expected_tax_from_lines:.2f} from line rates, "
            f"got {total_tax:.2f}"
        )

    expected_total = data.subtotal + total_tax
    if abs(expected_total - data.total) > tolerance:
        errors.append(
            f"Grand total mismatch: {data.subtotal:.2f} + {total_tax:.2f} = "
            f"{expected_total:.2f}, invoice total is {data.total:.2f}"
        )

    return len(errors) == 0, errors


def validate_dates(
    invoice_date_str: str | None,
    due_date_str: str | None,
) -> tuple[bool, list[str]]:
    """Verify invoice_date and due_date are valid, sane, and ordered."""
    errors: list[str] = []
    if not invoice_date_str:
        return False, ["Missing invoice date"]

    try:
        inv_date = date.fromisoformat(invoice_date_str.strip())
    except ValueError:
        return False, [f"Invalid invoice_date format (expected YYYY-MM-DD): {invoice_date_str}"]

    today = date.today()
    if inv_date > today + timedelta(days=7):
        errors.append(f"Invoice date {inv_date} is in the future")
    if inv_date < date(2000, 1, 1):
        errors.append(f"Invoice date {inv_date} is implausibly old")

    if due_date_str:
        try:
            due = date.fromisoformat(due_date_str.strip())
            if due < inv_date:
                errors.append(f"Due date {due} precedes invoice date {inv_date}")
        except ValueError:
            errors.append(f"Invalid due_date format (expected YYYY-MM-DD): {due_date_str}")

    return len(errors) == 0, errors


def detect_duplicates(
    db: Session,
    invoice_id: int,
    vendor_gstin: str | None,
    invoice_number: str | None,
    total: float | None,
    invoice_date_str: str | None,
) -> tuple[bool, list[str]]:
    """Detect exact (same vendor + invoice number) and fuzzy (amount + date) duplicates."""
    reasons: list[str] = []
    ignored_statuses = {InvoiceStatus.REJECTED.value, InvoiceStatus.FAILED.value}

    if vendor_gstin and invoice_number:
        exact = (
            db.query(Invoice)
            .filter(
                Invoice.id != invoice_id,
                Invoice.vendor_gstin == vendor_gstin.strip().upper(),
                Invoice.invoice_number == invoice_number.strip(),
                ~Invoice.status.in_(ignored_statuses),
            )
            .first()
        )
        if exact is not None:
            reasons.append(
                f"Exact duplicate of invoice #{exact.id} "
                f"({exact.vendor_gstin} / {exact.invoice_number})"
            )

    if vendor_gstin and total is not None and invoice_date_str:
        try:
            target_date = date.fromisoformat(invoice_date_str.strip())
        except ValueError:
            target_date = None

        candidates = (
            db.query(Invoice)
            .filter(
                Invoice.id != invoice_id,
                Invoice.vendor_gstin == vendor_gstin.strip().upper(),
                ~Invoice.status.in_(ignored_statuses),
            )
            .all()
        )
        for cand in candidates:
            if cand.total is None or abs(cand.total - total) > 1.0:
                continue
            if target_date and cand.invoice_date:
                try:
                    cand_date = date.fromisoformat(cand.invoice_date.strip())
                    if abs((target_date - cand_date).days) <= 3:
                        reasons.append(
                            f"Fuzzy duplicate of invoice #{cand.id} "
                            f"(same vendor, total {total:.2f}, date within 3 days)"
                        )
                        break
                except ValueError:
                    continue

    return len(reasons) > 0, reasons


def run_three_way_match(
    db: Session,
    po_number: str | None,
    vendor_id: int | None,
    total: float | None,
    tolerance_pct: float = 5.0,
) -> tuple[bool, dict[str, Any]]:
    """Perform 3-way matching across Purchase Order, Goods Receipt Note, and Invoice."""
    if not po_number:
        return True, {
            "status": "skipped",
            "matched": True,
            "message": "No PO number on invoice (optional check skipped)",
        }

    po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == po_number.strip()).first()
    if po is None:
        return False, {
            "status": "mismatch",
            "matched": False,
            "po_number": po_number,
            "message": f"Referenced PO {po_number} not found",
        }

    if vendor_id is not None and po.vendor_id != vendor_id:
        return False, {
            "status": "mismatch",
            "matched": False,
            "po_number": po_number,
            "message": f"PO {po_number} belongs to a different vendor",
        }

    tol_factor = 1.0 + (tolerance_pct / 100.0)
    inv_total = float(total or 0.0)
    if inv_total > po.expected_amount * tol_factor:
        return False, {
            "status": "mismatch",
            "matched": False,
            "po_number": po_number,
            "po_amount": po.expected_amount,
            "invoice_amount": inv_total,
            "message": (
                f"Invoice total {inv_total:.2f} exceeds PO {po_number} "
                f"expected amount {po.expected_amount:.2f} by >{tolerance_pct:.1f}%"
            ),
        }

    grn = (
        db.query(GoodsReceipt)
        .filter(GoodsReceipt.po_id == po.id)
        .order_by(GoodsReceipt.created_at.desc())
        .first()
    )
    if grn is None:
        return False, {
            "status": "missing_grn",
            "matched": False,
            "po_number": po_number,
            "po_amount": po.expected_amount,
            "invoice_amount": inv_total,
            "message": f"PO {po_number} has no Goods Receipt Note (GRN) recorded yet",
        }

    if inv_total > grn.received_amount * tol_factor:
        return False, {
            "status": "mismatch",
            "matched": False,
            "po_number": po_number,
            "grn_number": grn.grn_number,
            "po_amount": po.expected_amount,
            "grn_amount": grn.received_amount,
            "invoice_amount": inv_total,
            "message": (
                f"Invoice total {inv_total:.2f} exceeds GRN {grn.grn_number} "
                f"received amount {grn.received_amount:.2f} by >{tolerance_pct:.1f}%"
            ),
        }

    return True, {
        "status": "matched",
        "matched": True,
        "po_number": po_number,
        "grn_number": grn.grn_number,
        "po_amount": po.expected_amount,
        "grn_amount": grn.received_amount,
        "invoice_amount": inv_total,
        "message": (
            f"3-way matched PO {po_number} (₹{po.expected_amount:.2f}) & "
            f"GRN {grn.grn_number} (₹{grn.received_amount:.2f})"
        ),
    }


def run_validation_node(state: InvoiceGraphState, db: Session) -> dict[str, Any]:
    """Run all deterministic validation checks and persist results."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    extracted = ExtractedInvoiceData.model_validate(state["extracted_data"])

    gstin_valid, gstin_msg = validate_gstin(extracted.vendor_gstin)
    arithmetic_valid, arithmetic_errors = validate_arithmetic(extracted)
    dates_valid, date_errors = validate_dates(extracted.invoice_date, extracted.due_date)
    is_duplicate, dup_reasons = detect_duplicates(
        db=db,
        invoice_id=invoice_id,
        vendor_gstin=extracted.vendor_gstin,
        invoice_number=extracted.invoice_number,
        total=extracted.total,
        invoice_date_str=extracted.invoice_date,
    )
    sys_settings = db.query(SystemSettings).first()
    tol_pct = sys_settings.po_tolerance_pct if sys_settings else 5.0
    po_valid, three_way_detail = run_three_way_match(
        db=db,
        po_number=extracted.po_number,
        vendor_id=invoice.vendor_id,
        total=extracted.total,
        tolerance_pct=tol_pct,
    )
    po_msg = str(three_way_detail.get("message", ""))

    raw_texts = [
        extracted.vendor_name,
        extracted.invoice_number,
        *[item.description for item in extracted.line_items],
    ]
    if invoice.file_path:
        try:
            raw_pdf_text = extract_text_fallback(
                open(invoice.file_path, "rb").read(), invoice.mime_type
            )
            if raw_pdf_text:
                raw_texts.append(raw_pdf_text)
        except Exception:
            pass

    injection_detected, injection_hits = detect_prompt_injection(raw_texts)

    all_passed = (
        gstin_valid
        and arithmetic_valid
        and dates_valid
        and (not is_duplicate)
        and po_valid
        and (not injection_detected)
    )
    validation_results: dict[str, Any] = {
        "all_passed": all_passed,
        "gstin_valid": gstin_valid,
        "gstin_message": gstin_msg,
        "arithmetic_valid": arithmetic_valid,
        "arithmetic_errors": arithmetic_errors,
        "dates_valid": dates_valid,
        "date_errors": date_errors,
        "is_duplicate": is_duplicate,
        "duplicate_reasons": dup_reasons,
        "po_valid": po_valid,
        "po_message": po_msg,
        "injection_detected": injection_detected,
        "injection_hits": injection_hits,
    }

    invoice.validation_results = validation_results
    invoice.three_way_match = three_way_detail
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="validation",
        inputs={
            "vendor_gstin": extracted.vendor_gstin,
            "invoice_number": extracted.invoice_number,
            "total": extracted.total,
        },
        outputs=validation_results,
        latency_ms=latency_ms,
    )
    return {"validation_results": validation_results}
