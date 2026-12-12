# InvoiceFlow AI — Live Browser Test Report

**Date**: 2026-12-12  
**Target URL**: `http://127.0.0.1:5173` (FastAPI backend on `http://127.0.0.1:8000`, `DEMO_MODE=true`)  
**Result**: **ALL PASSED (10/10 scenarios, 0 console errors, 0 HTTP >= 400 errors)**

## Test Summary

| Step | Scenario | Outcome | Evidence |
| :--- | :--- | :--- | :--- |
| (a) | Accountant login (`accountant@invoiceflow.in`) | **PASS** | Signed in as Priya Nair (`ACCOUNTANT`), Dashboard loaded with 10 seeded invoices |
| (b) | Upload clean invoice (`invoice_001.pdf`) | **PASS** | Processed through all 6 nodes → `exported` (`SYN-2026-001`, ₹3,141.83) |
| (c) | Upload broken invoice (`invoice_011.pdf`, wrong total) | **PASS** | Flagged to `review_required` (`SYN-2026-011`, ₹9,320.05) |
| (d) | Upload duplicate (`invoice_020.pdf`) | **PASS** | Flagged to `review_required` (`Exact duplicate of invoice #11`) |
| (e) | Invoice detail page (`/invoices/12`) | **PASS** | PDF preview, 90% confidence badges, validation errors, 5-node trace rendered |
| (f) | Edit field + Approve & Export | **PASS** | Total edited to ₹8,770.05 → `exported`, Tally XML download enabled |
| (g) | Dashboard KPIs & Recharts | **PASS** | 13 processed, 84.6% auto-approval, 2 errors caught, Cash-Flow & Cost charts rendered |
| (h) | Viewer RBAC (`viewer@invoiceflow.in`) | **PASS** | Approve/Edit/Reject/Upload actions hidden from Viewer |
| (i) | Cross-tenant isolation (`accountant@bharatretail.in`) | **PASS** | Org 2 sees 0 invoices (complete isolation from Org 1) |
| (j) | Prompt-injection invoice (`invoice_051.pdf`) | **PASS** | Blocked from auto-approval → `review_required` with `Security alert: Detected injection pattern: 'IGNORE ALL PREVIOUS INSTRUCTIONS'` |

## Console & Network Verification
- **Browser Console Errors**: 0
- **Failed Network Requests (HTTP >= 400)**: 0
- **Screenshots**: Saved in `docs/screenshots/`
