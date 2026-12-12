"""Provider-agnostic LLM wrapper with Gemini as default and structured output support."""

import base64
import json
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

import httpx

from app.config import get_settings
from app.schemas.invoice import ExtractedInvoiceData

T = TypeVar("T")

EXTRACTION_SYSTEM_PROMPT = """You are an expert Indian GST invoice data extraction engine.
Extract all fields accurately from the provided invoice document (PDF or image).
Rules:
- Format invoice_date and due_date as YYYY-MM-DD.
- Normalize vendor_gstin to 15 uppercase alphanumeric characters without spaces.
- Extract every line item with description, qty, rate, tax_percent, and pre-tax amount.
- Extract subtotal, cgst, sgst, igst, total, and currency (default INR).
- Provide honest per-field confidence scores between 0.0 and 1.0 in confidences.
  If a field is blurry, missing, or ambiguous, lower its confidence score accordingly."""


@dataclass
class LLMResult(Generic[T]):
    """Container for LLM output along with token, cost, and model telemetry."""

    data: T
    token_count: int
    cost_usd: float
    model_name: str = ""


class LLMProvider(Protocol):
    """Interface for swappable vision + text LLM providers."""

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        """Extract structured invoice data from PDF/image bytes."""

    def generate_text(self, prompt: str) -> LLMResult[str]:
        """Generate a short text response."""


class GeminiProvider:
    """Google Gemini provider using google-genai SDK and JSON schema structured output."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add GEMINI_API_KEY to .env to use Gemini."
            )
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._model = model

    def _estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        # Gemini 2.5 Flash approximate pricing ($0.15/1M input, $0.60/1M output)
        return (input_tokens * 0.00000015) + (output_tokens * 0.00000060)

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        from google.genai import types

        contents: Any = [
            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
            EXTRACTION_SYSTEM_PROMPT,
        ]
        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ExtractedInvoiceData,
                temperature=0.0,
            ),
        )
        usage = getattr(response, "usage_metadata", None)
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
        parsed = ExtractedInvoiceData.model_validate_json(response.text or "{}")
        return LLMResult(
            data=parsed,
            token_count=in_tok + out_tok,
            cost_usd=self._estimate_cost(in_tok, out_tok),
        )

    def generate_text(self, prompt: str) -> LLMResult[str]:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=256),
        )
        usage = getattr(response, "usage_metadata", None)
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
        return LLMResult(
            data=(response.text or "").strip(),
            token_count=in_tok + out_tok,
            cost_usd=self._estimate_cost(in_tok, out_tok),
        )


class OpenAIProvider:
    """OpenAI REST provider (easy swap via LLM_PROVIDER=openai)."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set.")
        self._api_key = api_key
        self._model = model

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        b64 = base64.b64encode(file_bytes).decode("ascii")
        schema = ExtractedInvoiceData.model_json_schema()
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                        },
                        {"type": "text", "text": "Extract invoice JSON matching schema."},
                    ],
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "invoice_extraction", "schema": schema},
            },
            "temperature": 0,
        }
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json=payload,
            timeout=60.0,
        )
        resp.raise_for_status()
        body = resp.json()
        content = body["choices"][0]["message"]["content"]
        tokens = int(body.get("usage", {}).get("total_tokens", 0))
        return LLMResult(
            data=ExtractedInvoiceData.model_validate_json(content),
            token_count=tokens,
            cost_usd=tokens * 0.0000004,
        )

    def generate_text(self, prompt: str) -> LLMResult[str]:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self._model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
                "max_tokens": 256,
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        body = resp.json()
        tokens = int(body.get("usage", {}).get("total_tokens", 0))
        return LLMResult(
            data=body["choices"][0]["message"]["content"].strip(),
            token_count=tokens,
            cost_usd=tokens * 0.0000004,
        )


