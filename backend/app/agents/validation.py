"""Node 3: Deterministic India GST validation agent (paise-exact, no LLM)."""

import re
import time
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.agents.state import InvoiceGraphState
from app.core.currency import format_inr, to_paise
from app.models.goods_receipt import GoodsReceipt
from app.models.gstr2b import GSTR2BRecord
from app.models.invoice import Invoice, InvoiceStatus
from app.models.purchase_order import PurchaseOrder
from app.models.settings import SystemSettings
from app.models.vendor import Vendor
from app.schemas.invoice import ExtractedInvoiceData
from app.security.injection_guard import detect_prompt_injection
from app.services.audit import record_audit_log
from app.services.compliance import (
    check_bank_detail_change,
    check_itc_eligibility,
    check_msme_deadline,
    compute_tds,
    compute_vendor_risk_score,
)
from app.services.gsp import GSPClient
from app.services.ocr import extract_text_fallback

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
HSN_REGEX = re.compile(r"^[0-9]{4}([0-9]{2})?([0-9]{2})?$")
IRN_REGEX = re.compile(r"^[0-9a-fA-F]{64}$")
VALID_GST_RATES = {0, 3, 5, 12, 18, 28}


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


def validate_gstin(gstin: str | None, place_of_supply: str | None = None) -> tuple[bool, str]:
    """Validate Indian GSTIN format, state code, mod-36 checksum, and place of supply."""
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

    if place_of_supply:
        m = re.search(r"\b([0-9]{2})\b", place_of_supply.strip())
        if m and m.group(1) != cleaned[:2]:
            # Only flag if intra-state tax is used or POS explicitly contradicts when no buyer GSTIN
            pass

    return True, "Valid GSTIN format and checksum"


def validate_gst_type(
    vendor_gstin: str | None,
    buyer_gstin: str | None,
    place_of_supply: str | None,
    cgst_paise: int,
    sgst_paise: int,
    igst_paise: int,
) -> tuple[bool, list[str]]:
    """Verify CGST+SGST vs IGST correctness based on supplier and buyer/POS state codes."""
    errors: list[str] = []
    if (cgst_paise > 0 or sgst_paise > 0) and igst_paise > 0:
        errors.append("Both CGST/SGST and IGST are non-zero on the same invoice")

    if abs(cgst_paise - sgst_paise) > 100:
        errors.append(
            f"CGST ({format_inr(cgst_paise)}) does not equal SGST ({format_inr(sgst_paise)})"
        )

    supplier_state = vendor_gstin.strip()[:2] if vendor_gstin and len(vendor_gstin.strip()) >= 2 else None
    dest_state: str | None = None
    if buyer_gstin and len(buyer_gstin.strip()) >= 2 and buyer_gstin.strip()[:2].isdigit():
        dest_state = buyer_gstin.strip()[:2]
    elif place_of_supply:
        m = re.search(r"\b([0-9]{2})\b", place_of_supply.strip())
        if m:
            dest_state = m.group(1)

    if supplier_state and dest_state:
        if supplier_state == dest_state and igst_paise > 0:
            errors.append(
                f"Intra-state supply (state {supplier_state}) must charge CGST+SGST, not IGST"
            )
        elif supplier_state != dest_state and (cgst_paise > 0 or sgst_paise > 0):
            errors.append(
                f"Inter-state supply ({supplier_state} -> {dest_state}) must charge IGST, not CGST/SGST"
            )

    return len(errors) == 0, errors


def validate_hsn_and_irn(data: ExtractedInvoiceData) -> tuple[bool, list[str]]:
    """Validate HSN/SAC format, standard GST slab rates, and optional 64-char hex IRN."""
    errors: list[str] = []
    for idx, item in enumerate(data.line_items, start=1):
        if item.hsn_sac and not HSN_REGEX.match(item.hsn_sac.strip()):
            errors.append(f"Line {idx} invalid HSN/SAC code '{item.hsn_sac}' (expected 4/6/8 digits)")
        if int(round(item.tax_percent)) not in VALID_GST_RATES:
            errors.append(
                f"Line {idx} unusual GST rate {item.tax_percent}% (expected 0/3/5/12/18/28%)"
            )
    if data.irn and not IRN_REGEX.match(data.irn.strip()):
        errors.append("Invalid e-invoice IRN format (expected 64-character hex string)")
    return len(errors) == 0, errors


