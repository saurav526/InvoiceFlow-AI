"""DB-backed Invoice Chat Copilot (real LLM routing + text-to-SQL, read-only, tenant-scoped)."""

import json
import re
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.services.llm import get_llm_provider

router = APIRouter(prefix="/copilot", tags=["copilot"])

FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|ATTACH|PRAGMA|EXEC|REPLACE)\b",
    re.IGNORECASE,
)

SCHEMA_DESCRIPTION = """
Tables available (ALL queries MUST filter by organization_id = :org_id):
1. invoices (id, organization_id, vendor_name, vendor_gstin, buyer_gstin, invoice_number,
   invoice_date, due_date, status, currency, subtotal_paise, cgst_paise, sgst_paise,
   igst_paise, total_paise, inr_total_paise, tds_section, tds_amount_paise,
   net_payable_paise, gstr2b_status, itc_at_risk_paise, anomaly_score)
2. vendors (id, organization_id, name, gstin, category, is_msme, risk_score,
   early_pay_discount_pct)
3. purchase_orders (id, organization_id, po_number, vendor_id, total_amount_paise,
   status, created_at)
4. goods_receipts (id, organization_id, grn_number, po_id, received_amount_paise,
   received_date)
5. gstr2b_records (id, organization_id, supplier_gstin, invoice_number, invoice_date,
   taxable_value_paise, tax_amount_paise, total_paise, return_period)
6. approval_slabs (id, organization_id, name, min_amount_paise, max_amount_paise,
   required_role, sla_hours)
7. audit_logs (id, organization_id, invoice_id, node_name, status, latency_ms,
   token_count, cost_inr, created_at)
Note: All money columns ending in _paise are integers in paise (divide by 100.0 for INR ₹).
"""

APP_FEATURES_SUMMARY = (
    "InvoiceFlow AI features: PDF/image/ZIP GST invoice upload & AI extraction, "
    "deterministic GSTIN/HSN/arithmetic/duplicate validation, vendor anomaly detection, "
    "3-way PO+GRN+Invoice matching, GSTR-2B reconciliation & ITC-at-risk tracking, "
    "TDS section/amount calculation, MSME 45-day deadline alerts (Sec 43B(h)), "
    "bank-detail fraud alerts, cash-flow payables forecasting, multi-level ₹ approval slabs, "
    "NEFT/RTGS/UPI payment batch generation, Tally XML / Zoho Books export, "
    "Excel/PDF reports, and this tenant-scoped SQL Chat Copilot."
)


