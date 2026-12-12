"""Vendor memory service storing human corrections and retrieving few-shot hints."""

import math

from sqlalchemy.orm import Session

from app.models.vendor_correction import VendorCorrection
from app.services.embeddings import compute_text_embedding


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def record_vendor_correction(
    db: Session,
    invoice_id: int,
    vendor_id: int | None,
    vendor_gstin: str | None,
    field_name: str,
    original_value: str | None,
    corrected_value: str,
) -> VendorCorrection:
    """Persist a human field correction with its vector embedding."""
    text_sig = f"{vendor_gstin or ''} {field_name} {corrected_value}"
    row = VendorCorrection(
        invoice_id=invoice_id,
        vendor_id=vendor_id,
        vendor_gstin=vendor_gstin,
        field_name=field_name,
        original_value=original_value,
        corrected_value=corrected_value,
        embedding=compute_text_embedding(text_sig),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def retrieve_vendor_few_shot_examples(
    db: Session,
    query_text: str,
    vendor_gstin: str | None = None,
    limit: int = 3,
) -> list[dict[str, str]]:
    """Retrieve top-k similar past human corrections for few-shot extraction prompts."""
    q = db.query(VendorCorrection)
    if vendor_gstin:
        q = q.filter(VendorCorrection.vendor_gstin == vendor_gstin.strip().upper())
    candidates = q.order_by(VendorCorrection.created_at.desc()).limit(50).all()
    if not candidates:
        return []

    query_vec = compute_text_embedding(query_text)
    scored = sorted(
        candidates,
        key=lambda c: _cosine_similarity(query_vec, c.embedding or []),
        reverse=True,
    )[:limit]

    return [
        {
            "vendor_gstin": c.vendor_gstin or "",
            "field_name": c.field_name,
            "original_value": c.original_value or "",
            "corrected_value": c.corrected_value,
        }
        for c in scored
    ]
