"""Export status and Tally XML download endpoints."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database import get_db
from app.models.invoice import Invoice
from app.models.user import User

router = APIRouter(prefix="/exports", tags=["exports"])


class ExportStatusItem(BaseModel):
    """Summary of an exported invoice record."""

    invoice_id: int
    invoice_number: str | None
    vendor_name: str | None
    total_paise: int | None
    export_status: str | None
    export_path: str | None


@router.get("", response_model=list[ExportStatusItem])
def list_exports(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> list[ExportStatusItem]:
    """List all invoices with export status."""
    rows = (
        db.query(Invoice)
        .filter(Invoice.export_status.isnot(None))
        .order_by(Invoice.updated_at.desc())
        .all()
    )
    return [
        ExportStatusItem(
            invoice_id=r.id,
            invoice_number=r.invoice_number,
            vendor_name=r.vendor_name,
            total_paise=r.total_paise,
            export_status=r.export_status,
            export_path=r.export_path,
        )
        for r in rows
    ]


@router.get("/{invoice_id}/download")
def download_export_xml(
    invoice_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> FileResponse:
    """Download the generated Tally XML export file."""
    invoice = db.get(Invoice, invoice_id)
    if invoice is None or not invoice.export_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found")
    path = Path(invoice.export_path)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export file missing")
    return FileResponse(path=str(path), media_type="application/xml", filename=path.name)
