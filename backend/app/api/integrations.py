"""ERP integration endpoints: Zoho Books OAuth2, Tally Prime HTTP test, and reconciliation."""

import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.connectors.tally_http import TallyPrimeHTTPConnector
from app.connectors.zoho_books import ZohoBooksConnector
from app.database import get_db
from app.models.integration import IntegrationConfig
from app.models.invoice import Invoice, InvoiceStatus
from app.models.user import User, UserRole
from app.security.encryption import encrypt_field

router = APIRouter(prefix="/integrations", tags=["integrations"])


class TallyTestRequest(BaseModel):
    """TallyPrime HTTP endpoint test request."""

    tally_url: str | None = None


@router.get("/zoho/authorize")
def zoho_authorize(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> dict[str, str]:
    """Return Zoho Books OAuth2 authorization URL for the tenant."""
    url = ZohoBooksConnector.build_authorize_url(state=f"org:{current_user.organization_id}")
    return {"authorize_url": url}


@router.get("/zoho/callback")
def zoho_callback(
    code: str = Query(...),
    state: str = Query(default="org:1"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Handle Zoho Books OAuth2 callback and persist encrypted tokens."""
    tokens = ZohoBooksConnector.exchange_code_for_tokens(code)
    enc = encrypt_field(json.dumps(tokens))
    row = (
        db.query(IntegrationConfig)
        .filter(
            IntegrationConfig.organization_id == current_user.organization_id,
            IntegrationConfig.provider == "zoho_books",
        )
        .first()
    )
    if row is None:
        row = IntegrationConfig(
            organization_id=current_user.organization_id,
            provider="zoho_books",
            credentials_enc=enc,
            is_active=True,
        )
        db.add(row)
    else:
        row.credentials_enc = enc
        row.is_active = True
    db.commit()
    return {"status": "connected", "provider": "zoho_books", "state": state}


@router.post("/tally/test")
def test_tally_http(
    payload: TallyTestRequest,
    _user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> dict[str, Any]:
    """Test Tally Prime XML-over-HTTP connector with a sample ping voucher."""
    connector = TallyPrimeHTTPConnector(tally_url=payload.tally_url, max_retries=1)
    res = connector.export_invoice(
        {
            "id": 0,
            "invoice_number": "PING-TEST",
            "vendor_name": "Test Vendor",
            "vendor_gstin": "27AABCU9603R1ZP",
            "invoice_date": "2026-12-12",
            "subtotal": 100.0,
            "cgst": 9.0,
            "sgst": 9.0,
            "igst": 0.0,
            "total": 118.0,
        }
    )
    return {"status": res.status, "connector": res.connector_name, "message": res.message}


@router.post("/reconcile")
def reconcile_exports(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> dict[str, Any]:
    """Reconcile approved invoices that have not yet been exported."""
    pending = (
        db.query(Invoice)
        .filter(
            Invoice.organization_id == current_user.organization_id,
            Invoice.status == InvoiceStatus.APPROVED.value,
        )
        .all()
    )
    return {
        "pending_reconciliation": len(pending),
        "invoice_ids": [i.id for i in pending],
    }
