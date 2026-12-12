"""MockTally connector that writes Tally-compatible Purchase Voucher XML to /exports."""

import re
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import Element, SubElement, tostring

from app.config import get_settings
from app.connectors.base import AccountingConnector, ExportResult


class MockTallyConnector(AccountingConnector):
    """Writes TallyPrime-style XML import files for approved invoices."""

    def __init__(self, export_dir: Path | None = None) -> None:
        self._export_dir = export_dir or get_settings().export_path
        self._export_dir.mkdir(parents=True, exist_ok=True)

    def _build_tally_xml(self, payload: dict[str, Any]) -> bytes:
        envelope = Element("ENVELOPE")
        header = SubElement(envelope, "HEADER")
        SubElement(header, "TALLYREQUEST").text = "Import Data"

        body = SubElement(envelope, "BODY")
        import_data = SubElement(body, "IMPORTDATA")
        req_desc = SubElement(import_data, "REQUESTDESC")
        SubElement(req_desc, "REPORTNAME").text = "Vouchers"
        req_data = SubElement(import_data, "REQUESTDATA")

        tally_msg = SubElement(req_data, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
        voucher = SubElement(
            tally_msg,
            "VOUCHER",
            {"VCHTYPE": "Purchase", "ACTION": "Create"},
        )
        SubElement(voucher, "DATE").text = str(payload.get("invoice_date") or "").replace("-", "")
        SubElement(voucher, "VOUCHERNUMBER").text = str(payload.get("invoice_number") or "")
        SubElement(voucher, "PARTYLEDGERNAME").text = str(payload.get("vendor_name") or "")
        SubElement(voucher, "PARTYGSTIN").text = str(payload.get("vendor_gstin") or "")
        SubElement(voucher, "CURRENCY").text = str(payload.get("currency") or "INR")
        SubElement(voucher, "NARRATION").text = (
            f"InvoiceFlow AI auto-export for invoice {payload.get('invoice_number')}"
        )

        # Party ledger credit entry
        party_entry = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        SubElement(party_entry, "LEDGERNAME").text = str(payload.get("vendor_name") or "")
        SubElement(party_entry, "ISDEEMEDPOSITIVE").text = "No"
        SubElement(party_entry, "AMOUNT").text = f"{float(payload.get('total') or 0.0):.2f}"

        # Expense debit entry
        exp_entry = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        SubElement(exp_entry, "LEDGERNAME").text = "Purchase Account"
        SubElement(exp_entry, "ISDEEMEDPOSITIVE").text = "Yes"
        SubElement(exp_entry, "AMOUNT").text = f"-{float(payload.get('subtotal') or 0.0):.2f}"

        for tax_name, key in [("CGST", "cgst"), ("SGST", "sgst"), ("IGST", "igst")]:
            val = float(payload.get(key) or 0.0)
            if val > 0:
                tax_entry = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
                SubElement(tax_entry, "LEDGERNAME").text = f"Input {tax_name}"
                SubElement(tax_entry, "ISDEEMEDPOSITIVE").text = "Yes"
                SubElement(tax_entry, "AMOUNT").text = f"-{val:.2f}"

        return bytes(tostring(envelope, encoding="utf-8", xml_declaration=True))

    def export_invoice(self, invoice_payload: dict[str, Any]) -> ExportResult:
        invoice_id = invoice_payload.get("id", "unknown")
        raw_num = str(invoice_payload.get("invoice_number") or "NA")
        safe_num = re.sub(r"[^A-Za-z0-9_-]", "_", raw_num)
        filename = f"tally_invoice_{invoice_id}_{safe_num}.xml"
        target = self._export_dir / filename
        target.write_bytes(self._build_tally_xml(invoice_payload))
        return ExportResult(
            status="exported",
            connector_name="MockTally",
            export_path=str(target),
            external_id=f"TALLY-{invoice_id}-{safe_num}",
            message=f"Exported Tally XML to {filename}",
        )
