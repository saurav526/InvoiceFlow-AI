"""Unit and API tests for GSP live GSTIN, E-Invoice IRP, and GSTR-2B sync."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import *  # noqa: F401, F403
from app.models.invoice import Invoice, InvoiceStatus
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.services.auth import create_access_token, hash_password
from app.services.gsp import GSPClient


def test_gsp_verify_gstin_sandbox_states() -> None:
    client = GSPClient()

    active = client.verify_gstin("27AABCU9603R1ZP")
    assert active["valid"] is True
    assert active["status"] == "Active"
    assert active["state_name"] == "Maharashtra"
    assert active["filing_compliance_score"] >= 90

    cancelled = client.verify_gstin("27CANCE9603R1ZP")
    assert cancelled["valid"] is False
    assert cancelled["status"] == "Cancelled"

    suspended = client.verify_gstin("29SUSPE1234R1Z5")
    assert suspended["valid"] is False
    assert suspended["status"] == "Suspended"

    invalid = client.verify_gstin("BADGSTIN")
    assert invalid["valid"] is False
    assert invalid["status"] == "Invalid"


def test_gsp_verify_einvoice_irn_sandbox() -> None:
    client = GSPClient()

    valid_irn = "a" * 64
    res_ok = client.verify_einvoice_irn(
        valid_irn,
        vendor_gstin="27AABCU9603R1ZP",
        invoice_number="INV-1",
    )
    assert res_ok["valid"] is True
    assert res_ok["status"] == "ACT"
    assert res_ok["qr_verified"] is True
    assert res_ok["ack_no"] is not None

    cancelled_irn = "0" * 64
    res_cnl = client.verify_einvoice_irn(cancelled_irn)
    assert res_cnl["valid"] is False
    assert res_cnl["status"] == "CNL"

    bad_irn = "not-a-64-char-hex-irn"
    res_bad = client.verify_einvoice_irn(bad_irn)
    assert res_bad["valid"] is False
    assert res_bad["status"] == "INVALID"


def _make_test_client() -> tuple[TestClient, sessionmaker[Session]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_db():  # type: ignore[no-untyped-def]
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), TestingSession


def test_gsp_api_endpoints_and_gstr2b_sync() -> None:
    client, SessionMaker = _make_test_client()
    db_session = SessionMaker()
    try:
        org = Organization(id=1, name="Acme", slug="acme", plan="pro", monthly_invoice_limit=100)
        db_session.add(org)
        db_session.flush()

        user = User(
            organization_id=1,
            email="acc@acme.in",
            hashed_password=hash_password("pass123"),
            full_name="Accountant",
            role=UserRole.ACCOUNTANT.value,
        )
        db_session.add(user)
        db_session.flush()

        inv = Invoice(
            organization_id=1,
            original_filename="inv.pdf",
            file_path="/tmp/inv.pdf",
            file_hash="gsp_hash_1",
            mime_type="application/pdf",
            status=InvoiceStatus.APPROVED.value,
            vendor_gstin="27AABCU9603R1ZP",
            buyer_gstin="27AAACI1234A1Z5",
            invoice_number="INV-GSP-01",
            subtotal_paise=1000000,
            cgst_paise=90000,
            sgst_paise=90000,
            igst_paise=0,
            total_paise=1180000,
        )
        db_session.add(inv)
        db_session.commit()
        inv_id = inv.id

        token = create_access_token(user.email, user.role)
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Live GSTIN verify endpoint
        r_gstin = client.get("/api/compliance/gstin/27AABCU9603R1ZP/verify", headers=headers)
        assert r_gstin.status_code == 200
        assert r_gstin.json()["status"] == "Active"

        # 2. E-Invoice IRP verify endpoint (persists onto invoice)
        r_irn = client.post(
            "/api/compliance/einvoice/verify",
            json={"irn": "b" * 64, "invoice_id": inv_id},
            headers=headers,
        )
        assert r_irn.status_code == 200
        assert r_irn.json()["status"] == "ACT"
        db_session.expire_all()
        refreshed = db_session.get(Invoice, inv_id)
        assert refreshed is not None
        assert refreshed.qr_present is True
        irp_res = (refreshed.compliance_results or {}).get("irp_verification", {})
        assert irp_res.get("status") == "ACT"

        # 3. GSTR-2B auto-sync endpoint
        r_sync = client.post(
            "/api/compliance/gstr2b/sync",
            json={"return_period": "122026"},
            headers=headers,
        )
        assert r_sync.status_code == 200
        body = r_sync.json()
        assert body["source"] == "gsp_sandbox"
        assert body["return_period"] == "122026"
        assert body["matched_count"] == 1
        assert body["itc_at_risk_paise"] == 0
    finally:
        db_session.close()
        app.dependency_overrides.clear()
