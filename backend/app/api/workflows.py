"""Multi-level ₹ amount slab approval workflow endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.activity import ApprovalSlab
from app.models.invoice import Invoice, InvoiceStatus
from app.models.user import User, UserRole

router = APIRouter(prefix="/workflows", tags=["workflows"])


class SlabCreate(BaseModel):
    """Create a ₹ amount approval slab."""

    name: str
    min_amount_paise: int = 0
    max_amount_paise: int | None = None
    required_role: str = "accountant"
    sla_hours: int = 24
    delegate_to_email: str | None = None


class SlabRead(BaseModel):
    """Serialized approval slab."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    min_amount_paise: int
    max_amount_paise: int | None
    required_role: str
    sla_hours: int
    delegate_to_email: str | None


@router.get("/slabs", response_model=list[SlabRead])
def list_slabs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ApprovalSlab]:
    """List configurable ₹ approval slabs for the organization."""
    return (
        db.query(ApprovalSlab)
        .filter(ApprovalSlab.organization_id == current_user.organization_id)
        .order_by(ApprovalSlab.min_amount_paise.asc())
        .all()
    )


@router.post("/slabs", response_model=SlabRead)
def create_slab(
    payload: SlabCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> ApprovalSlab:
    """Create a new ₹ amount approval slab."""
    slab = ApprovalSlab(
        organization_id=current_user.organization_id,
        **payload.model_dump(),
    )
    db.add(slab)
    db.commit()
    db.refresh(slab)
    return slab


@router.get("/sla-alerts")
def get_sla_alerts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List review_required invoices approaching or exceeding SLA hours."""
    pending = (
        db.query(Invoice)
        .filter(
            Invoice.organization_id == current_user.organization_id,
            Invoice.status == InvoiceStatus.REVIEW_REQUIRED.value,
        )
        .all()
    )
    slabs = (
        db.query(ApprovalSlab)
        .filter(ApprovalSlab.organization_id == current_user.organization_id)
        .all()
    )
    now = datetime.now(timezone.utc)
    alerts: list[dict[str, Any]] = []
    for inv in pending:
        amt = int(inv.total_paise or 0)
        matched_slab = next(
            (
                s
                for s in slabs
                if amt >= s.min_amount_paise
                and (s.max_amount_paise is None or amt <= s.max_amount_paise)
            ),
            None,
        )
        sla_hours = matched_slab.sla_hours if matched_slab else 24
        created = inv.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        breached = now > created + timedelta(hours=sla_hours)
        alerts.append(
            {
                "invoice_id": inv.id,
                "invoice_number": inv.invoice_number or inv.original_filename,
                "total_paise": amt,
                "required_role": matched_slab.required_role if matched_slab else "accountant",
                "delegate_to_email": matched_slab.delegate_to_email if matched_slab else None,
                "sla_hours": sla_hours,
                "sla_breached": breached,
            }
        )
    return alerts
