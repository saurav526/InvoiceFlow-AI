# 05 — India GST Compliance & ML Engine Architecture

## 1. Deterministic GST & Procurement Validation (`backend/app/agents/validation.py`)

Node 3 (`validation`) runs deterministic checks with zero LLM involvement:
- **GSTIN Validation (`validate_gstin`)**:
  - 15-character regex: `^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$`
  - Valid Indian state code (`01`–`38`, `97`, `99`)
  - Base-36 (`0–9A–Z`) Mod-36 check digit verification (`compute_gstin_check_digit`)
- **Tax & Arithmetic Integrity**:
  - HSN/SAC format (`4`, `6`, or `8` digits) and valid GST slab rates (`0, 3, 5, 12, 18, 28%`)
  - 64-character hex e-Invoice IRN validation (`IRN_REGEX`)
  - Paise-exact line-item sum, `CGST + SGST` (intra-state) vs. `IGST` (inter-state), `Cess`, `TCS`, `Round Off`, and `Grand Total` reconciliation
- **Duplicate Detection**: File SHA-256 hash and `(vendor_gstin, invoice_number)` uniqueness checks.
- **3-Way PO/GRN Matching**: Matches invoice quantities and totals against `PurchaseOrder` and `GoodsReceipt` within `default_po_tolerance_pct` (`5.0%`).

## 2. Statutory Compliance Engine (`backend/app/services/compliance.py`)

| Check | Rule / Logic | Output |
| :--- | :--- | :--- |
| **Section 17(5) Blocked ITC** | Scans line-item descriptions and HSN/SAC prefixes (`8703`, `9963`, `9954`) for catering, passenger motor vehicles, club/fitness, works contract, and personal gifts | `Eligible` or `Blocked credit` reason |
| **TDS Deduction** | Classifies vendor/line items into `194I` (Rent, 10%, > ₹2.4L), `194J` (Professional/SaaS, 10%, > ₹30k), `194C` (Contract/Freight, 2%, > ₹30k), or `194Q` (Goods > ₹50L, 0.1%) | TDS section, rate, and net payable in paise |
| **MSME 43B(h) Tracking** | Flags micro/small supplier invoices approaching the statutory 45-day payment deadline | Deadline alert & priority flag |
| **Bank Fraud & Risk** | `check_bank_detail_change` flags altered account/IFSC/UPI vs. vendor master; `compute_vendor_risk_score` aggregates historical flags | Risk score & review trigger |
| **GSTR-2B Reconciliation** | Matches uploaded GSTR-2B JSON (`GSTR2BRecord`) against booked invoices (`/api/compliance/gstr2b`) | Matched vs. missing ITC-at-risk |

## 3. Machine Learning & Forecasting (`backend/app/ml/`)

### Vendor Amount Anomaly Detection (`anomaly_detector.py`)
`detect_amount_anomaly(amount, history_amounts)` normalizes an anomaly score in `[0.0, 1.0]`:
- **Cold Start (`n == 0`)**: Returns baseline score `0.15`.
- **Small History (`n < 10`)**: Computes Z-score against vendor historical mean/std.
- **Established History (`n >= 10`)**: Fits `scikit-learn` `IsolationForest` on vendor invoice amounts to detect statistical outliers (e.g., 12x amount spikes).

### Cash-Flow Forecasting (`forecaster.py`)
`build_cash_flow_forecast(db, organization_id, weeks=8, weekly_budget_limit=200000.0)` aggregates `approved`, `review_required`, and `exported` payables by due-date week, flags budget crunch weeks, and generates payment timing recommendations.
