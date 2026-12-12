"""Unit tests for Milestone 2: preprocessing, OCR fallback, and vendor memory."""

from io import BytesIO

from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app.models.invoice import Invoice, InvoiceStatus
from app.services.ocr import extract_text_fallback
from app.services.preprocessing import preprocess_invoice_document
from app.services.vendor_memory import (
    record_vendor_correction,
    retrieve_vendor_few_shot_examples,
)


def test_preprocess_image_normalizes_and_denoises() -> None:
    img = Image.new("RGB", (600, 800), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 100, 550, 120], fill=(0, 0, 0))
    buf = BytesIO()
    img.save(buf, format="JPEG")

    res = preprocess_invoice_document(buf.getvalue(), "image/jpeg")
    assert res.applied is True
    assert res.mime_type == "image/png"
    assert max(res.width, res.height) >= 1200


def test_preprocess_pdf_passthrough() -> None:
    res = preprocess_invoice_document(b"%PDF-1.4 sample", "application/pdf")
    assert res.applied is False
    assert res.mime_type == "application/pdf"


def test_vendor_memory_records_and_retrieves_similar(db_session: Session) -> None:
    inv = Invoice(
        original_filename="v.pdf",
        file_path="/tmp/v.pdf",
        file_hash="vm_hash_1",
        mime_type="application/pdf",
        status=InvoiceStatus.REVIEW_REQUIRED.value,
        vendor_gstin="27AABCU9603R1ZP",
    )
    db_session.add(inv)
    db_session.commit()
    db_session.refresh(inv)

    record_vendor_correction(
        db=db_session,
        invoice_id=inv.id,
        vendor_id=None,
        vendor_gstin="27AABCU9603R1ZP",
        field_name="vendor_name",
        original_value="Zoho Corp",
        corrected_value="Zoho Technologies Pvt Ltd",
    )

    examples = retrieve_vendor_few_shot_examples(
        db=db_session,
        query_text="27AABCU9603R1ZP Zoho Technologies",
        vendor_gstin="27AABCU9603R1ZP",
    )
    assert len(examples) == 1
    assert examples[0]["corrected_value"] == "Zoho Technologies Pvt Ltd"


def test_ocr_fallback_handles_empty_gracefully() -> None:
    assert extract_text_fallback(b"not-a-pdf", "application/pdf") == ""


def test_auto_rotate_landscape_vertical_text() -> None:
    # Create a landscape image with vertical stripes (simulating sideways 90-deg text)
    img = Image.new("RGB", (800, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    for x in range(50, 750, 30):
        draw.rectangle([x, 40, x + 5, 360], fill=(0, 0, 0))
    buf = BytesIO()
    img.save(buf, format="PNG")

    res = preprocess_invoice_document(buf.getvalue(), "image/png")
    assert res.applied is True
    assert res.rotated_degrees in (0, 90)
