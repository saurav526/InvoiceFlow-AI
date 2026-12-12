"""Seed demo orgs, users, Indian GST vendors, POs, GRNs, settings, and sample invoices."""

from decimal import Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.decision import get_or_create_settings  # noqa: E402
from app.agents.validation import compute_gstin_check_digit  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models.goods_receipt import GoodsReceipt  # noqa: E402
from app.models.invoice import Invoice, InvoiceLineItem, InvoiceStatus  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.purchase_order import PurchaseOrder  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402
from app.models.vendor import Vendor  # noqa: E402
from app.services.audit import record_audit_log  # noqa: E402
from app.services.auth import hash_password  # noqa: E402
from app.services.embeddings import compute_text_embedding  # noqa: E402


def _gstin(state: str, pan: str) -> str:
    prefix = f"{state}{pan}1Z"
    return prefix + compute_gstin_check_digit(prefix)


def seed() -> None:
    """Populate database with idempotent multi-tenant demo data."""
    db = SessionLocal()
    try:
        # 1. Organizations
        org1 = db.get(Organization, 1)
        if org1 is None:
            org1 = Organization(
                id=1,
                name="Acme India Pvt Ltd",
                slug="acme-india",
                plan="pro",
                monthly_invoice_limit=1000,
            )
            db.add(org1)
        org2 = db.get(Organization, 2)
        if org2 is None:
            org2 = Organization(
                id=2,
                name="Bharat Retail LLP",
                slug="bharat-retail",
                plan="free",
                monthly_invoice_limit=50,
            )
            db.add(org2)
        db.commit()

        get_or_create_settings(db)

        # 2. Users across both orgs
        demo_users = [
            ("admin@invoiceflow.in", "admin123", "Aarav Sharma", UserRole.ADMIN.value, 1),
            ("accountant@invoiceflow.in", "accountant123", "Priya Nair", UserRole.ACCOUNTANT.value, 1),
            ("viewer@invoiceflow.in", "viewer123", "Rohan Verma", UserRole.VIEWER.value, 1),
            ("accountant@bharatretail.in", "bharat123", "Kavya Iyer", UserRole.ACCOUNTANT.value, 2),
        ]
        for email, pwd, name, role, org_id in demo_users:
            if db.query(User).filter(User.email == email).first() is None:
                db.add(
                    User(
                        organization_id=org_id,
                        email=email,
                        hashed_password=hash_password(pwd),
                        full_name=name,
                        role=role,
                    )
                )
        db.commit()

        # 3. Vendors for Org 1
        vendor_specs = [
            ("Zoho Technologies Pvt Ltd", _gstin("33", "AAACZ1234A"), "billing@zohocorp.com", "SaaS", 2.0),
            ("Razorpay Software Pvt Ltd", _gstin("29", "AAECR5678B"), "ar@razorpay.com", "FinTech", 0.0),
            ("Delhivery Logistics Ltd", _gstin("07", "AABCD3456D"), "accounts@delhivery.com", "Logistics", 1.5),
            ("BlueDart Express Ltd", _gstin("27", "AAACB7890E"), "billing@bluedart.com", "Logistics", 0.0),
        ]
        vendors: list[Vendor] = []
        for name, gstin, email, cat, disc in vendor_specs:
            v = db.query(Vendor).filter(Vendor.gstin == gstin).first()
            if v is None:
                v = Vendor(
                    organization_id=1,
                    name=name,
                    gstin=gstin,
                    email=email,
                    category=cat,
                    early_pay_discount_pct=disc,
                    embedding=compute_text_embedding(f"{name} {gstin} {cat}"),
                )
                db.add(v)
                db.commit()
                db.refresh(v)
            vendors.append(v)

        # 4. PO + GRN for 3-way match
        po = db.query(PurchaseOrder).filter(PurchaseOrder.po_number == "PO-2026-101").first()
        if po is None:
            po = PurchaseOrder(
                organization_id=1,
                po_number="PO-2026-101",
                vendor_id=vendors[0].id,
                expected_amount=25000.0,
                currency="INR",
                status="open",
            )
            db.add(po)
            db.commit()
            db.refresh(po)

        if db.query(GoodsReceipt).filter(GoodsReceipt.grn_number == "GRN-2026-101").first() is None:
            db.add(
                GoodsReceipt(
                    grn_number="GRN-2026-101",
                    po_id=po.id,
                    received_amount=25000.0,
                    received_date="2026-12-01",
                    notes="Full annual SaaS seat delivery verified",
                )
            )
            db.commit()

        # 5. Seed 10 historical exported invoices for vendor[0] (IsolationForest baseline)
        for i in range(1, 11):
            fhash = f"seed_hist_{i}"
            if db.query(Invoice).filter(Invoice.file_hash == fhash).first() is None:
                sub_paise = (18000 + (i * 500)) * 100
                cgst_paise = (sub_paise * 9) // 100
                sgst_paise = (sub_paise * 9) // 100
                tot_paise = sub_paise + cgst_paise + sgst_paise
                inv = Invoice(
                    organization_id=1,
                    original_filename=f"zoho_hist_{i}.pdf",
                    file_path=f"/app/uploads/zoho_hist_{i}.pdf",
                    file_hash=fhash,
                    mime_type="application/pdf",
                    status=InvoiceStatus.EXPORTED.value,
                    vendor_id=vendors[0].id,
                    vendor_name=vendors[0].name,
                    vendor_gstin=vendors[0].gstin,
                    invoice_number=f"ZOH-2026-{100 + i}",
                    invoice_date=f"2026-11-{i:02d}",
                    due_date=f"2026-12-{10 + i:02d}",
                    currency="INR",
                    subtotal_paise=sub_paise,
                    cgst_paise=cgst_paise,
                    sgst_paise=sgst_paise,
                    igst_paise=0,
                    total_paise=tot_paise,
                    inr_total_paise=tot_paise,
                    model_used="gemini-2.5-flash",
                    validation_results={"all_passed": True},
                    anomaly_score=Decimal("0.1200"),
                    anomaly_explanation="Consistent with monthly SaaS subscription spend.",
                    export_status="exported",
                )
                inv.line_items.append(
                    InvoiceLineItem(
                        hsn_sac="998314",
                        description="Zoho One Annual Seat License",
                        qty=Decimal("1"),
                        rate_paise=sub_paise,
                        tax_percent=Decimal("18.00"),
                        amount_paise=sub_paise,
                    )
                )
                db.add(inv)
                db.commit()
                db.refresh(inv)
                record_audit_log(
                    db=db,
                    invoice_id=inv.id,
                    node_name="extraction",
                    inputs={"file": inv.original_filename},
                    outputs={"total_paise": tot_paise},
                    latency_ms=420.0,
                    token_count=650,
                    cost_usd=0.00021,
                    cost_inr=0.0179,
                    model_name="gemini-2.5-flash",
                )
        print("Seed completed successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
