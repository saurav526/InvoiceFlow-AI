"""Invoice upload, listing, detail, human review, edit, and retry endpoints."""

from io import BytesIO
from pathlib import Path
import zipfile

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.agents.export import export_invoice_record
from app.agents.graph import process_invoice_pipeline
from app.agents.validation import run_validation_node
from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.invoice import Invoice, InvoiceStatus
from app.models.user import User, UserRole
from app.schemas.invoice import (
    DecisionActionRequest,
    InvoiceDetail,
    InvoiceEditRequest,
    InvoiceSummary,
)
from app.security.file_guard import validate_uploaded_file
from app.services.activity import record_user_activity
from app.services.audit import record_audit_log
from app.services.billing import check_org_quota, record_usage_event
from app.services.queue import FastAPIBackgroundQueue
from app.services.storage import ALLOWED_MIME_TYPES, compute_sha256, save_uploaded_file
from app.services.vendor_memory import record_vendor_correction

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.post("/upload", response_model=InvoiceSummary, status_code=status.HTTP_202_ACCEPTED)
async def upload_invoice(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> Invoice:
    """Upload a PDF/PNG/JPG invoice and enqueue it for agentic processing."""
    check_org_quota(db, current_user.organization_id)
    mime_type = (file.content_type or "").lower()
    data = await file.read()
    valid_file, file_msg = validate_uploaded_file(data, mime_type)
    if not valid_file:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=file_msg)

    return _ingest_single_file(
        db=db,
        background_tasks=background_tasks,
        org_id=current_user.organization_id,
        data=data,
        filename=file.filename or "invoice.pdf",
        mime_type=mime_type,
    )


def _ingest_single_file(
    db: Session,
    background_tasks: BackgroundTasks,
    org_id: int,
    data: bytes,
    filename: str,
    mime_type: str,
) -> Invoice:
    file_hash = compute_sha256(data)
    existing = (
        db.query(Invoice)
        .filter(Invoice.file_hash == file_hash, Invoice.organization_id == org_id)
        .first()
    )
    if existing is not None:
        return existing

    file_path, _ = save_uploaded_file(data=data, original_filename=filename, mime_type=mime_type)
    invoice = Invoice(
        organization_id=org_id,
        original_filename=filename,
        file_path=file_path,
        file_hash=file_hash,
        mime_type=mime_type,
        status=InvoiceStatus.RECEIVED.value,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    record_usage_event(db, org_id, invoice_id=invoice.id)

    queue = FastAPIBackgroundQueue(background_tasks)
    queue.enqueue(process_invoice_pipeline, invoice.id)
    return invoice


@router.post("/upload-zip", response_model=list[InvoiceSummary], status_code=status.HTTP_202_ACCEPTED)
async def upload_invoice_zip(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> list[Invoice]:
    """Bulk upload a ZIP archive containing PDF/PNG/JPG invoices."""
    raw_zip = await file.read()
    if not raw_zip or not zipfile.is_zipfile(BytesIO(raw_zip)):
        raise HTTPException(status_code=400, detail="Invalid ZIP archive")

    ext_mime = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }
    created: list[Invoice] = []
    with zipfile.ZipFile(BytesIO(raw_zip)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            ext = Path(info.filename).suffix.lower()
            mime = ext_mime.get(ext)
            if not mime:
                continue
            check_org_quota(db, current_user.organization_id)
            item_bytes = zf.read(info.filename)
            ok, _ = validate_uploaded_file(item_bytes, mime)
            if not ok:
                continue
            created.append(
                _ingest_single_file(
                    db=db,
                    background_tasks=background_tasks,
                    org_id=current_user.organization_id,
                    data=item_bytes,
                    filename=Path(info.filename).name,
                    mime_type=mime,
                )
            )
    if not created:
        raise HTTPException(status_code=400, detail="No valid PDF/PNG/JPG invoices found in ZIP")
    return created


@router.get("", response_model=list[InvoiceSummary])
def list_invoices(
    status_filter: str | None = Query(default=None, alias="status"),
    vendor_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Invoice]:
    """List invoices with optional status, vendor, and text search filters."""
    query = db.query(Invoice).filter(Invoice.organization_id == current_user.organization_id)
    if status_filter:
        query = query.filter(Invoice.status == status_filter)
    if vendor_id is not None:
        query = query.filter(Invoice.vendor_id == vendor_id)
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Invoice.vendor_name.ilike(term),
                Invoice.invoice_number.ilike(term),
                Invoice.vendor_gstin.ilike(term),
                Invoice.original_filename.ilike(term),
            )
        )
    return query.order_by(Invoice.created_at.desc()).all()


