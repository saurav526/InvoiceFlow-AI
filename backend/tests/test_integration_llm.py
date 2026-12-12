"""Integration test calling the real LLM API configured in .env."""

from pathlib import Path

import pytest

from app.core.config import get_settings
from app.services.llm import get_llm_provider


@pytest.mark.integration
def test_real_llm_extraction_on_synthetic_pdf() -> None:
    settings = get_settings()
    if not settings.resolved_llm_api_key:
        pytest.fail("LLM_API_KEY is missing in .env; integration test requires real API key.")

    pdf_path = Path(__file__).resolve().parents[2] / "data" / "synthetic" / "pdfs" / "invoice_001.pdf"
    assert pdf_path.exists(), f"Missing synthetic test PDF at {pdf_path}"

    provider = get_llm_provider()
    res = provider.extract_invoice(pdf_path.read_bytes(), "application/pdf")
    assert res.data.invoice_number == "SYN-2026-001"
    assert res.data.total > 0
    assert res.token_count > 0
    assert res.cost_inr >= 0
