# 02 — Agentic Pipeline & LLM Routing Architecture

## 1. LangGraph State Machine

The core invoice processing workflow is compiled as a 6-node `StateGraph` in [`backend/app/agents/graph.py`](../backend/app/agents/graph.py) using [`InvoiceGraphState`](../backend/app/agents/state.py).

```mermaid
stateDiagram-v2
    [*] --> ingestion
    ingestion --> extraction
    extraction --> validation
    validation --> anomaly
    anomaly --> decision
    decision --> export : decision == "approved"
    decision --> [*] : review_required / rejected
    export --> [*]
```

### Shared State (`InvoiceGraphState`)
Defined as a `TypedDict(total=False)` in `backend/app/agents/state.py`:
- **Input metadata**: `invoice_id`, `file_path`, `mime_type`, `original_filename`
- **Extraction**: `extracted_data`
- **Validation & ML**: `validation_results`, `anomaly_score`, `anomaly_explanation`
- **Decision & Export**: `decision`, `decision_reasons`, `export_status`, `export_path`
- **Failure**: `error`

### Error Recovery
`process_invoice_pipeline` wraps `app_graph.invoke({"invoice_id": invoice_id})` in a `try/except`:
- On unhandled exceptions, the invoice status is marked `failed` (`InvoiceStatus.FAILED.value`) with `error_message`.
- A `pipeline_error` entry is appended to the hash-chained `audit_logs`.

## 2. Node Responsibilities

1. **Ingestion (`app/agents/ingestion.py`)**: Loads file metadata, computes SHA-256 content hashes, and prepares the document for extraction.
2. **Extraction (`app/agents/extraction.py`)**:
   - Preprocesses PDF/image bytes (`app/services/preprocessing.py`).
   - Queries `pgvector` vendor memory (`app/services/vendor_memory.py`) for prior human corrections.
   - Invokes the fast vision LLM (`resolved_model_fast`, default `gemini-3.5-flash-lite`) to extract `ExtractedInvoiceData` JSON (GSTINs, place of supply, line items with HSN/SAC, CGST/SGST/IGST/Cess/TCS, IRN, QR flag, bank details, bounding boxes, and per-field `confidences`).
   - Escalates to `llm_model_strong` (default `gemini-3.5-flash`) if confidence falls below `llm_escalation_threshold` (`0.80`).
3. **Validation (`app/agents/validation.py`)**: Executes deterministic GST, arithmetic, 3-way PO/GRN, compliance, and prompt-injection checks (zero LLM calls).
4. **Anomaly (`app/agents/anomaly.py`)**: Computes statistical/ML anomaly score against vendor history and generates a sanitized explanation.
5. **Decision (`app/agents/decision.py`)**: Evaluates validation pass/fail, confidence threshold (`0.85`), anomaly threshold (`0.65`), and auto-approval cap (`default_max_auto_approve_paise = 10000000`, i.e. `₹1,00,000.00`).
6. **Export (`app/agents/export.py`)**: Dispatches approved invoices to the configured ERP connector (`MockTally`, `TallyHTTP`, or `ZohoBooks`).

## 3. Provider-Agnostic LLM Layer & Active Learning

### Swappable Providers (`backend/app/services/llm.py`)
All providers implement the `LLMProvider` protocol (`extract_invoice` and `generate_text`) returning `LLMResult[T]` with `token_count`, `cost_usd`, `cost_inr`, and `model_name`:
- `GeminiProvider` (`google-genai` SDK with JSON schema structured output)
- `OpenAIProvider`
- `AnthropicProvider`
- `OllamaProvider` (local models via `OLLAMA_BASE_URL`)

### Active Learning Vendor Memory (`backend/app/services/vendor_memory.py`)
When an accountant corrects an extracted field in the Review Queue:
1. `record_vendor_correction` computes a text embedding (`app/services/embeddings.py`) and persists a `VendorCorrection` row.
2. On future invoices from the same vendor/GSTIN, cosine similarity retrieves the top matching corrections as few-shot hints for the Extraction Agent.
