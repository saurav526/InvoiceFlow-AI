# 04 — Security, Guardrails & Auditability Architecture

## 1. Defense-in-Depth Layers

```mermaid
flowchart LR
    REQ[Incoming Request / File] --> RL[RateLimitMiddleware\n120 req/min]
    RL --> SH[SecurityHeadersMiddleware]
    SH --> AUTH[JWT HS256 / Google OAuth2\n+ RBAC]
    AUTH --> FG[File Guard\nMIME + Magic Bytes + EICAR/ELF]
    FG --> IG[Prompt-Injection Guard\nRegex Scan + Redaction]
    IG --> ENC[Fernet Encryption\nAES-128-CBC + HMAC-SHA256]
    ENC --> AL[SHA-256 Hash-Chained\naudit_logs]
```

## 2. File Upload Guard (`backend/app/security/file_guard.py`)

Before any uploaded invoice is persisted or sent to an LLM, `validate_uploaded_file` enforces:
1. **Non-empty & Size Limit**: Rejects empty payloads and files exceeding `max_upload_size_bytes` (20 MB).
2. **MIME Allowlist & Magic-Byte Verification**: Validates file headers against declared MIME type:
   - `application/pdf` → `%PDF-`
   - `image/png` → `\x89PNG\r\n\x1a\n`
   - `image/jpeg` / `image/jpg` → `\xff\xd8\xff`
3. **Malware Hook (`scan_for_malware`)**: Rejects `EICAR` test signatures and executable binaries (`MZ` PE headers, `\x7fELF` ELF headers).

## 3. Prompt-Injection Defense (`backend/app/security/injection_guard.py`)

Untrusted invoice text (such as hidden text in PDFs) is treated strictly as data:
- **`detect_prompt_injection`**: Scans extracted strings against `INJECTION_PATTERNS` (e.g., `ignore all previous instructions`, `disregard system instructions`, `system prompt`, `jailbreak`, `force auto-approve`, `set anomaly_score = ...`, `override validation/threshold/decision`, `<script>`).
  - Any match flags the invoice in `validation` and forces routing to `review_required` with a security alert.
- **`sanitize_untrusted_text`**: Replaces matched directives with `[REDACTED_DIRECTIVE]` and truncates to 1,000 characters before embedding invoice text in downstream LLM prompts (e.g., the Anomaly Agent).

## 4. Cryptography, Middleware & RBAC

- **Field-Level Encryption (`backend/app/security/encryption.py`)**: Uses `cryptography.fernet.Fernet` (AES-128-CBC + HMAC-SHA256) via `encrypt_field` / `decrypt_field` for sensitive fields (such as integration tokens/credentials), keyed by `FIELD_ENCRYPTION_KEY` (or a SHA-256-derived key from `JWT_SECRET_KEY`).
- **HTTP Middleware (`backend/app/main.py`)**:
  - `SecurityHeadersMiddleware` (`app/security/headers.py`)
  - `RateLimitMiddleware` (`app/security/rate_limit.py`, default `120` requests/minute)
  - Strict `CORSMiddleware` configured via `CORS_ORIGINS`
- **Role-Based Access Control (`UserRole`)**: `OWNER`, `ADMIN`, `ACCOUNTANT`, and `VIEWER`. `VIEWER` users are blocked from mutating operations (approve, reject, edit, audit verification).

## 5. Immutable Hash-Chained Audit Log (`backend/app/services/audit.py`)

Every LangGraph node execution calls `record_audit_log`:
- Starts from `GENESIS_HASH` (`"0" * 64`).
- Computes `entry_hash = SHA-256(json({prev_hash, invoice_id, node_name, outputs, status}, sort_keys=True))`.
- Links each row via `prev_hash` → `entry_hash`.
- `GET /api/audit-logs/verify` (restricted to `OWNER` / `ADMIN`) replays the chain via `verify_audit_chain(db)` to detect any tampering or deleted rows.
