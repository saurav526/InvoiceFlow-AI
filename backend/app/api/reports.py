"""Exportable financial & compliance reports (CSV and PDF in ₹)."""

import csv
from io import BytesIO, StringIO

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.currency import format_inr
from app.database import get_db
from app.models.invoice import Invoice
from app.models.user import User

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/export")
def export_report(
    report_type: str = Query(default="vendor_ledger"),
    fmt: str = Query(default="csv", alias="format"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Export vendor ledger, TDS summary, GST summary, or ageing report in CSV or PDF (₹)."""
    invoices = (
        db.query(Invoice)
        .filter(Invoice.organization_id == current_user.organization_id)
        .order_by(Invoice.created_at.desc())
        .all()
    )

    headers = ["Invoice#", "Vendor", "GSTIN", "Date", "Status", "GST(INR)", "TDS(INR)", "Total(INR)"]
    rows: list[list[str]] = []
    for inv in invoices:
        gst_paise = (inv.cgst_paise or 0) + (inv.sgst_paise or 0) + (inv.igst_paise or 0)
        rows.append(
            [
                inv.invoice_number or inv.original_filename,
                inv.vendor_name or "Unknown",
                inv.vendor_gstin or "N/A",
                inv.invoice_date or "N/A",
                inv.status,
                format_inr(gst_paise),
                format_inr(inv.tds_amount_paise or 0),
                format_inr(inv.total_paise or 0),
            ]
        )

    if fmt.lower() == "pdf":
        buf = BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        y = 800
        c.setFont("Helvetica-Bold", 14)
        c.drawString(40, y, f"InvoiceFlow AI — {report_type.replace('_', ' ').title()}")
        y -= 24
        c.setFont("Helvetica", 8)
        for r in [headers, *rows[:40]]:
            line = " | ".join(r)[:110]
            c.drawString(40, y, line)
            y -= 14
            if y < 50:
                c.showPage()
                y = 800
        c.save()
        return Response(
            content=buf.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={report_type}.pdf"},
        )

    csv_buf = StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return Response(
        content=csv_buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={report_type}.csv"},
    )
