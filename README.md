# InvoiceFlow AI

**Multi-Tenant Agentic GST Invoice-to-Payment Automation Platform for Indian SMBs**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-6--Node_Pipeline-1C3C3C)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-pgvector-4169E1?logo=postgresql&logoColor=white)
![React](https://img.shields.io/badge/React-18_%2B_TypeScript-61DAFB?logo=react&logoColor=black)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-3.4-06B6D4?logo=tailwindcss&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform_AWS-7B42BC?logo=terraform&logoColor=white)

InvoiceFlow AI is an end-to-end Accounts Payable (AP) and GST compliance automation engine built for Indian SMBs. It ingests vendor invoices across multiple channels, extracts structured GST fields via confidence-routed vision LLMs, enforces deterministic Indian statutory and 3-way PO/GRN validation in paise-exact integer arithmetic, scores vendor amount anomalies with `scikit-learn`, forecasts weekly cash flow, and exports approved vouchers directly to TallyPrime XML or Zoho Books.

### Why InvoiceFlow AI?
- **Deterministic Compliance, Probabilistic Extraction**: LLMs extract fields, but all GSTIN Mod-36 checksums, CGST/SGST vs. IGST math, TDS, Section 17(5) ITC, and 3-way PO/GRN checks run in zero-LLM, paise-exact integer arithmetic (`1 INR = 100 paise`).
- **Confidence-Routed Cost Control**: Starts with a fast model (`LLM_MODEL_FAST`) and escalates to a stronger model (`LLM_MODEL_STRONG`) only when field confidence falls below `LLM_ESCALATION_THRESHOLD`.
- **Active Learning Vendor Memory**: Human review edits are embedded as `VendorCorrection` vectors in `pgvector` and injected as few-shot hints on future invoices from the same vendor.
- **Defense-in-Depth & Tamper-Evident Audits**: Magic-byte + EICAR/ELF file guard, prompt-injection detection/redaction, Fernet field encryption, RBAC, and a SHA-256 hash-chained `audit_logs` table.
- **Operator-First Workspace**: Keyboard-driven Review Queue (`J`/`K`/`A`/`R`/`E`), global Command Palette (`Ctrl+K`), GSTR-2B reconciliation, NEFT/UPI payment batching, and an org-scoped AP Copilot.

---

## Table of Contents

- [Architecture](#architecture)
- [Core Engineering Capabilities](#core-engineering-capabilities)
- [Frontend Workspace](#frontend-workspace)
- [Repository Structure](#repository-structure)
- [Quick Start (Docker)](#quick-start-docker)
- [Local Development Setup](#local-development-setup)
- [Configuration & Environment Variables](#configuration--environment-variables)
- [API Surface](#api-surface)
- [Quality Gates, Testing & Evaluation](#quality-gates-testing--evaluation)
- [Infrastructure & Deployment](#infrastructure--deployment)
- [Architecture Deep Dives & Verification](#architecture-deep-dives--verification)

---

## Architecture

InvoiceFlow AI orchestrates every invoice through a 6-node [LangGraph state machine](backend/app/agents/graph.py) backed by PostgreSQL (`pgvector`), immutable hash-chained audit logs, and self-hosted Langfuse observability.

```mermaid
flowchart LR
    IN["PDF / Image / ZIP / IMAP / WhatsApp"] --> FG["File Guard & Malware Hook\nMIME + Magic Bytes + EICAR/ELF"]
    FG --> N1["1. Ingestion Node"]
    N1 --> N2["2. Extraction Agent\nPreprocess + Model Routing + Vendor Memory"]
    N2 --> N3["3. Deterministic Validation\nGSTIN Mod-36 + Paise Math + 3-Way PO/GRN + Injection Guard"]
    N3 --> N4["4. Anomaly Agent\nIsolation Forest / Z-Score + Sanitized LLM"]
    N4 --> N5["5. Decision Agent\nConfidence, Anomaly, Amount & SLA Rules"]
    N5 -->|Auto-Approved| N6["6. Export Node\nMockTally XML / Tally HTTP / Zoho OAuth2"]
    N5 -->|Flagged / Injection / Over Slab| HR["Human Review Queue\nEdit / Approve / Reject"]
    HR -->|Approved| N6
    N1 & N2 & N3 & N4 & N5 & N6 -.-> AL[("PostgreSQL 16 + pgvector\nSHA-256 Hash-Chained audit_logs")]
    N1 & N2 & N3 & N4 & N5 & N6 -.-> LF["Self-Hosted Langfuse"]
```

### Pipeline Execution Flow
1. **Ingestion (`ingestion`)**: Persists uploaded bytes, computes SHA-256 file hashes for duplicate detection, and initializes pipeline state.
2. **Extraction (`extraction`)**: Preprocesses scans and invokes a vision LLM with confidence-based escalation (`LLM_MODEL_FAST` → `LLM_MODEL_STRONG` when field confidence drops below `LLM_ESCALATION_THRESHOLD`). Retrieves few-shot correction hints from `pgvector` vendor memory (`VendorCorrection`).
3. **Deterministic Validation (`validation`)**: Zero-LLM, paise-exact statutory and procurement checks (GSTIN Mod-36 checksum, CGST/SGST vs. IGST math, 3-way PO/GRN matching, Section 17(5) ITC eligibility, TDS computation, MSME 43B(h) deadlines, bank detail change detection, and prompt-injection scanning).
4. **Anomaly Detection (`anomaly`)**: Scores invoice totals against vendor history using `IsolationForest` (≥ 10 historical invoices) or Z-score fallback (< 10 invoices), paired with sanitized LLM risk summarization.
5. **Decision (`decision`)**: Routes clean invoices within `default_max_auto_approve_paise` (default `₹1,00,000.00`) and confidence/anomaly thresholds to `approved`; routes exceptions, prompt-injection hits, or high-value slabs to `review_required`.
6. **Export (`export`)**: Generates TallyPrime-compatible XML vouchers (`MockTally`), pushes via `TallyHTTP`, or syncs via `ZohoBooks` OAuth2.

---

## Core Engineering Capabilities

| Domain | Implementation Details | Source |
| :--- | :--- | :--- |
| **Multi-Channel Ingestion** | Single/ZIP PDF, PNG, JPG uploads (20 MB limit); IMAP mailbox polling; WhatsApp Business webhook (`GET`/`POST`) | [`app/api/invoices.py`](backend/app/api/invoices.py), [`app/api/channels.py`](backend/app/api/channels.py) |
| **Provider-Agnostic LLM Routing** | Swappable `GeminiProvider`, `OpenAIProvider`, `AnthropicProvider`, and `OllamaProvider` with INR/USD token telemetry | [`app/services/llm.py`](backend/app/services/llm.py) |
| **Active Learning Memory** | Stores human review edits as `VendorCorrection` embeddings in `pgvector` and injects top cosine-similarity hints into extraction | [`app/services/vendor_memory.py`](backend/app/services/vendor_memory.py) |
| **India GST & Compliance** | 15-char GSTIN Mod-36 checksum, HSN/SAC & 64-char IRN regex, GST slab checks (`0/3/5/12/18/28%`), GSTR-2B JSON reconciliation, Section 17(5) blocked ITC, TDS (`194I/194J/194C/194Q`), MSME 43B(h) | [`app/agents/validation.py`](backend/app/agents/validation.py), [`app/services/compliance.py`](backend/app/services/compliance.py) |
| **ML Anomaly & Forecasting** | `scikit-learn` `IsolationForest` / Z-score vendor amount scoring; 8-week payables cash-flow projection & crunch alerts | [`app/ml/anomaly_detector.py`](backend/app/ml/anomaly_detector.py), [`app/ml/forecaster.py`](backend/app/ml/forecaster.py) |
| **Security & Guardrails** | Magic-byte + EICAR/executable (`MZ`/`ELF`) file guard; regex prompt-injection detection & redaction; Fernet (`AES-128-CBC + HMAC-SHA256`) field encryption; rate limiting & security headers | [`app/security/`](backend/app/security/) |
| **Tamper-Evident Audit Log** | SHA-256 hash-chained `audit_logs` linking every LangGraph node execution to `GENESIS_HASH`, verifiable via `/api/audit-logs/verify` | [`app/services/audit.py`](backend/app/services/audit.py) |
| **Multi-Tenancy & RBAC** | Organization-isolated queries and JWT/Google OAuth2 auth with `OWNER`, `ADMIN`, `ACCOUNTANT`, and `VIEWER` roles | [`app/api/deps.py`](backend/app/api/deps.py), [`app/models/user.py`](backend/app/models/user.py) |
| **Payments, Reports & Copilot** | NEFT CSV & UPI payment batching, GST billing plans, CSV/PDF exports, and org-scoped AI Copilot (`/api/copilot/ask`) | [`app/api/payments.py`](backend/app/api/payments.py), [`app/api/copilot.py`](backend/app/api/copilot.py) |

---

## Frontend Workspace

Built with **React 18**, **TypeScript**, **Vite**, **Tailwind CSS**, **Recharts**, and **Lucide** icons ([`frontend/src/pages/`](frontend/src/pages/)):

- **Dashboard (`DashboardPage`)**: AP spend KPIs, savings vs. manual processing, LLM cost telemetry, and 8-week cash-flow forecast charts.
- **Invoices & Detail (`InvoicesPage`, `InvoiceDetailPage`)**: Multi-file/ZIP upload, extraction confidence breakdown, line-item view, audit trail, and Tally/Zoho export status.
- **Review Queue (`ReviewQueuePage`)**: Split-pane verification workflow with keyboard shortcuts (`J`/`K` navigate, `A` approve, `R` reject, `E` edit) that feed `VendorCorrection` active learning.
- **Compliance & Procurement (`GSTR2BPage`, `PurchaseOrdersPage`, `VendorsPage`)**: GSTR-2B JSON reconciliation, 3-way PO/GRN matching, and vendor MSME/risk management.
- **Payments, Reports & Copilot (`PaymentsPage`, `ReportsPage`, `CopilotPage`)**: NEFT/UPI batch generation, downloadable GST/AP reports, and natural-language spend Q&A.
- **Admin & Settings (`AdminPage`, `SettingsPage`)**: Approval slabs, RBAC user management, audit-chain verification, and integration configuration, plus a global **Command Palette (`Ctrl+K`)**.

---

## Repository Structure

```text
InvoiceFlow AI/
├── architecture/                 # System, pipeline, data, security, compliance & frontend specs
├── backend/
│   ├── alembic/                  # Database migrations (001–004)
│   ├── app/
│   │   ├── agents/               # 6-node LangGraph pipeline (ingestion → export)
│   │   ├── api/                  # FastAPI routers (auth, invoices, compliance, payments, copilot, etc.)
│   │   ├── connectors/           # MockTally XML, Tally HTTP, Zoho Books OAuth2
│   │   ├── core/                 # Pydantic Settings, INR/paise currency, Langfuse tracer
│   │   ├── ml/                   # IsolationForest anomaly detector & cash-flow forecaster
│   │   ├── models/               # SQLAlchemy 2.0 + pgvector ORM models
│   │   ├── schemas/              # Pydantic v2 request/response schemas
│   │   ├── security/             # File guard, injection guard, Fernet encryption, rate limiter, headers
│   │   └── services/             # LLM routing, OCR, preprocessing, audit chain, compliance, vendor memory
│   ├── scripts/                  # Synthetic GST PDF generator, offline/live evaluator, DB seeder
│   ├── tests/                    # Unit, security, compliance, model routing, and multi-tenancy pytest suite
│   ├── Dockerfile
│   ├── pyproject.toml            # Ruff, Mypy (strict untyped defs + pydantic plugin), Pytest config
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                  # Typed API client
│   │   ├── components/           # Layout, Command Palette (Ctrl+K), StatusBadge
│   │   ├── context/              # AuthContext
│   │   ├── pages/                # 13 SPA pages (Dashboard, Invoices, Review Queue, GSTR-2B, POs, etc.)
│   │   └── utils/                # INR formatting utilities
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── infra/
│   └── terraform/main.tf         # AWS S3, ECS cluster, and RDS PostgreSQL 16.3 baseline (ap-south-1)
├── docs/
│   ├── live-test-report.md       # End-to-end live browser verification report
│   └── screenshots/              # UI & security verification captures
├── docker-compose.yml            # PostgreSQL (pgvector), FastAPI API, React/Nginx frontend, Langfuse
├── Makefile                      # Standardized dev, test, lint, typecheck, seed, and eval commands
└── .env.example                  # Environment configuration template
```

---

## Quick Start (Docker)

### Prerequisites
- Docker & Docker Compose
- An API key for your chosen LLM provider (Gemini by default)

### 1. Configure Environment
```bash
# Linux/macOS
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```
Edit `.env` and set your LLM credentials and secrets (at minimum `LLM_API_KEY` or `GEMINI_API_KEY`, plus `JWT_SECRET_KEY` for non-dev environments).

### 2. Start the Stack
```bash
make up        # or: make demo
```
This builds and starts:
- **PostgreSQL 16 (`pgvector`)** on `localhost:5433`
- **FastAPI Backend** on `http://localhost:8000` (automatically runs `alembic upgrade head` and `scripts/seed.py`)
- **React Frontend (Nginx)** on `http://localhost:5173`
- **Langfuse Observability** on `http://localhost:3001`

Useful lifecycle commands:
```bash
make logs      # Tail container logs
make down      # Stop and remove containers
```

### 3. Access the Application
- **Web UI**: `http://localhost:5173`
- **Interactive API Docs (Swagger)**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/health`
- **Langfuse Traces**: `http://localhost:3001`

### Seeded Demo Credentials
| Organization | Role | Email | Password |
| :--- | :--- | :--- | :--- |
| Acme India Pvt Ltd (Org 1) | Admin | `admin@invoiceflow.in` | `admin123` |
| Acme India Pvt Ltd (Org 1) | Accountant | `accountant@invoiceflow.in` | `accountant123` |
| Acme India Pvt Ltd (Org 1) | Viewer | `viewer@invoiceflow.in` | `viewer123` |
| Bharat Retail LLP (Org 2) | Accountant | `accountant@bharatretail.in` | `bharat123` |

---

## Local Development Setup

For active backend/frontend development outside Docker, you need PostgreSQL 16 with `pgvector`. You can spin up only the database via Docker (`docker compose up -d db`, exposed on `localhost:5433`) and point `DATABASE_URL` to it in `.env`.

### Backend
```bash
cd backend
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python scripts/seed.py
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev      # Vite dev server
npm run build    # TypeScript check (tsc) + production bundle
```

---

## Configuration & Environment Variables

All runtime configuration is managed via Pydantic `Settings` in [`backend/app/core/config.py`](backend/app/core/config.py) and documented in [`.env.example`](.env.example).

| Group | Variables | Notes / Defaults |
| :--- | :--- | :--- |
| **Database** | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `DATABASE_URL` | Defaults to `pgvector/pgvector:pg16` |
| **Security** | `JWT_SECRET_KEY`, `JWT_EXPIRE_MINUTES`, `FIELD_ENCRYPTION_KEY`, `RATE_LIMIT_PER_MINUTE`, `MAX_UPLOAD_SIZE_BYTES`, `CORS_ORIGINS` | `JWT_EXPIRE_MINUTES=1440`, `RATE_LIMIT_PER_MINUTE=120`, max upload `20 MB`; Fernet key derives from `JWT_SECRET_KEY` if unset |
| **LLM Routing** | `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL_FAST`, `LLM_MODEL_STRONG`, `LLM_ESCALATION_THRESHOLD`, `OLLAMA_BASE_URL`, `USD_TO_INR_RATE` | `LLM_PROVIDER=gemini`, `LLM_MODEL_FAST=gemini-3.5-flash-lite`, `LLM_MODEL_STRONG=gemini-3.5-flash`, escalation `< 0.80` |
| **Decision Thresholds** | `DEFAULT_CONFIDENCE_THRESHOLD`, `DEFAULT_ANOMALY_THRESHOLD`, `DEFAULT_MAX_AUTO_APPROVE_PAISE`, `DEFAULT_PO_TOLERANCE_PCT`, `MANUAL_INVOICE_COST_PAISE` | Confidence `0.85`, Anomaly `0.65`, Auto-approve cap `10000000` paise (`₹1,00,000.00`), PO tolerance `5.0%` |
| **Integrations** | `IMAP_*`, `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REDIRECT_URI`, `TALLY_HTTP_URL`, `WHATSAPP_*`, `RAZORPAY_*` | Optional; `MockTally` XML export works out-of-the-box |
| **Auth & Alerts** | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SLACK_WEBHOOK_URL`, `SMTP_*` | Optional Google Sign-In and Slack/SMTP notifications |
| **Observability** | `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | Defaults to `http://langfuse:3000` inside Compose |

---

## API Surface

All business endpoints are mounted under `/api` (see [`backend/app/main.py`](backend/app/main.py)):

| Prefix / Route | Purpose |
| :--- | :--- |
| `GET /health` | Service liveness probe |
| `GET /api/audit-logs/verify` | Verifies SHA-256 hash-chain integrity across all `audit_logs` (`OWNER`/`ADMIN`) |
| `/api/auth` | Email/password signup, login, logout, Google OAuth2 config & callback, `/me` |
| `/api/invoices` | Single & ZIP upload, list/detail, file download, approve/reject/patch/retry, AI summary |
| `/api/vendors` | Vendor CRUD, GSTIN, MSME status, bank details, and risk score |
| `/api/purchase-orders`, `/api/goods-receipts` | 3-way matching procurement records |
| `/api/compliance` | GSTR-2B JSON upload and reconciliation view |
| `/api/payments` | Pending payables, NEFT CSV batch, and UPI batch generation |
| `/api/exports` | Tally XML export status and file download |
| `/api/integrations` | Zoho Books OAuth2 flow, Tally HTTP connectivity test, reconciliation trigger |
| `/api/analytics` | Dashboard KPIs, 8-week cash-flow forecast, LLM cost telemetry, active-learning metrics |
| `/api/copilot` | Natural-language org-scoped AP & spend Q&A (`/ask`) |
| `/api/workflows` | Approval slab configuration and SLA alerts |
| `/api/reports`, `/api/billing`, `/api/settings`, `/api/admin`, `/api/channels` | Report exports, GST subscription plans, org settings, user/org admin & activity audit, IMAP/WhatsApp webhooks |

---

## Quality Gates, Testing & Evaluation

Run all quality checks via the [`Makefile`](Makefile):

```bash
make test       # Run pytest suite across backend/tests/
make lint       # Run Ruff linter (E, F, I, W, UP, B) on app, tests, scripts
make typecheck  # Run Mypy with strict untyped-defs & pydantic plugin on backend/app
make generate   # Generate synthetic Indian GST PDF dataset
make eval       # Run pipeline evaluation with >= 92.0% accuracy gate (--offline mode)
```

### Pre-Commit Hooks
[`.pre-commit-config.yaml`](.pre-commit-config.yaml) enforces `ruff` (`--fix`), `ruff-format`, and `mypy` before commits.

### Evaluation Benchmark
The repository includes a synthetic Indian GST invoice benchmark (`backend/scripts/generate_synthetic_invoices.py` + `backend/scripts/evaluate_pipeline.py`) covering clean invoices alongside adversarial edge cases (arithmetic mismatches, invalid Mod-36 GSTIN checksums, exact duplicates, statistical outliers, and embedded prompt-injection payloads):
- **Offline CI Gate (`make eval`)**: Uses `PdfTextEvaluationExtractor` (`--offline --min-accuracy 92.0`) to deterministically validate extraction, validation, anomaly, and decision routing without external API calls.
- **Live LLM Integration**: Marked with `@pytest.mark.integration` in `backend/tests/test_integration_llm.py` for testing against real provider keys in `.env`.

---

## Infrastructure & Deployment

- **Containers**: Production multi-stage / slim Dockerfiles in [`backend/Dockerfile`](backend/Dockerfile) and [`frontend/Dockerfile`](frontend/Dockerfile) (served via [`frontend/nginx.conf`](frontend/nginx.conf)).
- **Terraform (AWS)**: [`infra/terraform/main.tf`](infra/terraform/main.tf) defines the baseline AWS topology in `ap-south-1` (Mumbai):
  - S3 bucket for invoice artifacts (`aws_s3_bucket.invoice_artifacts`)
  - ECS cluster (`aws_ecs_cluster.main`)
  - RDS PostgreSQL 16.3 instance (`aws_db_instance.postgres`)

---

## Architecture Deep Dives & Verification

- **Architecture Specifications ([`architecture/`](architecture/README.md))**:
  - [`01-system-context-and-deployment.md`](architecture/01-system-context-and-deployment.md) — System context, Docker Compose, Nginx, Terraform & Langfuse
  - [`02-agentic-pipeline-langgraph.md`](architecture/02-agentic-pipeline-langgraph.md) — 6-node LangGraph `StateGraph`, LLM routing & `pgvector` vendor memory
  - [`03-data-model-and-multitenancy.md`](architecture/03-data-model-and-multitenancy.md) — PostgreSQL + `pgvector` ER schema, paise precision & multi-tenancy
  - [`04-security-and-auditability.md`](architecture/04-security-and-auditability.md) — File guard, injection guard, Fernet encryption, RBAC & SHA-256 audit chain
  - [`05-gst-compliance-and-ml-engine.md`](architecture/05-gst-compliance-and-ml-engine.md) — GST/TDS/ITC/MSME rules, `IsolationForest` & cash-flow forecasting
  - [`06-integrations-and-frontend.md`](architecture/06-integrations-and-frontend.md) — IMAP/WhatsApp, Tally/Zoho connectors, payments, Copilot & React SPA
- **Live Browser Verification**: End-to-end verification across all 7 milestones is documented in [`docs/live-test-report.md`](docs/live-test-report.md) with screenshots in `docs/screenshots/`.
