"""Export all ORM models so Alembic and SQLAlchemy metadata discover them."""

from app.models.activity import ApprovalSlab, UserActivityLog
from app.models.audit_log import AuditLog
from app.models.goods_receipt import GoodsReceipt
from app.models.gstr2b import GSTR2BRecord
from app.models.integration import IntegrationConfig
from app.models.invoice import Invoice, InvoiceLineItem, InvoiceStatus
from app.models.organization import BillingInvoice, BillingPlan, Organization, UsageEvent
from app.models.purchase_order import PurchaseOrder
from app.models.settings import SystemSettings
from app.models.user import User, UserRole
from app.models.vendor import Vendor
from app.models.vendor_correction import VendorCorrection

__all__ = [
    "ApprovalSlab",
    "AuditLog",
    "UserActivityLog",
    "BillingInvoice",
    "BillingPlan",
    "GoodsReceipt",
    "GSTR2BRecord",
    "IntegrationConfig",
    "Invoice",
    "InvoiceLineItem",
    "InvoiceStatus",
    "Organization",
    "PurchaseOrder",
    "SystemSettings",
    "UsageEvent",
    "User",
    "UserRole",
    "Vendor",
    "VendorCorrection",
]
