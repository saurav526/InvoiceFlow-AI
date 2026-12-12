"""Unit tests for LLM model routing (cheap model first, escalate on low confidence)."""

from app.schemas.invoice import ExtractedInvoiceData, ExtractedLineItem, FieldConfidences
from app.services.llm import LLMResult, extract_with_model_routing


class _StubProvider:
    def __init__(self, conf: float, model_name: str, tokens: int, cost: float) -> None:
        self.conf = conf
        self.model_name = model_name
        self.tokens = tokens
        self.cost = cost
        self.called = 0

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        self.called += 1
        data = ExtractedInvoiceData(
            vendor_name="Acme India Pvt Ltd",
            vendor_gstin="27AABCU9603R1ZP",
            invoice_number="INV-01",
            invoice_date="2026-12-01",
            line_items=[
                ExtractedLineItem(
                    description="SaaS",
                    qty=1,
                    rate=1000.0,
                    tax_percent=18.0,
                    amount=1000.0,
                )
            ],
            subtotal=1000.0,
            cgst=90.0,
            sgst=90.0,
            igst=0.0,
            total=1180.0,
            confidences=FieldConfidences(total=self.conf),
        )
        return LLMResult(
            data=data,
            token_count=self.tokens,
            cost_usd=self.cost,
            model_name=self.model_name,
        )

    def generate_text(self, prompt: str) -> LLMResult[str]:
        return LLMResult(data="ok", token_count=10, cost_usd=0.0, model_name=self.model_name)


def test_fast_model_sufficient_skips_escalation() -> None:
    fast = _StubProvider(conf=0.92, model_name="gemini-2.5-flash", tokens=100, cost=0.0001)
    strong = _StubProvider(conf=0.99, model_name="gemini-2.5-pro", tokens=300, cost=0.002)

    res, escalated = extract_with_model_routing(
        b"pdf", "application/pdf", fast_provider=fast, strong_provider=strong,
        escalation_threshold=0.80,
    )
    assert escalated is False
    assert fast.called == 1
    assert strong.called == 0
    assert res.model_name == "gemini-2.5-flash"


def test_low_confidence_escalates_to_strong_model() -> None:
    fast = _StubProvider(conf=0.62, model_name="gemini-2.5-flash", tokens=100, cost=0.0001)
    strong = _StubProvider(conf=0.95, model_name="gemini-2.5-pro", tokens=300, cost=0.002)

    res, escalated = extract_with_model_routing(
        b"pdf", "application/pdf", fast_provider=fast, strong_provider=strong,
        escalation_threshold=0.80,
    )
    assert escalated is True
    assert fast.called == 1
    assert strong.called == 1
    assert res.model_name == "gemini-2.5-pro"
    assert res.token_count == 400
