# InvoiceFlow AI

**Agentic GST Invoice-to-Payment Automation for Indian SMBs**

InvoiceFlow AI ingests PDF/PNG/JPG vendor invoices, extracts structured GST fields using a vision-capable LLM (Gemini default, provider-agnostic), runs deterministic Indian GSTIN & arithmetic validations, detects spend anomalies per vendor with scikit-learn Isolation Forest, routes uncertain items to human-in-the-loop review, and exports approved vouchers to Tally-compatible XML.

## Architecture

```mermaid
flowchart LR
    U[PDF / PNG / JPG Upload] --> N1[1. Ingestion Node]
    N1 --> N2[2. Vision Extraction Agent\nGemini Structured JSON]
    N2 --> N3[3. Deterministic Validation\nGSTIN + Arithmetic + Dup + PO]
    N3 --> N4[4. Anomaly Agent\nIsolation Forest / Z-Score + LLM]
    N4 --> N5[5. Decision Agent]
    N5 -->|All Checks Pass| N6[6. Export Node\nMockTally XML / Zoho Stub]
    N5 -->|Flagged| HR[Human Review Queue\nEdit / Approve / Reject]
    HR -->|Approved| N6
    N1 & N2 & N3 & N4 & N5 & N6 -.-> AL[(PostgreSQL + pgvector\naudit_logs)]
```

## Quick Start (One Command)

1. Copy `.env.example` to `.env` and add your `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL (with `pgvector`), FastAPI backend (runs Alembic migrations + seeds demo data automatically), and React frontend:
   ```bash
   docker compose up --build
   ```
3. Open the app at **http://localhost:3000** (API docs at **http://localhost:8000/docs**).

## Demo Walkthrough

1. **Sign in** at `http://localhost:3000/login` using one of the seeded accounts:
   - **Admin**: `admin@invoiceflow.in` / `admin123`
   - **Accountant**: `accountant@invoiceflow.in` / `accountant123`
   - **Viewer**: `viewer@invoiceflow.in` / `viewer123`
2. **Dashboard**: View processed count, auto-approval rate, hours saved estimate, errors caught, and Spend by Vendor.
3. **Upload an Invoice**: Upload a GST PDF/PNG/JPG from the Dashboard or Invoices page. The LangGraph state machine processes it asynchronously in the background.
4. **Review Queue**: Open flagged invoices to inspect the original document side-by-side with confidence-colored extracted fields, validation errors, anomaly explanation, and the per-node agent execution trace (latency, tokens, USD cost).
5. **Approve & Export**: Approve (or edit & approve) an invoice to generate a Tally-compatible Purchase Voucher XML in `/exports` and download it from the UI.
6. **Settings**: Admins can tune confidence, anomaly, and max auto-approve amount thresholds.

## Local Development, Tests & Evaluation

```bash
# Run unit tests
cd backend && pytest -v

# Generate 50 synthetic Indian GST PDFs + labels.json
cd backend && python scripts/generate_synthetic_invoices.py

# Run evaluation script (offline PDF-text mode, or omit --offline to use Gemini)
cd backend && python scripts/evaluate_pipeline.py --offline
```