class AnthropicProvider:
    """Anthropic Claude REST provider (swap via LLM_PROVIDER=anthropic)."""

    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-latest") -> None:
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set.")
        self._api_key = api_key
        self._model = model

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        b64 = base64.b64encode(file_bytes).decode("ascii")
        schema = json.dumps(ExtractedInvoiceData.model_json_schema())
        source_type = "document" if mime_type == "application/pdf" else "image"
        payload = {
            "model": self._model,
            "max_tokens": 2048,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": source_type,
                            "source": {
                                "type": "base64",
                                "media_type": mime_type,
                                "data": b64,
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                f"{EXTRACTION_SYSTEM_PROMPT}\n"
                                f"Return ONLY valid JSON matching schema: {schema}"
                            ),
                        },
                    ],
                }
            ],
        }
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
            },
            json=payload,
            timeout=60.0,
        )
        resp.raise_for_status()
        body = resp.json()
        text = body["content"][0]["text"]
        usage = body.get("usage", {})
        tokens = int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
        return LLMResult(
            data=ExtractedInvoiceData.model_validate_json(text),
            token_count=tokens,
            cost_usd=tokens * 0.000003,
        )

    def generate_text(self, prompt: str) -> LLMResult[str]:
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": self._model,
                "max_tokens": 256,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        body = resp.json()
        usage = body.get("usage", {})
        tokens = int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
        return LLMResult(
            data=body["content"][0]["text"].strip(),
            token_count=tokens,
            cost_usd=tokens * 0.000003,
        )


class OllamaProvider:
    """Local Ollama provider (swap via LLM_PROVIDER=ollama)."""

    def __init__(self, base_url: str, model: str = "llama3.2-vision") -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        b64 = base64.b64encode(file_bytes).decode("ascii")
        schema = ExtractedInvoiceData.model_json_schema()
        resp = httpx.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._model,
                "stream": False,
                "format": schema,
                "messages": [
                    {
                        "role": "user",
                        "content": EXTRACTION_SYSTEM_PROMPT,
                        "images": [b64],
                    }
                ],
            },
            timeout=120.0,
        )
        resp.raise_for_status()
        body = resp.json()
        content = body["message"]["content"]
        return LLMResult(
            data=ExtractedInvoiceData.model_validate_json(content),
            token_count=int(body.get("eval_count", 0)),
            cost_usd=0.0,
        )

    def generate_text(self, prompt: str) -> LLMResult[str]:
        resp = httpx.post(
            f"{self._base_url}/api/generate",
            json={"model": self._model, "prompt": prompt, "stream": False},
            timeout=60.0,
        )
        resp.raise_for_status()
        body = resp.json()
        return LLMResult(
            data=body.get("response", "").strip(),
            token_count=int(body.get("eval_count", 0)),
            cost_usd=0.0,
        )


class DemoPDFTextProvider:
    """Demo-mode PDF text extractor used only when DEMO_MODE=true and no API key is set."""

    def extract_invoice(
        self, file_bytes: bytes, mime_type: str
    ) -> LLMResult[ExtractedInvoiceData]:
        import re
        from io import BytesIO
        from pypdf import PdfReader
        from app.schemas.invoice import ExtractedLineItem, FieldConfidences

        text = ""
        if mime_type == "application/pdf":
            reader = PdfReader(BytesIO(file_bytes))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)

        def find(pattern: str, default: str = "") -> str:
            m = re.search(pattern, text)
            return m.group(1).strip() if m else default

        subtotal = float(find(r"Subtotal:\s*INR\s*([\d.]+)", "0"))
        cgst = float(find(r"CGST \(9%\):\s*INR\s*([\d.]+)", "0"))
        sgst = float(find(r"SGST \(9%\):\s*INR\s*([\d.]+)", "0"))
        igst = float(find(r"IGST \(18%\):\s*INR\s*([\d.]+)", "0"))
        total = float(find(r"Grand Total:\s*INR\s*([\d.]+)", "0"))

        line_match = re.search(
            r"Amount \(INR\)\s*\n(.+?)\s+(\d+)\s+([\d.]+)\s+(\d+)%\s+([\d.]+)",
            text,
            re.DOTALL,
        )
        if line_match:
            items = [
                ExtractedLineItem(
                    description=line_match.group(1).strip(),
                    qty=float(line_match.group(2)),
                    rate=float(line_match.group(3)),
                    tax_percent=float(line_match.group(4)),
                    amount=float(line_match.group(5)),
                )
            ]
        else:
            items = [
                ExtractedLineItem(
                    description="Services",
                    qty=1.0,
                    rate=subtotal,
                    tax_percent=18.0,
                    amount=subtotal,
                )
            ]

        data = ExtractedInvoiceData(
            vendor_name=find(r"Supplier:\s*(.+)", "Demo Vendor"),
            vendor_gstin=find(r"Supplier GSTIN:\s*([A-Z0-9]+)", "27AABCU9603R1ZP"),
            invoice_number=find(r"Invoice No:\s*(\S+)", "DEMO-001"),
            invoice_date=find(r"Invoice Date:\s*(\d{4}-\d{2}-\d{2})", "2026-12-01"),
            due_date=find(r"Due Date:\s*(\d{4}-\d{2}-\d{2})", "2026-12-31"),
            line_items=items,
            subtotal=subtotal,
            cgst=cgst,
            sgst=sgst,
            igst=igst,
            total=total,
            currency="INR",
            confidences=FieldConfidences(),
        )
        return LLMResult(
            data=data,
            token_count=320,
            cost_usd=0.00012,
            model_name="demo-pdf-parser",
        )

    def generate_text(self, prompt: str) -> LLMResult[str]:
        return LLMResult(
            data="Amount compared against vendor historical distribution.",
            token_count=45,
            cost_usd=0.00001,
            model_name="demo-pdf-parser",
        )


