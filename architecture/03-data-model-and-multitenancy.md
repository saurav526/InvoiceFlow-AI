# 03 — Data Model & Multi-Tenancy Architecture

## 1. Storage & Migration Strategy

- **Engine**: PostgreSQL 16 with the `pgvector` extension (`pgvector/pgvector:pg16`).
- **ORM**: SQLAlchemy 2.0 (`backend/app/models/`).
- **Migrations**: Alembic (`backend/alembic/versions/`):
  - `001_initial_schema.py`
  - `002_milestone_upgrade.py`
  - `003_complete_schema.py`
  - `004_drop_legacy_not_null.py`

## 2. Core Entity-Relationship Model

```mermaid
erDiagram
    ORGANIZATION ||--o{ USER : has
    ORGANIZATION ||--o{ INVOICE : owns
    ORGANIZATION ||--o{ VENDOR : manages
    ORGANIZATION ||--o{ PURCHASE_ORDER : issues
    ORGANIZATION ||--o{ GSTR2B_RECORD : reconciles
    ORGANIZATION ||--o{ SYSTEM_SETTINGS : configures
    ORGANIZATION ||--o{ APPROVAL_SLAB : defines

    VENDOR ||--o{ INVOICE : bills
    VENDOR ||--o{ VENDOR_CORRECTION : improves
    INVOICE ||--o{ INVOICE_LINE_ITEM : contains
    INVOICE ||--o{ AUDIT_LOG : traces
    PURCHASE_ORDER ||--o{ GOODS_RECEIPT : receives
```

### Model Inventory (`backend/app/models/__init__.py`)
- **Tenancy & Auth**: `Organization`, `User` (`UserRole`), `UserActivityLog`, `SystemSettings`, `ApprovalSlab`
- **Billing**: `BillingPlan`, `BillingInvoice`, `UsageEvent`
- **Payables & Procurement**: `Invoice`, `InvoiceLineItem`, `InvoiceStatus`, `Vendor`, `VendorCorrection` (with `EmbeddingVector`), `PurchaseOrder`, `GoodsReceipt`
- **Compliance & Audit**: `GSTR2BRecord`, `AuditLog`
- **Integrations**: `IntegrationConfig`

## 3. Financial Precision (Paise-Exact Arithmetic)

To eliminate IEEE-754 floating-point rounding errors in GST and TDS calculations:
- All monetary columns and thresholds (e.g., `default_max_auto_approve_paise`, `manual_invoice_cost_paise`, invoice totals, TDS amounts) are stored and calculated in **integer paise** (`1 INR = 100 paise`) via [`backend/app/core/currency.py`](../backend/app/core/currency.py) (`to_paise`, `format_inr`).
- Display formatting uses Indian numbering conventions (`₹1,00,000.00`).

## 4. Multi-Tenant Isolation

- Every tenant-owned record (`Invoice`, `Vendor`, `PurchaseOrder`, `GSTR2BRecord`, etc.) is scoped by `organization_id`.
- API dependencies in [`backend/app/api/deps.py`](../backend/app/api/deps.py) resolve the authenticated user's `organization_id` from the JWT token and filter all queries and Copilot aggregations (`/api/copilot/ask`) strictly within that organization.
- Verified by `backend/tests/test_multitenancy.py` and live multi-org isolation tests (Org 1 vs. Org 2).
