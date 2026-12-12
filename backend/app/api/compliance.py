"""GSTR-2B reconciliation & India compliance endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.currency import to_paise
from app.database import get_db
from app.models.gstr2b import GSTR2BRecord
from app.models.invoice import Invoice
from app.models.user import User, UserRole

router = APIRouter(prefix="/compliance", tags=["compliance"])


@router.post("/gstr2b/upload")
async def upload_gstr2b(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> dict[str, Any]:
    """Upload GSTR-2B JSON (GST portal B2B format or flat list) and reconcile org invoices."""
    raw = await file.read()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON file for GSTR-2B") from exc

    entries: list[dict[str, Any]] = []
    if isinstance(payload, list):
        entries = payload
    elif isinstance(payload, dict):
        # Standard GST portal GSTR-2B structure: data.docdata.b2b
        b2b = payload.get("data", {}).get("docdata", {}).get("b2b", [])
        for sup in b2b:
            ctin = str(sup.get("ctin", "")).strip().upper()
            for inv in sup.get("inv", []):
                entries.append(
                    {
                        "supplier_gstin": ctin,
                        "invoice_number": inv.get("inum", ""),
                        "invoice_date": inv.get("dt"),
                        "taxable_value": inv.get("txval", 0),
                        "tax_amount": (inv.get("igst", 0) or 0)
                        + (inv.get("cgst", 0) or 0)
                        + (inv.get("sgst", 0) or 0),
                        "total": inv.get("val", 0),
                        "return_period": payload.get("data", {}).get("rtnprd"),
                    }
                )
        if not entries and "records" in payload:
            entries = payload["records"]

    inserted = 0
    for item in entries:
        gstin = str(item.get("supplier_gstin") or item.get("gstin") or "").strip().upper()
        inum = str(item.get("invoice_number") or item.get("inum") or "").strip()
        if not gstin or not inum:
            continue
        rec = GSTR2BRecord(
            organization_id=current_user.organization_id,
            supplier_gstin=gstin,
            invoice_number=inum,
            invoice_date=item.get("invoice_date"),
            taxable_value_paise=to_paise(item.get("taxable_value", 0)),
            tax_amount_paise=to_paise(item.get("tax_amount", 0)),
            total_paise=to_paise(item.get("total", 0)),
            return_period=item.get("return_period"),
        )
        db.add(rec)
        inserted += 1
    db.commit()

    return reconcile_gstr2b_for_org(db=db, organization_id=current_user.organization_id, imported=inserted)


def reconcile_gstr2b_for_org(
    db: Session, organization_id: int, imported: int = 0
) -> dict[str, Any]:
    """Match all organization invoices against imported GSTR-2B records."""
    records = (
        db.query(GSTR2BRecord)
        .filter(GSTR2BRecord.organization_id == organization_id)
        .all()
    )
    by_key = {(r.supplier_gstin.upper(), r.invoice_number.strip()): r for r in records}

    invoices = (
        db.query(Invoice)
        .filter(Invoice.organization_id == organization_id)
        .all()
    )
    matched = 0
    missing = 0
    mismatch = 0
    total_itc_at_risk_paise = 0

    for inv in invoices:
        if not inv.vendor_gstin or not inv.invoice_number:
            continue
        tax_paise = (inv.cgst_paise or 0) + (inv.sgst_paise or 0) + (inv.igst_paise or 0)
        key = (inv.vendor_gstin.strip().upper(), inv.invoice_number.strip())
        rec = by_key.get(key)
        if rec is None:
            inv.gstr2b_status = "missing_in_2b"
            inv.itc_at_risk_paise = tax_paise
            missing += 1
            total_itc_at_risk_paise += tax_paise
        elif abs(rec.total_paise - (inv.total_paise or 0)) > 100:
            inv.gstr2b_status = "amount_mismatch"
            inv.itc_at_risk_paise = tax_paise
            mismatch += 1
            total_itc_at_risk_paise += tax_paise
        else:
            inv.gstr2b_status = "matched"
            inv.itc_at_risk_paise = 0
            matched += 1
    db.commit()

    return {
        "imported_records": imported,
        "matched_count": matched,
        "missing_in_2b_count": missing,
        "amount_mismatch_count": mismatch,
        "itc_at_risk_paise": total_itc_at_risk_paise,
    }


@router.get("/gstr2b")
def get_gstr2b_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return current GSTR-2B reconciliation status for the organization."""
    invoices = (
        db.query(Invoice)
        .filter(Invoice.organization_id == current_user.organization_id)
        .order_by(Invoice.created_at.desc())
        .all()
    )
    items = [
        {
            "invoice_id": inv.id,
            "invoice_number": inv.invoice_number or inv.original_filename,
            "vendor_name": inv.vendor_name,
            "vendor_gstin": inv.vendor_gstin,
            "total_paise": inv.total_paise or 0,
            "gstr2b_status": inv.gstr2b_status,
            "itc_at_risk_paise": inv.itc_at_risk_paise,
        }
        for inv in invoices
    ]
    return {
        "itc_at_risk_paise": sum(i["itc_at_risk_paise"] for i in items),
        "items": items,
    }
