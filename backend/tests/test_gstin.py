"""Unit tests for Indian GSTIN format and mod-36 checksum validation."""

from app.agents.validation import compute_gstin_check_digit, validate_gstin


def test_valid_gstin_passes() -> None:
    prefix = "27AABCU9603R1Z"
    valid_gstin = prefix + compute_gstin_check_digit(prefix)
    ok, msg = validate_gstin(valid_gstin)
    assert ok is True
    assert "Valid" in msg


def test_invalid_gstin_checksum_fails() -> None:
    prefix = "29AABCT1332L1Z"
    check = compute_gstin_check_digit(prefix)
    wrong_check = "0" if check != "0" else "1"
    ok, msg = validate_gstin(prefix + wrong_check)
    assert ok is False
    assert "checksum mismatch" in msg


def test_invalid_gstin_format_fails() -> None:
    ok, _ = validate_gstin("INVALID123")
    assert ok is False


def test_invalid_state_code_fails() -> None:
    prefix = "95AABCU9603R1Z"
    bad_state = prefix + compute_gstin_check_digit(prefix)
    ok, msg = validate_gstin(bad_state)
    assert ok is False
    assert "state code" in msg
