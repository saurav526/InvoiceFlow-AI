"""Payment batch generation endpoints: NEFT/RTGS/IMPS bank CSV & UPI list (TDS netted out)."""

import csv
from io import StringIO
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.currency import from_paise
from app.database import get_db
from app.models.invoice import Invoice, InvoiceStatus
from app.models.user import User, UserRole
from app.models.vendor import Vendor
from app.services.activity import record_user_activity

router = APIRouter(prefix="/payments", tags=["payments"])


class PaymentBatchRequest(BaseModel):
    """Invoice IDs to include in payment batch (empty = all approved/exported)."""

    invoice_ids: list[int] = []


@router.get("/pending")
def list_payable_invoices(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List approved/exported invoices with TDS netted out."""
    rows = (
        db.query(Invoice)
        .filter(
            Invoice.organization_id == current_user.organization_id,
            Invoice.status.in_([InvoiceStatus.APPROVED.value, InvoiceStatus.EXPORTED.value]),
        )
        .order_by(Invoice.due_date.asc())
        .all()
    )
    vendors = {
        v.id: v
        for v in db.query(Vendor)
        .filter(Vendor.organization_id == current_user.organization_id)
        .all()
    }
    out: list[dict[str, Any]] = []
    for inv in rows:
        v = vendors.get(inv.vendor_id) if inv.vendor_id else None
        bank = inv.bank_details or {}
        gross = int(inv.total_paise or 0)
        tds = int(inv.tds_amount_paise or 0)
        net = int(inv.net_payable_paise if inv.net_payable_paise is not None else max(0, gross - tds))
        out.append(
            {
                "invoice_id": inv.id,
                "invoice_number": inv.invoice_number or inv.original_filename,
                "vendor_name": inv.vendor_name or "Unknown",
                "due_date": inv.due_date,
                "gross_paise": gross,
                "tds_section": inv.tds_section or "NONE",
                "tds_paise": tds,
                "net_payable_paise": net,
                "account_number": bank.get("account_number") or (v.bank_account_number if v else None),
                "ifsc": bank.get("ifsc") or (v.bank_ifsc if v else None),
                "upi_id": bank.get("upi_id") or (v.upi_id if v else None),
            }
        )
    return out


@router.post("/batch/csv")
def generate_neft_batch_csv(
    payload: PaymentBatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> Response:
    """Generate bank-upload NEFT/RTGS/IMPS CSV with TDS netted out."""
    items = list_payable_invoices(db=db, current_user=current_user)
    if payload.invoice_ids:
        wanted = set(payload.invoice_ids)
        items = [i for i in items if i["invoice_id"] in wanted]

    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "PaymentMode",
            "BeneficiaryName",
            "AccountNumber",
            "IFSC",
            "InvoiceNumber",
            "GrossAmountINR",
            "TDSSection",
            "TDSAmountINR",
            "NetPayableINR",
        ]
    )
    for item in items:
        net_inr = from_paise(item["net_payable_paise"])
        mode = "RTGS" if item["net_payable_paise"] >= 20000000 else "NEFT"
        writer.writerow(
            [
                mode,
                item["vendor_name"],
                item["account_number"] or "MISSING_ACCOUNT",
                item["ifsc"] or "MISSING_IFSC",
                item["invoice_number"],
                str(from_paise(item["gross_paise"])),
                item["tds_section"],
                str(from_paise(item["tds_paise"])),
                str(net_inr),
            ]
        )

    record_user_activity(
        db=db,
        email=current_user.email,
        event_type="payment_batch_csv",
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        request=request,
        details={"count": len(items)},
    )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=neft_rtgs_payment_batch.csv"},
    )


@router.post("/batch/upi")
def generate_upi_batch(
    payload: PaymentBatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> list[dict[str, Any]]:
    """Generate UPI payment list (<= ₹1,00,000 per UPI transaction) with TDS netted out."""
    items = list_payable_invoices(db=db, current_user=current_user)
    if payload.invoice_ids:
        wanted = set(payload.invoice_ids)
        items = [i for i in items if i["invoice_id"] in wanted]
    return [
        {
            "invoice_id": i["invoice_id"],
            "invoice_number": i["invoice_number"],
            "vendor_name": i["vendor_name"],
            "upi_id": i["upi_id"] or "MISSING_UPI_ID",
            "net_payable_paise": i["net_payable_paise"],
            "upi_link": (
                f"upi://pay?pa={i['upi_id'] or ''}&pn={i['vendor_name']}"
                f"&am={from_paise(i['net_payable_paise'])}&cu=INR"
            ),
        }
        for i in items
        if i["net_payable_paise"] <= 10000000
    ]
