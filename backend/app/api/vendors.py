"""Vendor CRUD endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.database import get_db
from app.models.user import User, UserRole
from app.models.vendor import Vendor
from app.schemas.vendor import VendorCreate, VendorRead, VendorUpdate
from app.services.embeddings import compute_text_embedding

router = APIRouter(prefix="/vendors", tags=["vendors"])


@router.get("", response_model=list[VendorRead])
def list_vendors(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Vendor]:
    """List all registered vendors."""
    return (
        db.query(Vendor)
        .filter(Vendor.organization_id == current_user.organization_id)
        .order_by(Vendor.name.asc())
        .all()
    )


@router.post("", response_model=VendorRead, status_code=status.HTTP_201_CREATED)
def create_vendor(
    payload: VendorCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> Vendor:
    """Create a new vendor with pgvector embedding."""
    gstin = payload.gstin.strip().upper()
    existing = (
        db.query(Vendor)
        .filter(
            Vendor.gstin == gstin,
            Vendor.organization_id == current_user.organization_id,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Vendor with GSTIN {gstin} already exists",
        )
    vendor = Vendor(
        organization_id=current_user.organization_id,
        name=payload.name.strip(),
        gstin=gstin,
        email=payload.email,
        category=payload.category,
        embedding=compute_text_embedding(f"{payload.name} {gstin} {payload.category or ''}"),
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


@router.get("/{vendor_id}", response_model=VendorRead)
def get_vendor(
    vendor_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> Vendor:
    """Retrieve a single vendor by ID."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor not found")
    return vendor


@router.patch("/{vendor_id}", response_model=VendorRead)
def update_vendor(
    vendor_id: int,
    payload: VendorUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> Vendor:
    """Update vendor attributes."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "gstin" and value is not None:
            value = value.strip().upper()
        setattr(vendor, field, value)
    vendor.embedding = compute_text_embedding(
        f"{vendor.name} {vendor.gstin} {vendor.category or ''}"
    )
    db.commit()
    db.refresh(vendor)
    return vendor


@router.delete("/{vendor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vendor(
    vendor_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
) -> None:
    """Delete a vendor (admin only)."""
    vendor = db.get(Vendor, vendor_id)
    if vendor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vendor not found")
    db.delete(vendor)
    db.commit()
