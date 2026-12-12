"""Unit tests for Milestone 3: 3-way matching, cash-flow forecasting, and WhatsApp ingestion."""

import base64
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.agents.validation import run_three_way_match
from app.ml.forecaster import build_cash_flow_forecast
from app.models.goods_receipt import GoodsReceipt
from app.models.invoice import Invoice, InvoiceStatus
from app.models.purchase_order import PurchaseOrder
from app.models.vendor import Vendor
from app.services.channels import ingest_whatsapp_payload


def test_three_way_match_passes_and_catches_mismatch(db_session: Session) -> None:
    vendor = Vendor(
        name="Zoho Corp",
        gstin="33AAACZ1234A1Z5",
        early_pay_discount_pct=2.0,
    )
    db_session.add(vendor)
    db_session.commit()
    db_session.refresh(vendor)

    po = PurchaseOrder(
        po_number="PO-3W-001",
        vendor_id=vendor.id,
        expected_amount=10000.0,
    )
    db_session.add(po)
    db_session.commit()
    db_session.refresh(po)

    # Missing GRN fails 3-way match
    ok_missing, detail_missing = run_three_way_match(
        db=db_session,
        po_number="PO-3W-001",
        vendor_id=vendor.id,
        total_paise=1000000,
    )
    assert ok_missing is False
    assert detail_missing["status"] == "missing_grn"

    # Add GRN
    grn = GoodsReceipt(
        grn_number="GRN-3W-001",
        po_id=po.id,
        received_amount=10000.0,
        received_date="2026-12-01",
    )
    db_session.add(grn)
    db_session.commit()

    ok_match, detail_match = run_three_way_match(
        db=db_session,
        po_number="PO-3W-001",
        vendor_id=vendor.id,
        total_paise=1020000,  # within 5%
    )
    assert ok_match is True
    assert detail_match["status"] == "matched"

    ok_over, detail_over = run_three_way_match(
        db=db_session,
        po_number="PO-3W-001",
        vendor_id=vendor.id,
        total_paise=1200000,  # >5% over GRN
    )
    assert ok_over is False
    assert detail_over["status"] == "mismatch"


def test_cash_flow_forecast_and_early_pay_suggestions(db_session: Session) -> None:
    vendor = Vendor(
        name="FastPay Vendor",
        gstin="27AABCU9603R1ZP",
        early_pay_discount_pct=2.5,
    )
    db_session.add(vendor)
    db_session.commit()
    db_session.refresh(vendor)

    due = (date.today() + timedelta(days=10)).isoformat()
    inv = Invoice(
        original_filename="cf.pdf",
        file_path="/tmp/cf.pdf",
        file_hash="cf_hash_1",
        mime_type="application/pdf",
        status=InvoiceStatus.APPROVED.value,
        vendor_id=vendor.id,
        vendor_name=vendor.name,
        invoice_number="CF-001",
        due_date=due,
        total_paise=5000000,
    )
    db_session.add(inv)
    db_session.commit()

    forecast = build_cash_flow_forecast(db=db_session, weeks=4, weekly_budget_limit=40000.0)
    assert forecast["total_upcoming_payables"] == 50000.0
    assert len(forecast["crunch_weeks"]) >= 1
    assert any(s["recommendation"] == "pay_early" for s in forecast["suggestions"])


def test_whatsapp_webhook_ingests_image(db_session: Session) -> None:
    b64 = base64.b64encode(b"fake-jpg-bytes").decode("ascii")
    res = ingest_whatsapp_payload(
        db=db_session,
        payload={
            "filename": "wa_inv.jpg",
            "mime_type": "image/jpeg",
            "data_base64": b64,
        },
    )
    assert len(res) == 1
    assert res[0].original_filename == "wa_inv.jpg"