@router.get("/{invoice_id}", response_model=InvoiceDetail)
def get_invoice_detail(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Invoice:
    """Return full invoice details including extracted fields, validations, and agent trace."""
    invoice = (
        db.query(Invoice)
        .options(joinedload(Invoice.line_items), joinedload(Invoice.audit_logs))
        .filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    return invoice


@router.get("/{invoice_id}/file")
def get_invoice_file(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    """Stream the original uploaded invoice document."""
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    path = Path(invoice.file_path)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice file missing")
    return FileResponse(
        path=str(path),
        media_type=invoice.mime_type,
        filename=invoice.original_filename,
    )


@router.post("/{invoice_id}/approve", response_model=InvoiceDetail)
def approve_invoice(
    invoice_id: int,
    request: Request,
    payload: DecisionActionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT, UserRole.APPROVER)
    ),
) -> Invoice:
    """Approve an invoice in review and trigger export to the accounting connector."""
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    invoice.status = InvoiceStatus.APPROVED.value
    invoice.reviewed_by = current_user.email
    reasons = list(invoice.decision_reasons or [])
    comment = payload.comment if payload and payload.comment else "Approved by human reviewer"
    reasons.append(f"Human approval ({current_user.email}): {comment}")
    invoice.decision_reasons = reasons
    db.commit()

    record_audit_log(
        db=db,
        invoice_id=invoice.id,
        node_name="human_review",
        inputs={"reviewer": current_user.email, "action": "approve"},
        outputs={"comment": comment},
        latency_ms=0.0,
    )
    record_user_activity(
        db=db,
        email=current_user.email,
        event_type="invoice_approve",
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        request=request,
        details={"invoice_id": invoice.id, "invoice_number": invoice.invoice_number},
    )
    export_invoice_record(db=db, invoice=invoice)
    db.refresh(invoice)
    return get_invoice_detail(invoice_id=invoice.id, db=db, current_user=current_user)


@router.post("/{invoice_id}/reject", response_model=InvoiceDetail)
def reject_invoice(
    invoice_id: int,
    request: Request,
    payload: DecisionActionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT, UserRole.APPROVER)
    ),
) -> Invoice:
    """Reject an invoice and record reviewer rationale."""
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    invoice.status = InvoiceStatus.REJECTED.value
    invoice.reviewed_by = current_user.email
    comment = payload.comment if payload and payload.comment else "Rejected by human reviewer"
    reasons = list(invoice.decision_reasons or [])
    reasons.append(f"Human rejection ({current_user.email}): {comment}")
    invoice.decision_reasons = reasons
    db.commit()

    record_audit_log(
        db=db,
        invoice_id=invoice.id,
        node_name="human_review",
        inputs={"reviewer": current_user.email, "action": "reject"},
        outputs={"comment": comment},
        latency_ms=0.0,
    )
    record_user_activity(
        db=db,
        email=current_user.email,
        event_type="invoice_reject",
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        request=request,
        details={"invoice_id": invoice.id, "invoice_number": invoice.invoice_number},
    )
    return get_invoice_detail(invoice_id=invoice.id, db=db, current_user=current_user)


@router.patch("/{invoice_id}", response_model=InvoiceDetail)
def edit_invoice(
    invoice_id: int,
    payload: InvoiceEditRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> Invoice:
    """Apply human corrections to extracted invoice fields and re-run validation."""
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    updates = payload.model_dump(exclude_unset=True)
    extracted = dict(invoice.extracted_data or {})
    for key, val in updates.items():
        old_val = getattr(invoice, key, None)
        if val is not None and str(old_val) != str(val):
            record_vendor_correction(
                db=db,
                invoice_id=invoice.id,
                vendor_id=invoice.vendor_id,
                vendor_gstin=invoice.vendor_gstin,
                field_name=key.removesuffix("_paise"),
                original_value=str(old_val) if old_val is not None else None,
                corrected_value=str(val),
            )
        setattr(invoice, key, val)
        if key.endswith("_paise") and val is not None:
            extracted[key.removesuffix("_paise")] = float(val) / 100.0
        else:
            extracted[key] = val
    if invoice.total_paise is not None:
        invoice.inr_total_paise = invoice.total_paise
    invoice.extracted_data = extracted
    db.commit()

    if "line_items" in extracted:
        run_validation_node({"invoice_id": invoice.id, "extracted_data": extracted}, db=db)

    return get_invoice_detail(invoice_id=invoice.id, db=db, current_user=current_user)


@router.post("/{invoice_id}/retry", response_model=InvoiceSummary, status_code=status.HTTP_202_ACCEPTED)
def retry_invoice(
    invoice_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> Invoice:
    """Retry processing for a failed or stalled invoice."""
    invoice = (
        db.query(Invoice)
        .filter(
            Invoice.id == invoice_id,
            Invoice.organization_id == current_user.organization_id,
        )
        .first()
    )
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")

    invoice.status = InvoiceStatus.RECEIVED.value
    invoice.error_message = None
    db.commit()
    db.refresh(invoice)

    queue = FastAPIBackgroundQueue(background_tasks)
    queue.enqueue(process_invoice_pipeline, invoice.id)
    return invoice