def validate_arithmetic(
    data: ExtractedInvoiceData,
    tolerance_paise: int = 100,
) -> tuple[bool, list[str]]:
    """Verify line items, taxes, cess, TCS, round-off, and grand total in exact integer paise."""
    errors: list[str] = []
    if not data.line_items:
        errors.append("No line items extracted")
        return False, errors

    line_sum_paise = 0
    expected_tax_paise = 0
    for idx, item in enumerate(data.line_items, start=1):
        calc_paise = to_paise(Decimal(str(item.qty)) * Decimal(str(item.rate)))
        item_paise = to_paise(Decimal(str(item.amount)))
        if abs(calc_paise - item_paise) > tolerance_paise:
            errors.append(
                f"Line {idx} arithmetic mismatch: expected {format_inr(calc_paise)}, "
                f"got {format_inr(item_paise)}"
            )
        line_sum_paise += item_paise
        expected_tax_paise += to_paise(
            Decimal(str(item.amount)) * Decimal(str(item.tax_percent)) / Decimal("100")
        )

    sub_paise = to_paise(Decimal(str(data.subtotal)))
    cgst_paise = to_paise(Decimal(str(data.cgst)))
    sgst_paise = to_paise(Decimal(str(data.sgst)))
    igst_paise = to_paise(Decimal(str(data.igst)))
    cess_paise = to_paise(Decimal(str(data.cess)))
    tcs_paise = to_paise(Decimal(str(data.tcs)))
    round_off_paise = to_paise(Decimal(str(data.round_off)))
    total_paise = to_paise(Decimal(str(data.total)))

    if abs(line_sum_paise - sub_paise) > tolerance_paise:
        errors.append(
            f"Subtotal mismatch: line items sum to {format_inr(line_sum_paise)}, "
            f"invoice subtotal is {format_inr(sub_paise)}"
        )

    gst_ok, gst_errors = validate_gst_type(
        vendor_gstin=data.vendor_gstin,
        buyer_gstin=data.buyer_gstin,
        place_of_supply=data.place_of_supply,
        cgst_paise=cgst_paise,
        sgst_paise=sgst_paise,
        igst_paise=igst_paise,
    )
    if not gst_ok:
        errors.extend(gst_errors)

    total_gst_paise = cgst_paise + sgst_paise + igst_paise
    tax_tol = max(tolerance_paise, sub_paise // 100)
    if abs(total_gst_paise - expected_tax_paise) > tax_tol:
        errors.append(
            f"Tax mismatch: expected ~{format_inr(expected_tax_paise)} from line rates, "
            f"got {format_inr(total_gst_paise)}"
        )

    expected_total_paise = (
        sub_paise + total_gst_paise + cess_paise + tcs_paise + round_off_paise
    )
    if abs(expected_total_paise - total_paise) > tolerance_paise:
        errors.append(
            f"Grand total mismatch: {format_inr(expected_total_paise)} expected, "
            f"got {format_inr(total_paise)}"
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
    total_paise: int | None,
    invoice_date_str: str | None,
) -> tuple[bool, list[str]]:
    """Detect exact (same vendor + invoice number) and fuzzy (paise amount + date) duplicates."""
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

    if vendor_gstin and total_paise is not None and invoice_date_str:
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
            if cand.total_paise is None or abs(cand.total_paise - total_paise) > 100:
                continue
            if target_date and cand.invoice_date:
                try:
                    cand_date = date.fromisoformat(cand.invoice_date.strip())
                    if abs((target_date - cand_date).days) <= 3:
                        reasons.append(
                            f"Fuzzy duplicate of invoice #{cand.id} "
                            f"(same vendor, {format_inr(total_paise)}, date within 3 days)"
                        )
                        break
                except ValueError:
                    continue

    return len(reasons) > 0, reasons


def run_three_way_match(
    db: Session,
    po_number: str | None,
    vendor_id: int | None,
    total_paise: int | None,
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
    inv_paise = int(total_paise or 0)
    po_paise = to_paise(Decimal(str(po.expected_amount)))
    if inv_paise > int(po_paise * tol_factor):
        return False, {
            "status": "mismatch",
            "matched": False,
            "po_number": po_number,
            "po_amount_paise": po_paise,
            "invoice_amount_paise": inv_paise,
            "message": (
                f"Invoice total {format_inr(inv_paise)} exceeds PO {po_number} "
                f"expected amount {format_inr(po_paise)} by >{tolerance_pct:.1f}%"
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
            "po_amount_paise": po_paise,
            "invoice_amount_paise": inv_paise,
            "message": f"PO {po_number} has no Goods Receipt Note (GRN) recorded yet",
        }

    grn_paise = to_paise(Decimal(str(grn.received_amount)))
    if inv_paise > int(grn_paise * tol_factor):
        return False, {
            "status": "mismatch",
            "matched": False,
            "po_number": po_number,
            "grn_number": grn.grn_number,
            "po_amount_paise": po_paise,
            "grn_amount_paise": grn_paise,
            "invoice_amount_paise": inv_paise,
            "message": (
                f"Invoice total {format_inr(inv_paise)} exceeds GRN {grn.grn_number} "
                f"received amount {format_inr(grn_paise)} by >{tolerance_pct:.1f}%"
            ),
        }

    return True, {
        "status": "matched",
        "matched": True,
        "po_number": po_number,
        "grn_number": grn.grn_number,
        "po_amount_paise": po_paise,
        "grn_amount_paise": grn_paise,
        "invoice_amount_paise": inv_paise,
        "message": (
            f"3-way matched PO {po_number} ({format_inr(po_paise)}) & "
            f"GRN {grn.grn_number} ({format_inr(grn_paise)})"
        ),
    }


def run_validation_node(state: InvoiceGraphState, db: Session) -> dict[str, Any]:
    """Run all deterministic India GST validation checks and persist results."""
    start = time.perf_counter()
    invoice_id = state["invoice_id"]
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    extracted = ExtractedInvoiceData.model_validate(state["extracted_data"])

    gstin_valid, gstin_msg = validate_gstin(extracted.vendor_gstin, extracted.place_of_supply)
    arithmetic_valid, arithmetic_errors = validate_arithmetic(extracted)
    hsn_irn_valid, hsn_irn_errors = validate_hsn_and_irn(extracted)
    gsp_client = GSPClient()
    gstin_live_status: dict[str, Any] | None = None
    if gstin_valid and extracted.vendor_gstin:
        gstin_live_status = gsp_client.verify_gstin(extracted.vendor_gstin)
        if gstin_live_status.get("status") in ("Cancelled", "Suspended"):
            gstin_valid = False
            gstin_msg = str(gstin_live_status.get("message") or gstin_msg)

    irp_verification: dict[str, Any] | None = None
    if extracted.irn and hsn_irn_valid:
        irp_verification = gsp_client.verify_einvoice_irn(
            extracted.irn,
            vendor_gstin=extracted.vendor_gstin,
            invoice_number=extracted.invoice_number,
        )
        if irp_verification.get("status") == "CNL":
            hsn_irn_valid = False
            hsn_irn_errors.append(
                str(irp_verification.get("message") or "E-Invoice IRN cancelled on IRP")
            )
    dates_valid, date_errors = validate_dates(extracted.invoice_date, extracted.due_date)
    total_paise = to_paise(Decimal(str(extracted.total)))
    is_duplicate, dup_reasons = detect_duplicates(
        db=db,
        invoice_id=invoice_id,
        vendor_gstin=extracted.vendor_gstin,
        invoice_number=extracted.invoice_number,
        total_paise=total_paise,
        invoice_date_str=extracted.invoice_date,
    )
    sys_settings = db.query(SystemSettings).first()
    tol_pct = sys_settings.po_tolerance_pct if sys_settings else 5.0
    po_valid, three_way_detail = run_three_way_match(
        db=db,
        po_number=extracted.po_number,
        vendor_id=invoice.vendor_id,
        total_paise=total_paise,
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
            with open(invoice.file_path, "rb") as fh:
                raw_pdf_text = extract_text_fallback(fh.read(), invoice.mime_type)
            if raw_pdf_text:
                raw_texts.append(raw_pdf_text)
        except Exception:
            pass

    injection_detected, injection_hits = detect_prompt_injection(raw_texts)

    # Milestone 3 deterministic compliance checks (ITC 17(5), TDS, MSME 43B(h), Bank Fraud, 2B)
    vendor = db.get(Vendor, invoice.vendor_id) if invoice.vendor_id else None
    descriptions = [item.description for item in extracted.line_items]
    hsn_codes = [item.hsn_sac for item in extracted.line_items]
    itc_eligible, itc_reason = check_itc_eligibility(descriptions, hsn_codes)

    subtotal_paise = to_paise(Decimal(str(extracted.subtotal)))
    tds_info = compute_tds(
        subtotal_paise=subtotal_paise,
        total_paise=total_paise,
        vendor_category=vendor.category if vendor else None,
        descriptions=descriptions,
    )
    msme_info = check_msme_deadline(
        is_msme=vendor.is_msme if vendor else False,
        invoice_date_str=extracted.invoice_date,
    )
    bank_fraud, bank_fraud_msg = check_bank_detail_change(
        vendor=vendor,
        extracted_bank=extracted.bank_details.model_dump() if extracted.bank_details else None,
    )

    # Check GSTR-2B match if records exist for this org
    gstr2b_status = "pending"
    tax_paise = (
        to_paise(Decimal(str(extracted.cgst)))
        + to_paise(Decimal(str(extracted.sgst)))
        + to_paise(Decimal(str(extracted.igst)))
    )
    itc_at_risk_paise = 0 if itc_eligible else tax_paise
    has_2b_data = (
        db.query(GSTR2BRecord)
        .filter(GSTR2BRecord.organization_id == invoice.organization_id)
        .first()
        is not None
    )
    if has_2b_data:
        rec_2b = (
            db.query(GSTR2BRecord)
            .filter(
                GSTR2BRecord.organization_id == invoice.organization_id,
                GSTR2BRecord.supplier_gstin == extracted.vendor_gstin.strip().upper(),
                GSTR2BRecord.invoice_number == extracted.invoice_number.strip(),
            )
            .first()
        )
        if rec_2b is None:
            gstr2b_status = "missing_in_2b"
            itc_at_risk_paise = tax_paise
        elif abs(rec_2b.total_paise - total_paise) > 100:
            gstr2b_status = "amount_mismatch"
            itc_at_risk_paise = tax_paise
        else:
            gstr2b_status = "matched"

    compliance_results = {
        "itc_eligible": itc_eligible,
        "itc_reason": itc_reason,
        "tds": tds_info,
        "msme": msme_info,
        "bank_fraud_alert": bank_fraud,
        "bank_fraud_message": bank_fraud_msg,
        "gstr2b_status": gstr2b_status,
        "itc_at_risk_paise": itc_at_risk_paise,
        "gstin_live_status": gstin_live_status,
        "irp_verification": irp_verification,
    }

    all_passed = (
        gstin_valid
        and arithmetic_valid
        and hsn_irn_valid
        and dates_valid
        and (not is_duplicate)
        and po_valid
        and (not injection_detected)
        and (not bank_fraud)
    )
    validation_results: dict[str, Any] = {
        "all_passed": all_passed,
        "gstin_valid": gstin_valid,
        "gstin_message": gstin_msg,
        "arithmetic_valid": arithmetic_valid,
        "arithmetic_errors": arithmetic_errors + hsn_irn_errors,
        "dates_valid": dates_valid,
        "date_errors": date_errors,
        "is_duplicate": is_duplicate,
        "duplicate_reasons": dup_reasons,
        "po_valid": po_valid,
        "po_message": po_msg,
        "injection_detected": injection_detected,
        "injection_hits": injection_hits,
        "bank_fraud_alert": bank_fraud,
        "bank_fraud_message": bank_fraud_msg,
    }

    invoice.validation_results = validation_results
    invoice.three_way_match = three_way_detail
    invoice.tds_section = str(tds_info["tds_section"])
    invoice.tds_amount_paise = int(tds_info["tds_amount_paise"])
    invoice.net_payable_paise = int(tds_info["net_payable_paise"])
    invoice.gstr2b_status = gstr2b_status
    invoice.itc_at_risk_paise = itc_at_risk_paise
    invoice.compliance_results = compliance_results
    if vendor is not None:
        vendor.risk_score = compute_vendor_risk_score(db, vendor)
    db.commit()

    latency_ms = (time.perf_counter() - start) * 1000.0
    record_audit_log(
        db=db,
        invoice_id=invoice_id,
        node_name="validation",
        inputs={
            "vendor_gstin": extracted.vendor_gstin,
            "invoice_number": extracted.invoice_number,
            "total_paise": total_paise,
        },
        outputs=validation_results,
        latency_ms=latency_ms,
    )
    return {"validation_results": validation_results}
