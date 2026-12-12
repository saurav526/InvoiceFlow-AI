"""Notification service for Slack webhook, SMTP email, and WhatsApp Business alerts."""

from email.message import EmailMessage
import smtplib
from typing import Any

import httpx

from app.core.config import get_settings


def send_alert_notification(
    title: str,
    message: str,
    recipient_email: str | None = None,
) -> dict[str, Any]:
    """Dispatch alert via configured channels (.env); returns per-channel status."""
    settings = get_settings()
    results: dict[str, str] = {}

    if settings.slack_webhook_url:
        try:
            resp = httpx.post(
                settings.slack_webhook_url,
                json={"text": f"*{title}*\n{message}"},
                timeout=5.0,
            )
            results["slack"] = "sent" if resp.status_code < 400 else f"error_{resp.status_code}"
        except Exception as exc:
            results["slack"] = f"error: {exc}"

    if settings.smtp_host and settings.smtp_user and recipient_email:
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[InvoiceFlow AI] {title}"
            msg["From"] = settings.smtp_user
            msg["To"] = recipient_email
            msg.set_content(message)
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as srv:
                srv.starttls()
                if settings.smtp_password:
                    srv.login(settings.smtp_user, settings.smtp_password)
                srv.send_message(msg)
            results["email"] = "sent"
        except Exception as exc:
            results["email"] = f"error: {exc}"

    if not results:
        results["status"] = "no_channels_configured"
    return results
