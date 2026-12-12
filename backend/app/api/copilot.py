"""DB-backed Invoice Chat Copilot (real LLM text-to-SQL, read-only, tenant-scoped)."""

import json
import re
from typing import Any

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
1. invoices (id, organization_id, vendor_name, vendor_gstin, invoice_number, invoice_date, due_date,
   status, currency, subtotal_paise, cgst_paise, sgst_paise, igst_paise, total_paise,
   tds_section, tds_amount_paise, net_payable_paise, gstr2b_status, itc_at_risk_paise, anomaly_score)
2. vendors (id, organization_id, name, gstin, category, is_msme, risk_score, early_pay_discount_pct)
Note: All money columns ending in _paise are integers in paise (divide by 100.0 for INR ₹).
"""


class CopilotRequest(BaseModel):
    """Natural-language question about the organization's invoices."""

    question: str = Field(..., min_length=3, max_length=500)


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
    """Translate question to read-only tenant-scoped SQL via real LLM, run it, and explain in ₹."""
    llm = get_llm_provider()
    sql_prompt = (
        f"Convert this question into ONE read-only SQL SELECT query.\n"
        f"{SCHEMA_DESCRIPTION}\n"
        f"Rules: Return ONLY the raw SQL SELECT statement. No markdown fences. "
        f"Use LIKE (never ILIKE). Always include `organization_id = :org_id` in the WHERE clause.\n"
        f"Question: {payload.question}"
    )
    sql_res = llm.generate_text(sql_prompt)
    try:
        safe_sql = validate_readonly_tenant_sql(sql_res.data)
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

    answer_prompt = (
        f"Answer the user's question concisely using ONLY these database rows. "
        f"Convert any _paise amounts to Indian Rupees (₹, divide by 100, Indian comma grouping).\n"
        f"Question: {payload.question}\n"
        f"SQL: {safe_sql}\n"
        f"Rows: {json.dumps(rows, default=str)}"
    )
    ans_res = llm.generate_text(answer_prompt)

    return {
        "answer": ans_res.data,
        "sql": safe_sql,
        "rows": rows,
        "cost_inr": round(sql_res.cost_inr + ans_res.cost_inr, 4),
    }
