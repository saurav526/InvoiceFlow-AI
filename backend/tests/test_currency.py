"""Unit tests for INR paise conversion and lakh/crore Indian digit grouping."""

from decimal import Decimal

from app.core.currency import (
    convert_to_inr_paise,
    format_inr,
    format_inr_compact,
    from_paise,
    to_paise,
)


def test_paise_conversion_and_rounding() -> None:
    assert to_paise(Decimal("12345.67")) == 1234567
    assert to_paise("100.005") == 10001
    assert from_paise(1234567) == Decimal("12345.67")


def test_indian_digit_grouping_and_lakh_crore() -> None:
    assert format_inr(0) == "₹0.00"
    assert format_inr(99950) == "₹999.50"
    assert format_inr(12345600) == "₹1,23,456.00"
    assert format_inr(123456750) == "₹12,34,567.50"
    assert format_inr(-500000) == "-₹5,000.00"

    assert format_inr_compact(42000000) == "₹4.2 L"
    assert format_inr_compact(1800000000) == "₹1.8 Cr"


def test_foreign_currency_to_inr_paise() -> None:
    assert convert_to_inr_paise(Decimal("100.00"), Decimal("85.50")) == 855000
