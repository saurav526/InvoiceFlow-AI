"""Immutable hash-chained audit logging service for LangGraph node traces."""

import hashlib
import json
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

GENESIS_HASH = "0" * 64


def compute_entry_hash(
    prev_hash: str,
    invoice_id: int,
    node_name: str,
    outputs: dict[str, Any] | None,
    status: str,
) -> str:
    """Compute SHA-256 hash chaining this audit log entry to the previous entry."""
    payload = json.dumps(
        {
            "prev_hash": prev_hash,
            "invoice_id": invoice_id,
            "node_name": node_name,
            "outputs": outputs or {},
            "status": status,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_audit_log(
    db: Session,
    invoice_id: int,
    node_name: str,
    inputs: dict[str, Any] | None,
    outputs: dict[str, Any] | None,
    latency_ms: float,
    token_count: int = 0,
    cost_usd: float = 0.0,
    cost_inr: float = 0.0,
    status: str = "success",
    model_name: str | None = None,
) -> AuditLog:
    """Persist a hash-chained node execution record into the audit_logs table."""
    last = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev_hash = (last.entry_hash or GENESIS_HASH) if last else GENESIS_HASH
    entry_hash = compute_entry_hash(
        prev_hash=prev_hash,
        invoice_id=invoice_id,
        node_name=node_name,
        outputs=outputs,
        status=status,
    )

    entry = AuditLog(
        invoice_id=invoice_id,
        node_name=node_name,
        inputs=inputs,
        outputs=outputs,
        latency_ms=Decimal(str(round(latency_ms, 2))),
        token_count=token_count,
        cost_usd=Decimal(str(round(cost_usd, 6))),
        cost_inr=Decimal(str(round(cost_inr, 4))),
        model_name=model_name,
        status=status,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def verify_audit_chain(db: Session) -> tuple[bool, int, str]:
    """Verify the entire audit_logs hash chain for immutability."""
    rows = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            return False, row.id, f"Chain break at audit_log #{row.id}: prev_hash mismatch"
        recomputed = compute_entry_hash(
            prev_hash=row.prev_hash or GENESIS_HASH,
            invoice_id=row.invoice_id,
            node_name=row.node_name,
            outputs=row.outputs,
            status=row.status,
        )
        if row.entry_hash != recomputed:
            return False, row.id, f"Tampering detected at audit_log #{row.id}: entry_hash mismatch"
        expected_prev = row.entry_hash or GENESIS_HASH
    return True, len(rows), "Audit log hash chain verified"
