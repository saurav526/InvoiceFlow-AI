"""Purchase Order and Goods Receipt Note endpoints for 3-way matching."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.goods_receipt import GoodsReceipt
from app.models.purchase_order import PurchaseOrder
from app.models.user import User, UserRole

router = APIRouter(tags=["procurement"])


class POCreate(BaseModel):
    """Create a Purchase Order."""

    po_number: str = Field(..., min_length=1, max_length=64)
    vendor_id: int
    expected_amount: float = Field(..., gt=0)
    currency: str = "INR"


class PORead(BaseModel):
    """Purchase Order response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    po_number: str
    vendor_id: int
    expected_amount: float
    currency: str
    status: str
    created_at: datetime


class GRNCreate(BaseModel):
    """Create a Goods Receipt Note."""

    grn_number: str = Field(..., min_length=1, max_length=64)
    po_id: int
    received_amount: float = Field(..., gt=0)
    received_date: str
    notes: str | None = None


class GRNRead(BaseModel):
    """Goods Receipt Note response."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    grn_number: str
    po_id: int
    received_amount: float
    received_date: str
    notes: str | None
    created_at: datetime


@router.get("/purchase-orders", response_model=list[PORead])
def list_purchase_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PurchaseOrder]:
    """List purchase orders scoped to the current user's organization."""
    return (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.organization_id == current_user.organization_id)
        .order_by(PurchaseOrder.created_at.desc())
        .all()
    )


@router.post("/purchase-orders", response_model=PORead, status_code=status.HTTP_201_CREATED)
def create_purchase_order(
    payload: POCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> PurchaseOrder:
    """Create a new purchase order for the current user's organization."""
    if (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.po_number == payload.po_number.strip())
        .first()
    ):
        raise HTTPException(status_code=409, detail="PO number already exists")
    po = PurchaseOrder(
        organization_id=current_user.organization_id,
        po_number=payload.po_number.strip(),
        vendor_id=payload.vendor_id,
        expected_amount=payload.expected_amount,
        currency=payload.currency,
    )
    db.add(po)
    db.commit()
    db.refresh(po)
    return po


@router.get("/goods-receipts", response_model=list[GRNRead])
def list_goods_receipts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[GoodsReceipt]:
    """List goods receipt notes scoped to the current user's organization."""
    return (
        db.query(GoodsReceipt)
        .join(PurchaseOrder, GoodsReceipt.po_id == PurchaseOrder.id)
        .filter(PurchaseOrder.organization_id == current_user.organization_id)
        .order_by(GoodsReceipt.created_at.desc())
        .all()
    )


@router.post("/goods-receipts", response_model=GRNRead, status_code=status.HTTP_201_CREATED)
def create_goods_receipt(
    payload: GRNCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> GoodsReceipt:
    """Create a new Goods Receipt Note linked to a PO in the user's organization."""
    po = (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.id == payload.po_id,
            PurchaseOrder.organization_id == current_user.organization_id,
        )
        .first()
    )
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase Order not found")
    grn = GoodsReceipt(
        grn_number=payload.grn_number.strip(),
        po_id=payload.po_id,
        received_amount=payload.received_amount,
        received_date=payload.received_date,
        notes=payload.notes,
    )
    db.add(grn)
    db.commit()
    db.refresh(grn)
    return grn
