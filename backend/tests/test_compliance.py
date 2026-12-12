"""Unit tests for Milestone 3 India compliance: TDS, ITC 17(5), MSME 43B(h), Bank Fraud, GSTR-2B."""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.api.compliance import reconcile_gstr2b_for_org
from app.models.gstr2b import GSTR2BRecord
from app.models.invoice import Invoice, InvoiceStatus
from app.models.organization import Organization
from app.models.vendor import Vendor
from app.services.compliance import (
    check_bank_detail_change,
    check_itc_eligibility,
    check_msme_deadline,
    compute_tds,
)


def test_section_17_5_itc_blocked_credits() -> None:
    ok_saas, _ = check_itc_eligibility(["Cloud CRM Subscription"], ["998314"])
    assert ok_saas is True

    ok_food, reason = check_itc_eligibility(["Team lunch catering"], ["996331"])
    assert ok_food is False
    assert "17(5)" in reason


def test_tds_section_and_net_payable_paise() -> None:
    # 194J SaaS/Professional > ₹30,000
    tds = compute_tds(
        subtotal_paise=5000000,  # ₹50,000
        total_paise=5900000,     # ₹59,000
        vendor_category="SaaS",
        descriptions=["Annual CRM License"],
    )
    assert tds["tds_section"] == "194J"
    assert tds["tds_threshold_crossed"] is True
    assert tds["tds_amount_paise"] == 500000  # ₹5,000
    assert tds["net_payable_paise"] == 5400000  # ₹54,000

    # 194C Logistics
    tds_c = compute_tds(
        subtotal_paise=4000000,  # ₹40,000
        total_paise=4720000,
        vendor_category="Logistics",
        descriptions=["Freight services"],
    )
    assert tds_c["tds_section"] == "194C"
    assert tds_c["tds_amount_paise"] == 80000  # 2% = ₹800


def test_msme_45_day_deadline_alert() -> None:
    today = date(2026, 12, 12)
    inv_urgent = (today - timedelta(days=40)).isoformat()
    res_urgent = check_msme_deadline(True, inv_urgent, today=today)
    assert res_urgent["days_remaining"] == 5
    assert "URGENT" in str(res_urgent["alert"])

    inv_overdue = (today - timedelta(days=50)).isoformat()
    res_over = check_msme_deadline(True, inv_overdue, today=today)
    assert res_over["days_remaining"] == -5
    assert "OVERDUE" in str(res_over["alert"])


def test_bank_detail_change_fraud_alert() -> None:
    vendor = Vendor(
        name="Trusted Supplier",
        gstin="27AABCU9603R1ZP",
        bank_account_number="1234567890",
        bank_ifsc="HDFC0001234",
        upi_id="trusted@hdfcbank",
    )
    fraud, msg = check_bank_detail_change(
        vendor,
        {"account_number": "999988887777", "ifsc": "ICIC0009999", "upi_id": "fraud@icici"},
    )
    assert fraud is True
    assert "BANK FRAUD ALERT" in msg


def test_gstr2b_reconciliation_flags_missing_itc_at_risk(db_session: Session) -> None:
    org = Organization(id=1, name="Acme", slug="acme", plan="pro", monthly_invoice_limit=100)
    db_session.add(org)
    db_session.commit()

    inv_match = Invoice(
        organization_id=1,
        original_filename="m.pdf",
        file_path="/tmp/m.pdf",
        file_hash="2b_h1",
        mime_type="application/pdf",
        status=InvoiceStatus.APPROVED.value,
        vendor_gstin="33AAACZ1234A1Z2",
        invoice_number="INV-2B-1",
        cgst_paise=90000,
        sgst_paise=90000,
        igst_paise=0,
        total_paise=1180000,
    )
    inv_miss = Invoice(
        organization_id=1,
        original_filename="miss.pdf",
        file_path="/tmp/miss.pdf",
        file_hash="2b_h2",
        mime_type="application/pdf",
        status=InvoiceStatus.APPROVED.value,
        vendor_gstin="29AAECR5678B1Z1",
        invoice_number="INV-2B-MISSING",
        cgst_paise=0,
        sgst_paise=0,
        igst_paise=180000,
        total_paise=1180000,
    )
    db_session.add_all([inv_match, inv_miss])
    db_session.add(
        GSTR2BRecord(
            organization_id=1,
            supplier_gstin="33AAACZ1234A1Z2",
            invoice_number="INV-2B-1",
            total_paise=1180000,
        )
    )
    db_session.commit()

    summary = reconcile_gstr2b_for_org(db_session, organization_id=1, imported=1)
    assert summary["matched_count"] == 1
    assert summary["missing_in_2b_count"] == 1
    assert summary["itc_at_risk_paise"] == 180000
