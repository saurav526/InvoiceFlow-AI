"""Unit & API tests for Milestone 5: multi-tenant data isolation and usage/billing."""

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
from app.services.billing import check_org_quota, create_test_checkout, record_usage_event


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


def test_cross_tenant_isolation_no_leakage() -> None:
    client, SessionMaker = _make_test_client()
    try:
        db = SessionMaker()
        org_a = Organization(id=1, name="Org A", slug="org-a", plan="pro", monthly_invoice_limit=100)
        org_b = Organization(id=2, name="Org B", slug="org-b", plan="free", monthly_invoice_limit=50)
        db.add_all([org_a, org_b])
        db.commit()

        user_a = User(
            email="a@orga.in",
            hashed_password=hash_password("pw"),
            full_name="User A",
            role=UserRole.ACCOUNTANT.value,
            organization_id=1,
        )
        user_b = User(
            email="b@orgb.in",
            hashed_password=hash_password("pw"),
            full_name="User B",
            role=UserRole.ACCOUNTANT.value,
            organization_id=2,
        )
        db.add_all([user_a, user_b])
        db.commit()

        inv_a = Invoice(
            organization_id=1,
            original_filename="orga.pdf",
            file_path="/tmp/orga.pdf",
            file_hash="hash_org_a",
            mime_type="application/pdf",
            status=InvoiceStatus.APPROVED.value,
            vendor_name="Org A Vendor",
            total_paise=1000000,
        )
        db.add(inv_a)
        db.commit()
        db.refresh(inv_a)
        inv_a_id = inv_a.id
        db.close()

        token_a = create_access_token("a@orga.in", UserRole.ACCOUNTANT.value)
        token_b = create_access_token("b@orgb.in", UserRole.ACCOUNTANT.value)

        # User A sees Org A invoice
        resp_a = client.get("/api/invoices", headers={"Authorization": f"Bearer {token_a}"})
        assert resp_a.status_code == 200
        assert len(resp_a.json()) == 1

        # User B sees 0 invoices and gets 404 on Org A's invoice ID
        resp_b_list = client.get("/api/invoices", headers={"Authorization": f"Bearer {token_b}"})
        assert resp_b_list.status_code == 200
        assert resp_b_list.json() == []

        resp_b_detail = client.get(
            f"/api/invoices/{inv_a_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert resp_b_detail.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_usage_metering_and_plan_upgrade(db_session: Session) -> None:
    org = Organization(id=10, name="Metered Org", slug="metered", plan="free", monthly_invoice_limit=1)
    db_session.add(org)
    db_session.commit()

    check_org_quota(db_session, 10)
    record_usage_event(db_session, 10)

    # Now at 1/1 limit -> should raise 402
    try:
        check_org_quota(db_session, 10)
        raise AssertionError("Expected HTTPException 402")
    except Exception as exc:
        assert "402" in str(getattr(exc, "status_code", ""))

    checkout = create_test_checkout(db_session, 10, plan="growth", provider="razorpay")
    assert checkout["monthly_invoice_limit"] == 1000
    assert checkout["gst_rate_pct"] == 18.0
    assert checkout["gst_amount_paise"] == 89982
    assert checkout["total_paise"] == 589882
    check_org_quota(db_session, 10)
