"""Unit & API tests for Milestone 4: signup/login/logout activity, slabs, payments, copilot SQL guard."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.copilot import validate_readonly_tenant_sql
from app.database import Base, get_db
from app.main import app
from app.models import *  # noqa: F401, F403
from app.models.activity import ApprovalSlab, UserActivityLog
from app.models.invoice import Invoice, InvoiceStatus
from app.models.organization import Organization


def _make_client() -> tuple[TestClient, sessionmaker[Session]]:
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


def test_signup_login_logout_activity_tracking() -> None:
    client, SessionMaker = _make_client()
    try:
        # 1. Sign up
        r_up = client.post(
            "/api/auth/signup",
            json={
                "email": "founder@startup.in",
                "password": "securepassword",
                "full_name": "Vikram Mehta",
                "organization_name": "Startup India Pvt Ltd",
            },
        )
        assert r_up.status_code == 201
        token = r_up.json()["access_token"]

        # 2. Failed login
        r_bad = client.post(
            "/api/auth/login",
            json={"email": "founder@startup.in", "password": "wrong"},
        )
        assert r_bad.status_code == 401

        # 3. Logout
        r_out = client.post(
            "/api/auth/logout",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r_out.status_code == 200

        # 4. Verify activity log recorded signup, login_failed, logout
        r_act = client.get(
            "/api/admin/activity",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r_act.status_code == 200
        events = [e["event_type"] for e in r_act.json()]
        assert "signup" in events
        assert "login_failed" in events
        assert "logout" in events
    finally:
        app.dependency_overrides.clear()


def test_neft_payment_batch_nets_out_tds() -> None:
    client, SessionMaker = _make_client()
    try:
        r_up = client.post(
            "/api/auth/signup",
            json={
                "email": "pay@acme.in",
                "password": "securepassword",
                "full_name": "Pay Admin",
                "organization_name": "Acme Pay",
            },
        )
        token = r_up.json()["access_token"]

        db = SessionMaker()
        inv = Invoice(
            organization_id=1,
            original_filename="p.pdf",
            file_path="/tmp/p.pdf",
            file_hash="pay_h1",
            mime_type="application/pdf",
            status=InvoiceStatus.APPROVED.value,
            vendor_name="Zoho Corp",
            invoice_number="PAY-001",
            total_paise=5900000,      # ₹59,000.00
            tds_section="194J",
            tds_amount_paise=500000,  # ₹5,000.00
            net_payable_paise=5400000,  # ₹54,000.00
            bank_details={"account_number": "11223344", "ifsc": "HDFC0001234", "upi_id": "zoho@hdfc"},
        )
        db.add(inv)
        db.commit()
        db.close()

        csv_resp = client.post(
            "/api/payments/batch/csv",
            json={"invoice_ids": []},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert csv_resp.status_code == 200
        assert "54000.00" in csv_resp.text
        assert "194J" in csv_resp.text
    finally:
        app.dependency_overrides.clear()


def test_copilot_sql_guard_blocks_unsafe_and_cross_tenant() -> None:
    ok_sql = validate_readonly_tenant_sql(
        "SELECT vendor_name, SUM(total_paise) FROM invoices WHERE organization_id = :org_id GROUP BY vendor_name;"
    )
    assert ok_sql.startswith("SELECT")

    for bad in [
        "DELETE FROM invoices WHERE organization_id = :org_id",
        "SELECT * FROM invoices",
        "SELECT * FROM invoices WHERE organization_id = :org_id; DROP TABLE users;",
    ]:
        try:
            validate_readonly_tenant_sql(bad)
            raise AssertionError(f"Should have rejected: {bad}")
        except ValueError:
            pass
