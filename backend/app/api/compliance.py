"""GSTR-2B reconciliation & India compliance endpoints."""

import json
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.currency import from_paise, to_paise
from app.database import get_db
from app.models.gstr2b import GSTR2BRecord
from app.models.invoice import Invoice
from app.models.user import User, UserRole
from app.services.gsp import GSPClient

router = APIRouter(prefix="/compliance", tags=["compliance"])


class EinvoiceVerifyRequest(BaseModel):
    """Request to verify an E-Invoice IRN against IRP via GSP."""

    irn: str = Field(..., min_length=1, max_length=128)
    invoice_id: int | None = None
    vendor_gstin: str | None = None
    invoice_number: str | None = None


class GSTR2BSyncRequest(BaseModel):
    """Request to auto-sync monthly GSTR-2B from GST portal via GSP."""

    return_period: str = Field(..., pattern=r"^(0[1-9]|1[0-2])[0-9]{4}$")
    gstin: str | None = None


def _extract_gstr2b_entries(payload: Any) -> list[dict[str, Any]]:
    """Parse flat list or standard GST portal data.docdata.b2b GSTR-2B JSON."""
    entries: list[dict[str, Any]] = []
    if isinstance(payload, list):
        entries = payload
    elif isinstance(payload, dict):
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
    return entries


def _persist_gstr2b_entries(
    db: Session,
    organization_id: int,
    entries: list[dict[str, Any]],
) -> int:
    """Persist new GSTR-2B entries for an organization without duplicating existing ones."""
    inserted = 0
    for item in entries:
        gstin = str(item.get("supplier_gstin") or item.get("gstin") or "").strip().upper()
        inum = str(item.get("invoice_number") or item.get("inum") or "").strip()
        if not gstin or not inum:
            continue
        period = item.get("return_period")
        existing = (
            db.query(GSTR2BRecord)
            .filter(
                GSTR2BRecord.organization_id == organization_id,
                GSTR2BRecord.supplier_gstin == gstin,
                GSTR2BRecord.invoice_number == inum,
                GSTR2BRecord.return_period == period,
            )
            .first()
        )
        if existing is not None:
            existing.taxable_value_paise = to_paise(item.get("taxable_value", 0))
            existing.tax_amount_paise = to_paise(item.get("tax_amount", 0))
            existing.total_paise = to_paise(item.get("total", 0))
            continue
        rec = GSTR2BRecord(
            organization_id=organization_id,
            supplier_gstin=gstin,
            invoice_number=inum,
            invoice_date=item.get("invoice_date"),
            taxable_value_paise=to_paise(item.get("taxable_value", 0)),
            tax_amount_paise=to_paise(item.get("tax_amount", 0)),
            total_paise=to_paise(item.get("total", 0)),
            return_period=period,
        )
        db.add(rec)
        inserted += 1
    db.commit()
    return inserted


@router.post("/gstr2b/upload")
async def upload_gstr2b(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)
    ),
) -> dict[str, Any]:
    """Upload GSTR-2B JSON (GST portal B2B format or flat list) and reconcile org invoices."""
    raw = await file.read()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON file for GSTR-2B") from exc

    entries = _extract_gstr2b_entries(payload)
    inserted = _persist_gstr2b_entries(
        db=db,
        organization_id=current_user.organization_id,
        entries=entries,
    )
    return reconcile_gstr2b_for_org(
        db=db,
        organization_id=current_user.organization_id,
        imported=inserted,
    )


@router.get("/gstin/{gstin}/verify")
def verify_gstin_live(
    gstin: str,
    _user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Verify live GSTIN status and filing compliance score via GSP."""
    return GSPClient().verify_gstin(gstin)


@router.post("/einvoice/verify")
def verify_einvoice_irp(
    payload: EinvoiceVerifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)
    ),
) -> dict[str, Any]:
    """Verify an E-Invoice IRN against IRP via GSP and optionally update the invoice."""
    inv: Invoice | None = None
    if payload.invoice_id is not None:
        inv = (
            db.query(Invoice)
            .filter(
                Invoice.id == payload.invoice_id,
                Invoice.organization_id == current_user.organization_id,
            )
            .first()
        )
        if inv is None:
            raise HTTPException(status_code=404, detail="Invoice not found")

    res = GSPClient().verify_einvoice_irn(
        irn=payload.irn,
        vendor_gstin=payload.vendor_gstin or (inv.vendor_gstin if inv else None),
        invoice_number=payload.invoice_number or (inv.invoice_number if inv else None),
    )

    if inv is not None:
        comp = dict(inv.compliance_results or {})
        comp["irp_verification"] = res
        inv.compliance_results = comp
        inv.qr_present = bool(res.get("qr_verified"))
        db.commit()

    return res


@router.post("/gstr2b/sync")
def sync_gstr2b_from_gsp(
    payload: GSTR2BSyncRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)
    ),
) -> dict[str, Any]:
    """Auto-fetch monthly GSTR-2B from GST portal via GSP and reconcile org invoices."""
    org_invoices = (
        db.query(Invoice)
        .filter(Invoice.organization_id == current_user.organization_id)
        .all()
    )
    inferred_gstin = payload.gstin or next(
        (i.buyer_gstin for i in org_invoices if i.buyer_gstin),
        "",
    )
    inv_dicts = [
        {
            "vendor_gstin": i.vendor_gstin,
            "invoice_number": i.invoice_number,
            "invoice_date": i.invoice_date,
            "subtotal": float(from_paise(i.subtotal_paise or 0)),
            "cgst": float(from_paise(i.cgst_paise or 0)),
            "sgst": float(from_paise(i.sgst_paise or 0)),
            "igst": float(from_paise(i.igst_paise or 0)),
            "total": float(from_paise(i.total_paise or 0)),
        }
        for i in org_invoices
    ]
    try:
        fetched = GSPClient().fetch_gstr2b(
            gstin=inferred_gstin,
            return_period=payload.return_period,
            org_invoices=inv_dicts,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GSP GSTR-2B sync failed: {exc}") from exc

    entries = _extract_gstr2b_entries(fetched["payload"])
    inserted = _persist_gstr2b_entries(
        db=db,
        organization_id=current_user.organization_id,
        entries=entries,
    )
    summary = reconcile_gstr2b_for_org(
        db=db,
        organization_id=current_user.organization_id,
        imported=inserted,
    )
    return {
        **summary,
        "source": fetched["source"],
        "return_period": payload.return_period,
        "gstin": inferred_gstin or "sandbox",
    }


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
