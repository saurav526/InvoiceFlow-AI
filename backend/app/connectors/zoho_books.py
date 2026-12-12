"""Zoho Books OAuth2 connector behind the AccountingConnector interface."""

import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.connectors.base import AccountingConnector, ExportResult
from app.core.config import get_settings


class ZohoBooksConnector(AccountingConnector):
    """Zoho Books connector supporting OAuth2 authorization, token refresh, and bill push."""

    ACCOUNTS_BASE = "https://accounts.zoho.in/oauth/v2"
    BOOKS_API_BASE = "https://www.zohoapis.in/books/v3"

    def __init__(
        self,
        organization_id: str = "demo-org",
        access_token: str | None = None,
        refresh_token: str | None = None,
    ) -> None:
        self._organization_id = organization_id
        self._access_token = access_token
        self._refresh_token = refresh_token

    @classmethod
    def build_authorize_url(cls, state: str = "invoiceflow") -> str:
        """Build the Zoho OAuth2 authorization URL."""
        settings = get_settings()
        params = urlencode(
            {
                "scope": "ZohoBooks.bills.CREATE,ZohoBooks.bills.READ",
                "client_id": settings.zoho_client_id or "demo-client-id",
                "response_type": "code",
                "redirect_uri": settings.zoho_redirect_uri,
                "access_type": "offline",
                "state": state,
            }
        )
        return f"{cls.ACCOUNTS_BASE}/auth?{params}"

    @classmethod
    def exchange_code_for_tokens(cls, code: str) -> dict[str, Any]:
        """Exchange authorization code for OAuth2 access & refresh tokens."""
        settings = get_settings()
        resp = httpx.post(
            f"{cls.ACCOUNTS_BASE}/token",
            data={
                "code": code,
                "client_id": settings.zoho_client_id,
                "client_secret": settings.zoho_client_secret,
                "redirect_uri": settings.zoho_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        return dict(resp.json())

    def export_invoice(self, invoice_payload: dict[str, Any]) -> ExportResult:
        invoice_id = invoice_payload.get("id", "unknown")
        if not self._access_token:
            return ExportResult(
                status="stub_ready",
                connector_name="ZohoBooks",
                external_id=f"ZOHO-BILL-{invoice_id}",
                message=(
                    f"Zoho Books OAuth2 not connected; prepared bill payload for org "
                    f"{self._organization_id}"
                ),
            )

        bill_body = {
            "vendor_name": invoice_payload.get("vendor_name"),
            "bill_number": invoice_payload.get("invoice_number"),
            "date": invoice_payload.get("invoice_date"),
            "due_date": invoice_payload.get("due_date"),
            "total": invoice_payload.get("total"),
        }
        last_err = ""
        for attempt in range(1, 4):
            try:
                resp = httpx.post(
                    f"{self.BOOKS_API_BASE}/bills?organization_id={self._organization_id}",
                    headers={"Authorization": f"Zoho-oauthtoken {self._access_token}"},
                    json=bill_body,
                    timeout=15.0,
                )
                resp.raise_for_status()
                body = resp.json()
                bill_id = str(body.get("bill", {}).get("bill_id", invoice_id))
                return ExportResult(
                    status="exported",
                    connector_name="ZohoBooks",
                    external_id=bill_id,
                    message=f"Created Zoho Books bill {bill_id}",
                )
            except Exception as exc:
                last_err = str(exc)
                if attempt < 3:
                    time.sleep(0.2 * attempt)

        return ExportResult(
            status="retry_failed",
            connector_name="ZohoBooks",
            message=f"Zoho Books API failed after retries: {last_err}",
        )
