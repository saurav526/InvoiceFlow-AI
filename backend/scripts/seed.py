"""Seed demo users, Indian GST vendors, purchase orders, settings, and sample invoices."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.decision import get_or_create_settings  # noqa: E402
from app.agents.validation import compute_gstin_check_digit  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models.invoice import Invoice, InvoiceLineItem, InvoiceStatus  # noqa: E402
from app.models.purchase_order import PurchaseOrder  # noqa: E402
from app.models.user import User, UserRole  # noqa: E402
from app.models.vendor import Vendor  # noqa: E402
from app.services.auth import hash_password  # noqa: E402
from app.services.embeddings import compute_text_embedding  # noqa: E402


def _gstin(state: str, pan: str) -> str:
    prefix = f"{state}{pan}1Z"
    return prefix + compute_gstin_check_digit(prefix)


def seed() -> None:
    """Populate database with idempotent demo data."""
    db = SessionLocal()
    try:
        get_or_create_settings(db)

        demo_users = [
            ("admin@invoiceflow.in", "admin123", "Aarav Sharma", UserRole.ADMIN.value),
            ("accountant@invoiceflow.in", "accountant123", "Priya Nair", UserRole.ACCOUNTANT.value),
            ("viewer@invoiceflow.in", "viewer123", "Rohan Verma", UserRole.VIEWER.value),
        ]
        for email, pwd, name, role in demo_users:
            if db.query(User).filter(User.email == email).first() is None:
                db.add(
                    User(
                        email=email,
                        hashed_password=hash_password(pwd),
                        full_name=name,
                        role=role,
                    )
                )
        db.commit()

        vendor_specs = [
            ("Zoho Technologies Pvt Ltd", _gstin("33", "AAACZ1234A"), "billing@zohocorp.com", "SaaS"),
            ("Razorpay Software Pvt Ltd", _gstin("29", "AAECR5678B"), "ar@razorpay.com", "FinTech"),
            ("Delhivery Logistics Ltd", _gstin("07", "AABCD3456D"), "accounts@delhivery.com", "Logistics"),
            ("BlueDart Express Ltd", _gstin("27", "AAACB7890E"), "billing@bluedart.com", "Logistics"),
        ]
        vendors: list[Vendor] = []
        for name, gstin, email, cat in vendor_specs:
            v = db.query(Vendor).filter(Vendor.gstin == gstin).first()
            if v is None:
                v = Vendor(
                    name=name,
                    gstin=gstin,
                    email=email,
                    category=cat,
                    embedding=compute_text_embedding(f"{name} {gstin} {cat}"),
                )
                db.add(v)
                db.commit()
                db.refresh(v)
            vendors.append(v)

        if db.query(PurchaseOrder).filter(PurchaseOrder.po_number == "PO-2026-101").first() is None:
            db.add(
                PurchaseOrder(
                    po_number="PO-2026-101",
                    vendor_id=vendors[0].id,
                    expected_amount=25000.0,
                    currency="INR",
                    status="open",
                )
            )
            db.commit()

        # Seed 10 historical exported invoices for vendor[0] so IsolationForest is active
        for i in range(1, 11):
            fhash = f"seed_hist_{i}"
            if db.query(Invoice).filter(Invoice.file_hash == fhash).first() is None:
                sub = 18000.0 + (i * 500.0)
                cgst = round(sub * 0.09, 2)
                sgst = round(sub * 0.09, 2)
                tot = round(sub + cgst + sgst, 2)
                inv = Invoice(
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
                    due_date=f"2026-12-{i:02d}",
                    currency="INR",
                    subtotal=sub,
                    cgst=cgst,
                    sgst=sgst,
                    igst=0.0,
                    total=tot,
                    validation_results={"all_passed": True},
                    anomaly_score=0.12,
                    anomaly_explanation="Consistent with monthly SaaS subscription spend.",
                    export_status="exported",
                )
                inv.line_items.append(
                    InvoiceLineItem(
                        description="Zoho One Annual Seat License",
                        qty=1,
                        rate=sub,
                        tax_percent=18.0,
                        amount=sub,
                    )
                )
                db.add(inv)
        db.commit()
        print("Seed completed successfully.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
