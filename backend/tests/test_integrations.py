"""Unit tests for Milestone 6: Zoho Books OAuth2 & Tally Prime HTTP connectors."""

from app.connectors.tally_http import TallyPrimeHTTPConnector
from app.connectors.zoho_books import ZohoBooksConnector


def test_zoho_authorize_url_and_stub_fallback() -> None:
    url = ZohoBooksConnector.build_authorize_url(state="org:1")
    assert "accounts.zoho.in/oauth/v2/auth" in url
    assert "ZohoBooks.bills.CREATE" in url

    conn = ZohoBooksConnector(organization_id="org-1")
    res = conn.export_invoice({"id": 42, "invoice_number": "INV-42", "total": 1180.0})
    assert res.status == "stub_ready"
    assert res.external_id == "ZOHO-BILL-42"


def test_tally_http_connector_retries_and_parses_created() -> None:
    assert TallyPrimeHTTPConnector._parse_created_count("<RESPONSE><CREATED>1</CREATED></RESPONSE>") == 1
    assert TallyPrimeHTTPConnector._parse_created_count("invalid") == 0

    conn = TallyPrimeHTTPConnector(tally_url="http://127.0.0.1:59999", max_retries=1)
    res = conn.export_invoice({"id": 7, "invoice_number": "T-7", "total": 500.0})
    assert res.status == "retry_failed"
    assert "unreachable" in res.message