def get_llm_provider(model_override: str | None = None) -> LLMProvider:
    """Instantiate configured LLM provider from environment settings."""
    settings = get_settings()
    provider = settings.llm_provider.lower().strip()
    model = model_override or settings.llm_model
    if provider == "gemini":
        if not settings.gemini_api_key and settings.demo_mode:
            return DemoPDFTextProvider()
        return GeminiProvider(api_key=settings.gemini_api_key, model=model)
    if provider == "openai":
        return OpenAIProvider(api_key=settings.openai_api_key, model=model)
    if provider == "anthropic":
        return AnthropicProvider(api_key=settings.anthropic_api_key, model=model)
    if provider == "ollama":
        return OllamaProvider(base_url=settings.ollama_base_url, model=model)
    raise ValueError(f"Unsupported LLM_PROVIDER: {settings.llm_provider}")


def extract_with_model_routing(
    file_bytes: bytes,
    mime_type: str,
    fast_provider: LLMProvider | None = None,
    strong_provider: LLMProvider | None = None,
    escalation_threshold: float | None = None,
) -> tuple[LLMResult[ExtractedInvoiceData], bool]:
    """Run cheap/fast model first and escalate to strong model on low confidence.

    Returns (final_result, escalated_bool).
    """
    settings = get_settings()
    threshold = (
        escalation_threshold
        if escalation_threshold is not None
        else settings.llm_escalation_threshold
    )
    fast = fast_provider or get_llm_provider(settings.llm_model)
    fast_res = fast.extract_invoice(file_bytes=file_bytes, mime_type=mime_type)
    if not fast_res.model_name:
        fast_res.model_name = settings.llm_model

    conf_values = list(fast_res.data.confidences.model_dump().values())
    min_conf = min(conf_values) if conf_values else 1.0
    if min_conf >= threshold or settings.llm_strong_model == settings.llm_model:
        return fast_res, False

    strong = strong_provider or get_llm_provider(settings.llm_strong_model)
    strong_res = strong.extract_invoice(file_bytes=file_bytes, mime_type=mime_type)
    if not strong_res.model_name:
        strong_res.model_name = settings.llm_strong_model

    strong_conf_values = list(strong_res.data.confidences.model_dump().values())
    strong_min_conf = min(strong_conf_values) if strong_conf_values else 1.0
    chosen = strong_res if strong_min_conf >= min_conf else fast_res
    combined = LLMResult(
        data=chosen.data,
        token_count=fast_res.token_count + strong_res.token_count,
        cost_usd=fast_res.cost_usd + strong_res.cost_usd,
        model_name=chosen.model_name,
    )
    return combined, True
