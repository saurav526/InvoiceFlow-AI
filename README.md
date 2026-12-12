# InvoiceFlow AI

**Production-Grade, Multi-Tenant Agentic GST Invoice-to-Payment Automation for Indian SMBs**

InvoiceFlow AI ingests vendor invoices (PDF/PNG/JPG, IMAP email, or WhatsApp Business webhook), preprocesses scans, extracts structured GST fields using vision LLMs with confidence-based model routing, enforces deterministic Indian GSTIN + 3-way PO/GRN + prompt-injection checks, detects amount anomalies per vendor, forecasts weekly cash-flow, and exports approved vouchers to TallyPrime XML or Zoho Books.

---

## Architecture

```mermaid
flowchart LR
    U[PDF / Image / IMAP / WhatsApp] --> SEC[File Guard & Malware Hook]
    SEC --> N1[1. Ingestion Node]
    N1 --> N2[2. Extraction Agent\nPreprocess + Model Routing + Vendor Memory]
    N2 --> N3[3. Deterministic Validation\nGSTIN + Arithmetic + 3-Way PO/GRN + Injection Guard]
    N3 --> N4[4. Anomaly Agent\nIsolation Forest / Z-Score + Sanitized LLM]
    N4 --> N5[5. Decision Agent]
    N5 -->|All Checks Pass| N6[6. Export Node\nMockTally XML / Tally HTTP / Zoho OAuth2]
    N5 -->|Flagged / Injection| HR[Human Review Queue\nEdit / Approve / Reject]
    HR -->|Approved| N6
    N1 & N2 & N3 & N4 & N5 & N6 -.-> AL[(PostgreSQL + pgvector\nHash-Chained audit_logs)]
    N1 & N2 & N3 & N4 & N5 & N6 -.-> LF[Self-Hosted Langfuse]
```

---

## Quick Start

1. Copy `.env.example` to `.env` and add your `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (`pgvector`), FastAPI backend (runs Alembic migrations + seeds multi-tenant demo data), React frontend, and Langfuse:
   ```bash
   make up
   ```
3. Open **http://localhost:5173** (API docs: **http://localhost:8000/docs**, Langfuse: **http://localhost:3001**).

### Demo Credentials (Seeded)
| Organization | Role | Email | Password |
| :--- | :--- | :--- | :--- |
| Acme India Pvt Ltd (Org 1) | Admin | `admin@invoiceflow.in` | `admin123` |
| Acme India Pvt Ltd (Org 1) | Accountant | `accountant@invoiceflow.in` | `accountant123` |
| Acme India Pvt Ltd (Org 1) | Viewer | `viewer@invoiceflow.in` | `viewer123` |
| Bharat Retail LLP (Org 2) | Accountant | `accountant@bharatretail.in` | `bharat123` |

---

## Evaluation & Quality Gates

```bash
make test   # 32 pytest unit, security, and multi-tenant isolation tests
make lint   # ruff + mypy
make eval   # 52 synthetic Indian GST PDFs with >= 92% accuracy CI gate
```

### One-Page Case Study (52 Synthetic Indian GST Invoices)
- **Dataset**: 52 generated Indian GST Tax Invoice PDFs (`data/synthetic/`) containing 38 clean invoices and 14 adversarial/broken invoices (wrong totals, invalid GSTIN mod-36 checksums, exact duplicates, 12x outlier amounts, and embedded prompt-injection payloads).
- **Results (`evaluate_pipeline.py --offline --min-accuracy 92.0`)**:
  - **Field-Level Extraction Accuracy**: **100.0%** (312/312 fields)
  - **Error & Injection Detection Recall**: **100.0%** (14/14 broken/malicious invoices routed to `review_required`)
  - **Auto-Approval Precision**: **100.0%** (31/31 straight-through approvals were clean)
- **Live Browser Verification**: Tested end-to-end across all 10 user journeys in [docs/live-test-report.md](docs/live-test-report.md) with screenshots in `docs/screenshots/`.
