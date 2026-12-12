"""Tally Prime XML-over-HTTP connector with retry and response parsing."""

import time
from typing import Any
from xml.etree import ElementTree as ET

import httpx

from app.connectors.base import AccountingConnector, ExportResult
from app.connectors.mock_tally import MockTallyConnector
from app.core.config import get_settings


class TallyPrimeHTTPConnector(AccountingConnector):
    """Pushes Tally Purchase Voucher XML directly to TallyPrime's HTTP XML server."""

    def __init__(self, tally_url: str | None = None, max_retries: int = 3) -> None:
        self._tally_url = (tally_url or get_settings().tally_http_url).rstrip("/")
        self._max_retries = max_retries
        self._xml_builder = MockTallyConnector()

    def export_invoice(self, invoice_payload: dict[str, Any]) -> ExportResult:
        xml_bytes = self._xml_builder._build_tally_xml(invoice_payload)
        last_err = ""
        for attempt in range(1, self._max_retries + 1):
            try:
                resp = httpx.post(
                    self._tally_url,
                    content=xml_bytes,
                    headers={"Content-Type": "application/xml"},
                    timeout=10.0,
                )
                resp.raise_for_status()
                created = self._parse_created_count(resp.text)
                return ExportResult(
                    status="exported",
                    connector_name="TallyPrimeHTTP",
                    external_id=f"TALLY-HTTP-{invoice_payload.get('id')}",
                    message=f"TallyPrime HTTP import succeeded (created={created})",
                )
            except Exception as exc:
                last_err = str(exc)
                if attempt < self._max_retries:
                    time.sleep(0.2 * attempt)

        return ExportResult(
            status="retry_failed",
            connector_name="TallyPrimeHTTP",
            message=f"TallyPrime HTTP unreachable after {self._max_retries} attempts: {last_err}",
        )

    @staticmethod
    def _parse_created_count(xml_text: str) -> int:
        try:
            root = ET.fromstring(xml_text)
            node = root.find(".//CREATED")
            return int(node.text or "0") if node is not None else 0
        except Exception:
            return 0
