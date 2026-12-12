"""Ingestion channels: IMAP email attachment poller and WhatsApp webhook helper."""

import base64
import email
from email.header import decode_header
import imaplib
from typing import Any

from sqlalchemy.orm import Session

from app.models.invoice import Invoice, InvoiceStatus
from app.services.storage import ALLOWED_MIME_TYPES, compute_sha256, save_uploaded_file


def ingest_bytes_idempotent(
    db: Session,
    data: bytes,
    filename: str,
    mime_type: str,
) -> tuple[Invoice, bool]:
    """Create a received Invoice record idempotently; returns (invoice, created)."""
    file_hash = compute_sha256(data)
    existing = db.query(Invoice).filter(Invoice.file_hash == file_hash).first()
    if existing is not None:
        return existing, False

    file_path, _ = save_uploaded_file(data=data, original_filename=filename, mime_type=mime_type)
    invoice = Invoice(
        original_filename=filename,
        file_path=file_path,
        file_hash=file_hash,
        mime_type=mime_type,
        status=InvoiceStatus.RECEIVED.value,
    )
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice, True


def poll_imap_attachments(
    db: Session,
    host: str,
    port: int,
    username: str,
    password: str,
    folder: str = "INBOX",
    limit: int = 10,
) -> list[Invoice]:
    """Connect to an IMAP mailbox, fetch unseen emails, and ingest invoice attachments."""
    ingested: list[Invoice] = []
    mail = imaplib.IMAP4_SSL(host, port)
    try:
        mail.login(username, password)
        mail.select(folder)
        status, messages = mail.search(None, "UNSEEN")
        if status != "OK" or not messages[0]:
            return ingested

        msg_ids = messages[0].split()[-limit:]
        for msg_id in msg_ids:
            _, msg_data = mail.fetch(msg_id, "(RFC822)")
            for part_tuple in msg_data:
                if not isinstance(part_tuple, tuple):
                    continue
                msg = email.message_from_bytes(part_tuple[1])
                for part in msg.walk():
                    if part.get_content_maintype() == "multipart":
                        continue
                    ctype = (part.get_content_type() or "").lower()
                    if ctype not in ALLOWED_MIME_TYPES:
                        continue
                    raw_name = part.get_filename() or "email_invoice.pdf"
                    decoded = decode_header(raw_name)[0]
                    filename = (
                        decoded[0].decode(decoded[1] or "utf-8")
                        if isinstance(decoded[0], bytes)
                        else str(decoded[0])
                    )
                    payload = part.get_payload(decode=True)
                    if isinstance(payload, bytes) and payload:
                        inv, _ = ingest_bytes_idempotent(
                            db=db,
                            data=payload,
                            filename=filename,
                            mime_type=ctype,
                        )
                        ingested.append(inv)
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return ingested


def ingest_whatsapp_payload(db: Session, payload: dict[str, Any]) -> list[Invoice]:
    """Ingest base64-encoded invoice media from a WhatsApp Business API webhook."""
    ingested: list[Invoice] = []
    media_items = payload.get("media", [])
    if not media_items and "data_base64" in payload:
        media_items = [payload]

    for item in media_items:
        b64 = item.get("data_base64", "")
        mime_type = str(item.get("mime_type", "image/jpeg")).lower()
        filename = str(item.get("filename", "whatsapp_invoice.jpg"))
        if not b64 or mime_type not in ALLOWED_MIME_TYPES:
            continue
        raw = base64.b64decode(b64)
        inv, _ = ingest_bytes_idempotent(
            db=db, data=raw, filename=filename, mime_type=mime_type
        )
        ingested.append(inv)
    return ingested
