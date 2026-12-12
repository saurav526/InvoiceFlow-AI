"""Unit tests for India-specific GST type, HSN/SAC, and IRN validation."""

from app.agents.validation import validate_gst_type, validate_hsn_and_irn
from app.schemas.invoice import ExtractedInvoiceData, ExtractedLineItem


def test_intrastate_vs_interstate_gst_type() -> None:
    # Intra-state (27 -> 27) with CGST+SGST passes
    ok, _ = validate_gst_type("27AABCU9603R1ZP", "27AAACT2727Q1ZW", "27", 90000, 90000, 0)
    assert ok is True

    # Intra-state (27 -> 27) with IGST fails
    ok_bad, errs = validate_gst_type("27AABCU9603R1ZP", "27AAACT2727Q1ZW", "27", 0, 0, 180000)
    assert ok_bad is False
    assert any("Intra-state" in e for e in errs)

    # Inter-state (33 -> 27) with CGST+SGST fails
    ok_inter_bad, errs2 = validate_gst_type("33AAACZ1234A1Z2", "27AAACT2727Q1ZW", "27", 90000, 90000, 0)
    assert ok_inter_bad is False
    assert any("Inter-state" in e for e in errs2)


def test_hsn_and_irn_validation() -> None:
    inv = ExtractedInvoiceData(
        vendor_name="Zoho",
        vendor_gstin="33AAACZ1234A1Z2",
        invoice_number="INV-1",
        invoice_date="2026-12-01",
        line_items=[
            ExtractedLineItem(
                hsn_sac="998314",
                description="SaaS",
                qty=1,
                rate=1000.0,
                tax_percent=18.0,
                amount=1000.0,
            )
        ],
        subtotal=1000.0,
        igst=180.0,
        total=1180.0,
        irn="a" * 64,
    )
    ok, errs = validate_hsn_and_irn(inv)
    assert ok is True
    assert errs == []

    inv.irn = "short-irn"
    ok_bad, errs_bad = validate_hsn_and_irn(inv)
    assert ok_bad is False
    assert any("IRN" in e for e in errs_bad)
