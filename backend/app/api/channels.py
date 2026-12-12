"""Ingestion channel endpoints: WhatsApp Business webhook and IMAP email poller."""

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.graph import process_invoice_pipeline
from app.api.deps import require_roles
from app.core.config import get_settings
from app.database import get_db
from app.models.user import User, UserRole
from app.services.channels import ingest_whatsapp_payload, poll_imap_attachments
from app.services.queue import FastAPIBackgroundQueue

router = APIRouter(tags=["channels"])


class IMAPPollRequest(BaseModel):
    """IMAP server credentials for on-demand inbox polling."""

    host: str
    port: int = 993
    username: str
    password: str
    folder: str = "INBOX"
    limit: int = 10


@router.get("/webhooks/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
) -> dict[str, str]:
    """WhatsApp Business API webhook verification handshake."""
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        return {"challenge": hub_challenge}
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid verify token")


@router.post("/webhooks/whatsapp", status_code=status.HTTP_202_ACCEPTED)
def receive_whatsapp_invoice(
    payload: dict[str, Any],
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Receive invoice photo/PDF from WhatsApp Business API webhook and enqueue processing."""
    invoices = ingest_whatsapp_payload(db=db, payload=payload)
    queue = FastAPIBackgroundQueue(background_tasks)
    for inv in invoices:
        queue.enqueue(process_invoice_pipeline, inv.id)
    return {"ingested_count": len(invoices), "invoice_ids": [i.id for i in invoices]}


@router.post("/channels/imap/poll", status_code=status.HTTP_202_ACCEPTED)
def trigger_imap_poll(
    payload: IMAPPollRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _user: User = Depends(require_roles(UserRole.ADMIN, UserRole.ACCOUNTANT)),
) -> dict[str, Any]:
    """Poll an IMAP mailbox for invoice attachments and enqueue them."""
    invoices = poll_imap_attachments(
        db=db,
        host=payload.host,
        port=payload.port,
        username=payload.username,
        password=payload.password,
        folder=payload.folder,
        limit=payload.limit,
    )
    queue = FastAPIBackgroundQueue(background_tasks)
    for inv in invoices:
        queue.enqueue(process_invoice_pipeline, inv.id)
    return {"ingested_count": len(invoices), "invoice_ids": [i.id for i in invoices]}
