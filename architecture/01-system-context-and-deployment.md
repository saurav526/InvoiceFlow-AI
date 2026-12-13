# 01 — System Context & Deployment Architecture

## 1. System Context

InvoiceFlow AI sits between external invoice submission channels, accounting/ERP systems, and human finance reviewers.

```mermaid
flowchart TB
    subgraph External["External Channels & Systems"]
        UI[Finance / Admin User\nBrowser SPA]
        IMAP[Vendor Email\nIMAP Mailbox]
        WA[WhatsApp Business\nWebhook]
        LLM[Vision & Text LLMs\nGemini / OpenAI / Anthropic / Ollama]
        ERP[TallyPrime HTTP / Zoho Books OAuth2]
    end

    subgraph Platform["InvoiceFlow AI Platform"]
        NGX[Nginx Reverse Proxy\n:5173 -> :80]
        API[FastAPI Application\n:8000]
        LG[6-Node LangGraph Pipeline]
        DB[(PostgreSQL 16 + pgvector\n:5433 -> :5432)]
        LF[Self-Hosted Langfuse\n:3001 -> :3000]
    end

    UI --> NGX
    NGX -->|"/api/* (25MB max)"| API
    IMAP --> API
    WA --> API
    API --> LG
    LG --> LLM
    LG --> ERP
    API --> DB
    LG --> DB
    LG -.-> LF
```

## 2. Docker Compose Topology

Defined in [`docker-compose.yml`](../docker-compose.yml), the local/staging stack runs four coordinated services:

| Service | Image / Build | Host Port → Container Port | Persistent Volumes / Dependencies |
| :--- | :--- | :--- | :--- |
| `db` | `pgvector/pgvector:pg16` | `5433:5432` | `pgdata:/var/lib/postgresql/data`; healthcheck via `pg_isready` |
| `api` | `./backend/Dockerfile` (`python:3.11-slim`) | `8000:8000` | `uploads_data:/app/uploads`, `exports_data:/app/exports`; depends on healthy `db` |
| `frontend` | `./frontend/Dockerfile` (Nginx) | `5173:80` | Depends on `api` |
| `langfuse` | `langfuse/langfuse:2` | `3001:3000` | Shares `db` (`postgresql://...`); depends on healthy `db` |

### Startup Sequence (`backend/Dockerfile`)
On container boot, the API service executes:
```sh
alembic upgrade head && python scripts/seed.py && uvicorn app.main:app --host 0.0.0.0 --port 8000
```
This guarantees schema migrations (`001`–`004`) and multi-tenant seed data are applied before accepting HTTP traffic.

### Nginx Reverse Proxy (`frontend/nginx.conf`)
- Serves the built React SPA from `/usr/share/nginx/html` with `try_files $uri $uri/ /index.html`.
- Proxies `/api/` to `http://api:8000/api/` with `client_max_body_size 25M` (accommodating the backend's 20 MB `max_upload_size_bytes` limit plus multipart overhead).

## 3. AWS Terraform Baseline

[`infra/terraform/main.tf`](../infra/terraform/main.tf) defines the foundational AWS infrastructure in `ap-south-1` (Mumbai):
- **Object Storage**: `aws_s3_bucket.invoice_artifacts` (`invoiceflow-ai-${var.environment}-invoices`) for uploaded invoice files and exported vouchers.
- **Compute**: `aws_ecs_cluster.main` (`invoiceflow-${var.environment}`) for containerized FastAPI and frontend services.
- **Database**: `aws_db_instance.postgres` (PostgreSQL `16.3`, `db.t4g.micro`, 20 GB allocated storage, managed master password).

## 4. Observability

- **Health Probe**: `GET /health` returns `{"status": "ok", "service": "InvoiceFlow AI"}`.
- **Langfuse Tracing**: `emit_langfuse_trace` in [`backend/app/core/langfuse_tracer.py`](../backend/app/core/langfuse_tracer.py) records pipeline completion status and anomaly metadata to `LANGFUSE_HOST`.
- **Audit Telemetry**: Per-node `latency_ms`, `token_count`, `cost_usd`, `cost_inr`, and `model_name` are persisted in `audit_logs` and surfaced via `/api/analytics/costs`.
