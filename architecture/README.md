# InvoiceFlow AI — Architecture Documentation

This directory contains the engineering architecture specifications for **InvoiceFlow AI**, a multi-tenant agentic GST invoice-to-payment automation platform for Indian SMBs.

## Document Index

| # | Document | Scope |
| :- | :--- | :--- |
| 00 | [`README.md`](README.md) | High-level system overview, architectural principles, and document index |
| 01 | [`01-system-context-and-deployment.md`](01-system-context-and-deployment.md) | System context, Docker Compose topology, Nginx proxy, AWS Terraform baseline, and Langfuse observability |
| 02 | [`02-agentic-pipeline-langgraph.md`](02-agentic-pipeline-langgraph.md) | 6-node LangGraph `StateGraph`, `InvoiceGraphState`, confidence-based LLM routing, and `pgvector` vendor memory |
| 03 | [`03-data-model-and-multitenancy.md`](03-data-model-and-multitenancy.md) | PostgreSQL 16 + `pgvector` schema, Alembic migrations, paise-exact money modeling, and org-scoped isolation |
| 04 | [`04-security-and-auditability.md`](04-security-and-auditability.md) | File guard, prompt-injection defense, Fernet field encryption, RBAC, rate limiting, and SHA-256 hash-chained `audit_logs` |
| 05 | [`05-gst-compliance-and-ml-engine.md`](05-gst-compliance-and-ml-engine.md) | Deterministic GSTIN/math/3-way PO/GRN validation, Section 17(5) ITC, TDS, MSME 43B(h), `IsolationForest`, and cash-flow forecasting |
| 06 | [`06-integrations-and-frontend.md`](06-integrations-and-frontend.md) | IMAP/WhatsApp ingestion, MockTally/TallyHTTP/Zoho Books connectors, NEFT/UPI payments, AI Copilot, and React 18 SPA |

## Architectural Principles

1. **Deterministic Guardrails Over Probabilistic Outputs**: Vision LLMs extract structured fields, but all arithmetic, GSTIN Mod-36 checksums, 3-way PO/GRN tolerances, TDS sections, and Section 17(5) ITC rules are enforced deterministically in Python using integer **paise** (`1 INR = 100 paise`).
2. **Fail-Closed Security**: Untrusted invoice bytes pass MIME + magic-byte + EICAR/executable (`MZ`/`ELF`) checks before storage, and extracted text is scanned for prompt-injection directives prior to downstream LLM calls.
3. **Tamper-Evident Auditability**: Every LangGraph node execution appends a SHA-256 hash-chained record to `audit_logs`, verifiable end-to-end via `GET /api/audit-logs/verify`.
4. **Provider-Agnostic AI**: Extraction and summarization sit behind `LLMProvider` (`GeminiProvider`, `OpenAIProvider`, `AnthropicProvider`, `OllamaProvider`) with confidence-based escalation from fast to strong models.
5. **Strict Multi-Tenant Isolation**: Organizations (`Organization`) isolate invoices, vendors, POs, GRNs, GSTR-2B records, settings, and AI Copilot queries.
