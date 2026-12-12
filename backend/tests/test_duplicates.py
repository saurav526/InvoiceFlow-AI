"""Unit tests for exact and fuzzy duplicate invoice detection."""

from sqlalchemy.orm import Session

from app.agents.validation import detect_duplicates
from app.models.invoice import Invoice, InvoiceStatus


def test_exact_duplicate_detected(db_session: Session) -> None:
    existing = Invoice(
        original_filename="inv1.pdf",
        file_path="/tmp/inv1.pdf",
        file_hash="hash1",
        mime_type="application/pdf",
        status=InvoiceStatus.APPROVED.value,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-100",
        invoice_date="2026-12-01",
        total_paise=1180000,
    )
    db_session.add(existing)
    db_session.commit()

    is_dup, reasons = detect_duplicates(
        db=db_session,
        invoice_id=999,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-100",
        total_paise=1180000,
        invoice_date_str="2026-12-01",
    )
    assert is_dup is True
    assert any("Exact duplicate" in r for r in reasons)


def test_fuzzy_duplicate_detected_within_3_days(db_session: Session) -> None:
    existing = Invoice(
        original_filename="inv1.pdf",
        file_path="/tmp/inv1.pdf",
        file_hash="hash2",
        mime_type="application/pdf",
        status=InvoiceStatus.EXPORTED.value,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-100",
        invoice_date="2026-12-01",
        total_paise=2500000,
    )
    db_session.add(existing)
    db_session.commit()

    is_dup, reasons = detect_duplicates(
        db=db_session,
        invoice_id=999,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-101-COPY",
        total_paise=2500000,
        invoice_date_str="2026-12-03",
    )
    assert is_dup is True
    assert any("Fuzzy duplicate" in r for r in reasons)


def test_rejected_invoice_not_flagged_as_duplicate(db_session: Session) -> None:
    rejected = Invoice(
        original_filename="inv_rej.pdf",
        file_path="/tmp/inv_rej.pdf",
        file_hash="hash3",
        mime_type="application/pdf",
        status=InvoiceStatus.REJECTED.value,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-200",
        invoice_date="2026-12-01",
        total_paise=1500000,
    )
    db_session.add(rejected)
    db_session.commit()

    is_dup, reasons = detect_duplicates(
        db=db_session,
        invoice_id=999,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-200",
        total_paise=1500000,
        invoice_date_str="2026-12-01",
    )
    assert is_dup is False
    assert reasons == []
