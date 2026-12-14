"""GSP (GST Suvidha Provider) client for live GSTIN, E-Invoice IRP, and GSTR-2B sync."""

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from app.config import get_settings

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
IRN_REGEX = re.compile(r"^[0-9a-fA-F]{64}$")
RETURN_PERIOD_REGEX = re.compile(r"^(0[1-9]|1[0-2])[0-9]{4}$")

STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "19": "West Bengal",
    "21": "Odisha",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "27": "Maharashtra",
    "29": "Karnataka",
    "30": "Goa",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "36": "Telangana",
    "37": "Andhra Pradesh",
}


class GSPClient:
    """Adapter for GST Suvidha Provider APIs with deterministic sandbox fallback."""

    def __init__(self) -> None:
        settings = get_settings()
        self.provider = (settings.gsp_provider or "sandbox").strip().lower()
        self.base_url = (settings.gsp_base_url or "").rstrip("/")
        self.client_id = settings.gsp_client_id or ""
        self.client_secret = settings.gsp_client_secret or ""
        self.default_gstin = (settings.gsp_gstin or "").strip().upper()

    @property
    def is_live(self) -> bool:
        """Return True when configured for live HTTP GSP calls."""
        return self.provider == "http" and bool(self.base_url)

    def _headers(self) -> dict[str, str]:
        return {
            "X-GSP-Client-Id": self.client_id,
            "X-GSP-Client-Secret": self.client_secret,
            "Accept": "application/json",
        }

    def verify_gstin(self, gstin: str) -> dict[str, Any]:
        """Verify GSTIN registration status and filing compliance via GSP."""
        cleaned = (gstin or "").strip().upper()
        now_iso = datetime.now(UTC).isoformat()

        if not GSTIN_REGEX.match(cleaned):
            return {
                "gstin": cleaned,
                "valid": False,
                "status": "Invalid",
                "legal_name": None,
                "trade_name": None,
                "state_code": None,
                "state_name": None,
                "taxpayer_type": None,
                "einvoice_enabled": False,
                "filing_compliance_score": 0,
                "gstr1_last_filed": None,
                "source": "local_format_check",
                "verified_at": now_iso,
                "message": f"Invalid GSTIN format: {cleaned}",
            }

        if self.is_live:
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.get(
                        f"{self.base_url}/gst/taxpayer/{cleaned}",
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                status_val = str(data.get("status", "Active"))
                return {
                    "gstin": cleaned,
                    "valid": status_val.lower() == "active",
                    "status": status_val,
                    "legal_name": data.get("legal_name"),
                    "trade_name": data.get("trade_name") or data.get("legal_name"),
                    "state_code": cleaned[:2],
                    "state_name": STATE_CODES.get(cleaned[:2], "India"),
                    "taxpayer_type": data.get("taxpayer_type", "Regular"),
                    "einvoice_enabled": bool(data.get("einvoice_enabled", True)),
                    "filing_compliance_score": int(data.get("filing_compliance_score", 95)),
                    "gstr1_last_filed": data.get("gstr1_last_filed"),
                    "source": "gsp_live",
                    "verified_at": now_iso,
                    "message": f"GSP live status: {status_val}",
                }
            except Exception as exc:
                return {
                    "gstin": cleaned,
                    "valid": False,
                    "status": "Unavailable",
                    "legal_name": None,
                    "trade_name": None,
                    "state_code": cleaned[:2],
                    "state_name": STATE_CODES.get(cleaned[:2], "India"),
                    "taxpayer_type": None,
                    "einvoice_enabled": False,
                    "filing_compliance_score": 0,
                    "gstr1_last_filed": None,
                    "source": "gsp_live_error",
                    "verified_at": now_iso,
                    "message": f"GSP lookup failed: {exc}",
                }

        # Deterministic sandbox simulation
        pan_prefix = cleaned[2:7]
        if pan_prefix == "CANCE":
            status_val = "Cancelled"
            valid = False
            score = 0
            msg = "GSTIN is Cancelled on GST portal"
        elif pan_prefix == "SUSPE":
            status_val = "Suspended"
            valid = False
            score = 35
            msg = "GSTIN is Suspended — verify before releasing payment or claiming ITC"
        else:
            status_val = "Active"
            valid = True
            score = 96
            msg = "Active GSTIN with regular GSTR-1/3B filings"

        state_code = cleaned[:2]
        return {
            "gstin": cleaned,
            "valid": valid,
            "status": status_val,
            "legal_name": f"Registered Entity ({cleaned[2:12]})",
            "trade_name": f"Entity {cleaned[2:7]}",
            "state_code": state_code,
            "state_name": STATE_CODES.get(state_code, "India"),
            "taxpayer_type": "Regular",
            "einvoice_enabled": True,
            "filing_compliance_score": score,
            "gstr1_last_filed": "112026",
            "source": "gsp_sandbox",
            "verified_at": now_iso,
            "message": msg,
        }

    def verify_einvoice_irn(
        self,
        irn: str,
        vendor_gstin: str | None = None,
        invoice_number: str | None = None,
    ) -> dict[str, Any]:
        """Verify 64-character E-Invoice IRN against IRP via GSP."""
        cleaned_irn = (irn or "").strip().lower()
        now_iso = datetime.now(UTC).isoformat()

        if not IRN_REGEX.match(cleaned_irn):
            return {
                "irn": cleaned_irn,
                "valid": False,
                "status": "INVALID",
                "ack_no": None,
                "ack_dt": None,
                "seller_gstin": vendor_gstin,
                "doc_no": invoice_number,
                "qr_verified": False,
                "source": "local_format_check",
                "verified_at": now_iso,
                "message": "Invalid IRN format (expected 64-character hex string)",
            }

        if self.is_live:
            try:
                with httpx.Client(timeout=10.0) as client:
                    resp = client.get(
                        f"{self.base_url}/einvoice/irn/{cleaned_irn}",
                        headers=self._headers(),
                    )
                    resp.raise_for_status()
                    data = resp.json()
                status_val = str(data.get("status", "ACT")).upper()
                return {
                    "irn": cleaned_irn,
                    "valid": status_val == "ACT",
                    "status": status_val,
                    "ack_no": data.get("ack_no"),
                    "ack_dt": data.get("ack_dt"),
                    "seller_gstin": data.get("seller_gstin") or vendor_gstin,
                    "doc_no": data.get("doc_no") or invoice_number,
                    "qr_verified": status_val == "ACT",
                    "source": "gsp_live",
                    "verified_at": now_iso,
                    "message": f"IRP status: {status_val}",
                }
            except Exception as exc:
                return {
                    "irn": cleaned_irn,
                    "valid": False,
                    "status": "UNAVAILABLE",
                    "ack_no": None,
                    "ack_dt": None,
                    "seller_gstin": vendor_gstin,
                    "doc_no": invoice_number,
                    "qr_verified": False,
                    "source": "gsp_live_error",
                    "verified_at": now_iso,
                    "message": f"IRP lookup failed: {exc}",
                }

        # Deterministic sandbox simulation
        if cleaned_irn.startswith("00000000"):
            return {
                "irn": cleaned_irn,
                "valid": False,
                "status": "CNL",
                "ack_no": None,
                "ack_dt": None,
                "seller_gstin": vendor_gstin,
                "doc_no": invoice_number,
                "qr_verified": False,
                "source": "gsp_sandbox",
                "verified_at": now_iso,
                "message": "E-Invoice IRN was cancelled on IRP",
            }

        ack_num = str(int(hashlib.sha256(cleaned_irn.encode()).hexdigest()[:12], 16)).zfill(15)[:15]
        return {
            "irn": cleaned_irn,
            "valid": True,
            "status": "ACT",
            "ack_no": ack_num,
            "ack_dt": now_iso[:19].replace("T", " "),
            "seller_gstin": vendor_gstin,
            "doc_no": invoice_number,
            "qr_verified": True,
            "source": "gsp_sandbox",
            "verified_at": now_iso,
            "message": "E-Invoice IRN active and verified on IRP",
        }

    def fetch_gstr2b(
        self,
        gstin: str,
        return_period: str,
        org_invoices: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Fetch GSTR-2B B2B payload from GSP for a given GSTIN and return period (MMYYYY)."""
        period = (return_period or "").strip()
        if not RETURN_PERIOD_REGEX.match(period):
            raise ValueError("return_period must be in MMYYYY format (e.g., 122026)")

        target_gstin = (gstin or self.default_gstin or "27AAACI1234A1Z5").strip().upper()

        if self.is_live:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.base_url}/gst/gstr2b",
                    params={"gstin": target_gstin, "ret_period": period},
                    headers=self._headers(),
                )
                resp.raise_for_status()
                payload = resp.json()
            return {"source": "gsp_live", "payload": payload}

        # Sandbox mode: synthesize standard GST portal GSTR-2B structure from org invoices
        by_supplier: dict[str, list[dict[str, Any]]] = {}
        for inv in org_invoices or []:
            sup_gstin = str(inv.get("vendor_gstin") or "").strip().upper()
            inv_num = str(inv.get("invoice_number") or "").strip()
            if not sup_gstin or not inv_num:
                continue
            by_supplier.setdefault(sup_gstin, []).append(
                {
                    "inum": inv_num,
                    "dt": inv.get("invoice_date") or "2026-12-01",
                    "txval": float(inv.get("subtotal", 0.0)),
                    "cgst": float(inv.get("cgst", 0.0)),
                    "sgst": float(inv.get("sgst", 0.0)),
                    "igst": float(inv.get("igst", 0.0)),
                    "val": float(inv.get("total", 0.0)),
                }
            )

        b2b = [{"ctin": ctin, "inv": invs} for ctin, invs in by_supplier.items()]
        return {
            "source": "gsp_sandbox",
            "payload": {
                "data": {
                    "gstin": target_gstin,
                    "rtnprd": period,
                    "docdata": {"b2b": b2b},
                }
            },
        }
