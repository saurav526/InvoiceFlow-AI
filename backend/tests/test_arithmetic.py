"""Unit tests for deterministic invoice arithmetic checks."""

from app.agents.validation import validate_arithmetic
from app.schemas.invoice import ExtractedInvoiceData, ExtractedLineItem


def _make_invoice(**overrides: object) -> ExtractedInvoiceData:
    defaults: dict[str, object] = {
        "vendor_name": "Tata Consultancy Services",
        "vendor_gstin": "27AAACT2727Q1ZW",
        "invoice_number": "INV-2026-001",
        "invoice_date": "2026-12-01",
        "line_items": [
            ExtractedLineItem(
                description="Cloud Hosting",
                qty=2,
                rate=5000.0,
                tax_percent=18.0,
                amount=10000.0,
            )
        ],
        "subtotal": 10000.0,
        "cgst": 900.0,
        "sgst": 900.0,
        "igst": 0.0,
        "total": 11800.0,
    }
    defaults.update(overrides)
    return ExtractedInvoiceData(**defaults)  # type: ignore[arg-type]


def test_valid_intrastate_arithmetic() -> None:
    ok, errors = validate_arithmetic(_make_invoice())
    assert ok is True
    assert errors == []


def test_valid_interstate_igst_arithmetic() -> None:
    inv = _make_invoice(cgst=0.0, sgst=0.0, igst=1800.0, total=11800.0)
    ok, errors = validate_arithmetic(inv)
    assert ok is True
    assert errors == []


def test_wrong_total_fails() -> None:
    inv = _make_invoice(total=12500.0)
    ok, errors = validate_arithmetic(inv)
    assert ok is False
    assert any("Grand total mismatch" in e for e in errors)


def test_mixed_cgst_and_igst_fails() -> None:
    inv = _make_invoice(cgst=900.0, sgst=900.0, igst=1800.0, total=13600.0)
    ok, errors = validate_arithmetic(inv)
    assert ok is False
    assert any("CGST/SGST and IGST" in e for e in errors)
