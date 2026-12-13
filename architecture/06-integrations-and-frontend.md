# 06 — Integrations, Channels & Frontend Architecture

## 1. Multi-Channel Ingestion (`backend/app/api/channels.py`)

Beyond direct web uploads (`POST /api/invoices/upload` and `POST /api/invoices/upload-zip`), InvoiceFlow AI supports automated channel ingestion:
- **IMAP Email Polling (`POST /api/channels/imap/poll`)**: Polls configured mailboxes (`IMAP_HOST`, `IMAP_PORT`, `IMAP_USER`) for PDF/image invoice attachments and enqueues them into the LangGraph pipeline.
- **WhatsApp Business Webhook (`GET/POST /api/webhooks/whatsapp`)**: Verifies webhook challenge (`WHATSAPP_VERIFY_TOKEN`) and ingests media payloads via `WHATSAPP_API_TOKEN` / `WHATSAPP_PHONE_NUMBER_ID`.

## 2. ERP Export Connectors (`backend/app/connectors/`)

All ERP exporters implement the abstract connector interface in `backend/app/connectors/base.py`:
- **`MockTally` (`mock_tally.py`)**: Generates TallyPrime-compatible XML purchase vouchers locally under `EXPORT_DIR` (`/api/exports/{invoice_id}/download`).
- **`TallyHTTP` (`tally_http.py`)**: Posts XML vouchers directly to a running TallyPrime XML/HTTP server (`TALLY_HTTP_URL`), testable via `POST /api/integrations/tally/test`.
- **`ZohoBooks` (`zoho_books.py`)**: OAuth2-authenticated integration (`/api/integrations/zoho/authorize`, `/api/integrations/zoho/callback`) for syncing approved bills.

## 3. Payments, Billing & AI Copilot

- **Payments (`backend/app/api/payments.py`)**: Lists pending approved payables (`GET /api/payments/pending`) and generates bank-ready **NEFT CSV** (`POST /api/payments/batch/csv`) and **UPI** (`POST /api/payments/batch/upi`) payment batches.
- **AI Copilot (`backend/app/api/copilot.py`)**: `POST /api/copilot/ask` answers natural-language AP and vendor spend questions strictly scoped to the caller's `organization_id`, reporting token/INR cost telemetry.
- **GST SaaS Billing (`backend/app/api/billing.py`)**: Manages Starter, Growth, and Business plans with 18% GST calculation and usage tracking.

## 4. Frontend SPA (`frontend/src/`)

Built with **React 18**, **TypeScript**, **Vite**, **Tailwind CSS**, **Recharts**, and **Lucide Icons**.

### Route Map (`frontend/src/App.tsx`)
All application routes are wrapped in `ProtectedRoute` (`AuthContext`) and `Layout` (featuring persisted Dark Mode and `Ctrl+K` Command Palette):

| Route | Page Component | Key Capabilities |
| :--- | :--- | :--- |
| `/login` | `LoginPage` | Email/password sign-in, sign-up, Google Sign-In UI |
| `/` | `DashboardPage` | KPI cards, cash-flow forecast charts, cost telemetry |
| `/invoices` | `InvoicesPage` | Single/ZIP upload, status filters, invoice table |
| `/invoices/:id` | `InvoiceDetailPage` | Document preview, GST/TDS/ITC breakdown, audit trace |
| `/review-queue` | `ReviewQueuePage` | Human-in-the-loop review with `J/K/A/R/E` keyboard shortcuts |
| `/vendors` | `VendorsPage` | Vendor master, MSME flags, risk scores |
| `/purchase-orders` | `PurchaseOrdersPage` | PO & GRN management for 3-way matching |
| `/gstr2b` | `GSTR2BPage` | GSTR-2B JSON upload & ITC reconciliation |
| `/payments` | `PaymentsPage` | NEFT CSV & UPI batch generation |
| `/reports` | `ReportsPage` | CSV/PDF financial & compliance exports |
| `/copilot` | `CopilotPage` | Natural-language spend & invoice assistant |
| `/settings` | `SettingsPage` | Confidence/anomaly thresholds, ERP & billing settings |
| `/admin` | `AdminPage` | Org/user management & `UserActivityLog` audit trail |