class ChatTurn(BaseModel):
    """Single previous turn in the user's Copilot conversation."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class CopilotRequest(BaseModel):
    """Natural-language question about the organization's invoices."""

    question: str = Field(..., min_length=1, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


def _format_history(history: list[ChatTurn]) -> str:
    """Format recent conversation turns for LLM context."""
    if not history:
        return "None (start of conversation)."
    recent = history[-10:]
    lines = [
        f"{'User' if t.role == 'user' else 'Copilot'}: {t.content[:600]}"
        for t in recent
    ]
    return "\n".join(lines)


def _parse_route_json(raw: str) -> dict[str, str]:
    """Parse JSON routing decision from LLM output, handling markdown fences."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(
            r"^```(?:json)?\s*|\s*```$",
            "",
            cleaned,
            flags=re.IGNORECASE | re.DOTALL,
        ).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return {
                "mode": str(parsed.get("mode", "")).strip().lower(),
                "sql": str(parsed.get("sql", "") or "").strip(),
                "reply": str(parsed.get("reply", "") or "").strip(),
            }
    except json.JSONDecodeError:
        pass
    if cleaned.upper().startswith("SELECT"):
        return {"mode": "sql", "sql": cleaned, "reply": ""}
    return {"mode": "assistant", "sql": "", "reply": cleaned}


def validate_readonly_tenant_sql(sql: str) -> str:
    """Ensure generated SQL is strictly a read-only SELECT containing :org_id."""
    cleaned = sql.strip().strip("`")
    if cleaned.lower().startswith("sql"):
        cleaned = cleaned[3:].strip()
    cleaned = cleaned.rstrip(";")
    if not cleaned.upper().startswith("SELECT"):
        raise ValueError("Copilot only permits SELECT queries.")
    if ";" in cleaned:
        raise ValueError("Multiple SQL statements are not permitted.")
    if FORBIDDEN_SQL.search(cleaned):
        raise ValueError("Mutating SQL keywords are forbidden.")
    if ":org_id" not in cleaned:
        raise ValueError("Query must include organization_id = :org_id tenant filter.")
    return cleaned


@router.post("/ask")
def ask_copilot(
    payload: CopilotRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Route prompt via real LLM with conversation memory."""
    llm = get_llm_provider()
    history_text = _format_history(payload.history)
    route_prompt = (
        "You are InvoiceFlow AI Copilot. Your ONLY domain is Indian business finance, GST, "
        "invoices, vendors, purchase orders, GRNs, GSTR-2B/ITC, TDS, MSME 45-day rules, "
        "payments, accounting, and InvoiceFlow AI features.\n"
        f"{APP_FEATURES_SUMMARY}\n"
        f"{SCHEMA_DESCRIPTION}\n"
        f"Conversation history (use this to resolve follow-ups like 'that vendor', "
        f"'previous question', or 'their GSTIN'):\n{history_text}\n\n"
        "Classify the user's latest message into ONE of three modes and respond ONLY as valid "
        'JSON with keys {"mode": "...", "sql": "...", "reply": "..."} (no markdown fences):\n'
        '1. mode="sql": The user asks a data/analytics/status question about their invoices, '
        "vendors, POs, GRNs, GSTR-2B, TDS, payments, approval slabs, or audit logs. Put ONE "
        "read-only SQL SELECT query in `sql` (use LIKE, never ILIKE; MUST include "
        "`organization_id = :org_id` in WHERE) and leave `reply` empty.\n"
        '2. mode="assistant": The user greets you, refers to the conversation itself, or asks '
        "about InvoiceFlow AI features, workflows, or how-to. Leave `sql` empty and write a "
        "helpful, natural, non-canned `reply` directly addressing their prompt.\n"
        '3. mode="out_of_scope": The user asks about anything outside finance, invoices, GST, '
        "accounting, or InvoiceFlow AI features (e.g., general trivia, weather, sports, "
        "coding, entertainment, personal advice). Leave `sql` empty and write a polite "
        "`reply` clearly stating your limitation: that you can only assist with finance, "
        "GST, invoices, vendors, payments, and InvoiceFlow AI features.\n"
        f"Latest user prompt: {payload.question}"
    )
    route_res = llm.generate_text(route_prompt, max_output_tokens=512, fast=True)
    routed = _parse_route_json(route_res.data)

    if routed["mode"] != "sql":
        reply = routed["reply"]
        if not reply:
            reply_res = llm.generate_text(
                "You are InvoiceFlow AI Copilot, strictly limited to finance, GST, invoices, "
                f"vendors, payments, and InvoiceFlow AI features ({APP_FEATURES_SUMMARY}).\n"
                f"Conversation history:\n{history_text}\n"
                "Respond directly to this user prompt (or politely explain your limitation "
                f"if out of scope): {payload.question}",
                max_output_tokens=512,
                fast=True,
            )
            reply = reply_res.data
            total_cost = round(route_res.cost_inr + reply_res.cost_inr, 4)
        else:
            total_cost = round(route_res.cost_inr, 4)
        return {
            "answer": reply,
            "sql": "",
            "rows": [],
            "cost_inr": total_cost,
        }

    try:
        safe_sql = validate_readonly_tenant_sql(routed["sql"])
        if db.bind is not None and db.bind.dialect.name == "sqlite":
            safe_sql = re.sub(r"\bILIKE\b", "LIKE", safe_sql, flags=re.IGNORECASE)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Unsafe SQL rejected: {exc}") from exc

    try:
        result = db.execute(text(safe_sql), {"org_id": current_user.organization_id})
        columns = list(result.keys())
        rows = [dict(zip(columns, r, strict=False)) for r in result.fetchmany(50)]
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Query execution error: {exc}") from exc

    if not rows:
        return {
            "answer": "No matching records were found in your organization's database for that question.",
            "sql": safe_sql,
            "rows": [],
            "cost_inr": round(route_res.cost_inr, 4),
        }

    answer_prompt = (
        "Answer the user's exact question concisely using ONLY these database rows and "
        "conversation history. Convert any _paise amounts to Indian Rupees "
        "(₹, divide by 100, Indian comma grouping).\n"
        f"Conversation history:\n{history_text}\n"
        f"Question: {payload.question}\n"
        f"SQL: {safe_sql}\n"
        f"Rows: {json.dumps(rows[:25], default=str)}"
    )
    ans_res = llm.generate_text(answer_prompt, max_output_tokens=512, fast=True)

    return {
        "answer": ans_res.data,
        "sql": safe_sql,
        "rows": rows,
        "cost_inr": round(route_res.cost_inr + ans_res.cost_inr, 4),
    }
