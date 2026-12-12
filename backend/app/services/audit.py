"""Audit logging service for LangGraph node traces."""

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def record_audit_log(
    db: Session,
    invoice_id: int,
    node_name: str,
    inputs: dict[str, Any] | None,
    outputs: dict[str, Any] | None,
    latency_ms: float,
    token_count: int = 0,
    cost_usd: float = 0.0,
    status: str = "success",
    model_name: str | None = None,
) -> AuditLog:
    """Persist a node execution record into the audit_logs table."""
    entry = AuditLog(
        invoice_id=invoice_id,
        node_name=node_name,
        inputs=inputs,
        outputs=outputs,
        latency_ms=round(latency_ms, 2),
        token_count=token_count,
        cost_usd=round(cost_usd, 6),
        model_name=model_name,
        status=status,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
