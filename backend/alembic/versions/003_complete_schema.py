"""Sync remaining tables and INR paise/compliance columns with ORM models.

Revision ID: 003_complete_schema
Revises: 002_milestone_upgrade
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "003_complete_schema"
down_revision: str | None = "002_milestone_upgrade"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add_column_if_missing(
    table_name: str,
    existing_cols: set[str],
    column: sa.Column[object],
) -> None:
    """Add column only when not already present."""
    if column.name not in existing_cols:
        op.add_column(table_name, column)


def upgrade() -> None:
    """Create missing milestone 3-7 tables and columns idempotently."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    if "user_activity_logs" not in existing_tables:
        op.create_table(
            "user_activity_logs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=512), nullable=True),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_user_activity_logs_organization_id", "user_activity_logs", ["organization_id"])
        op.create_index("ix_user_activity_logs_user_id", "user_activity_logs", ["user_id"])
        op.create_index("ix_user_activity_logs_email", "user_activity_logs", ["email"])
        op.create_index("ix_user_activity_logs_event_type", "user_activity_logs", ["event_type"])

    if "approval_slabs" not in existing_tables:
        op.create_table(
            "approval_slabs",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("min_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("max_amount_paise", sa.BigInteger(), nullable=True),
            sa.Column("required_role", sa.String(length=32), nullable=False, server_default="accountant"),
            sa.Column("sla_hours", sa.Integer(), nullable=False, server_default="24"),
            sa.Column("delegate_to_email", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_approval_slabs_organization_id", "approval_slabs", ["organization_id"])

    if "gstr2b_records" not in existing_tables:
        op.create_table(
            "gstr2b_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("supplier_gstin", sa.String(length=15), nullable=False),
            sa.Column("invoice_number", sa.String(length=128), nullable=False),
            sa.Column("invoice_date", sa.String(length=32), nullable=True),
            sa.Column("taxable_value_paise", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("tax_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("total_paise", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("return_period", sa.String(length=16), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_gstr2b_records_organization_id", "gstr2b_records", ["organization_id"])
        op.create_index("ix_gstr2b_records_supplier_gstin", "gstr2b_records", ["supplier_gstin"])
        op.create_index("ix_gstr2b_records_invoice_number", "gstr2b_records", ["invoice_number"])

    if "billing_plans" not in existing_tables:
        op.create_table(
            "billing_plans",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("code", sa.String(length=32), nullable=False, unique=True),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("monthly_price_paise", sa.Integer(), nullable=False),
            sa.Column("monthly_invoice_limit", sa.Integer(), nullable=False),
            sa.Column("gst_rate_pct", sa.Float(), nullable=False, server_default="18.0"),
        )
        op.create_index("ix_billing_plans_code", "billing_plans", ["code"])

    if "billing_invoices" not in existing_tables:
        op.create_table(
            "billing_invoices",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "organization_id",
                sa.Integer(),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("invoice_number", sa.String(length=64), nullable=False, unique=True),
            sa.Column("plan_code", sa.String(length=32), nullable=False),
            sa.Column("sac_code", sa.String(length=16), nullable=False, server_default="998314"),
            sa.Column("base_amount_paise", sa.Integer(), nullable=False),
            sa.Column("gst_rate_pct", sa.Float(), nullable=False, server_default="18.0"),
            sa.Column("gst_amount_paise", sa.Integer(), nullable=False),
            sa.Column("total_paise", sa.Integer(), nullable=False),
            sa.Column("provider", sa.String(length=32), nullable=False, server_default="razorpay"),
            sa.Column("payment_ref", sa.String(length=128), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_billing_invoices_organization_id", "billing_invoices", ["organization_id"])

    if "audit_logs" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("audit_logs")}
        _add_column_if_missing(
            "audit_logs",
            cols,
            sa.Column("cost_inr", sa.Numeric(precision=12, scale=4), nullable=False, server_default="0.0000"),
        )

    if "invoice_line_items" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("invoice_line_items")}
        _add_column_if_missing("invoice_line_items", cols, sa.Column("hsn_sac", sa.String(length=16), nullable=True))
        _add_column_if_missing(
            "invoice_line_items",
            cols,
            sa.Column("rate_paise", sa.BigInteger(), nullable=False, server_default="0"),
        )
        _add_column_if_missing(
            "invoice_line_items",
            cols,
            sa.Column("amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
        )

    if "system_settings" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("system_settings")}
        _add_column_if_missing(
            "system_settings",
            cols,
            sa.Column("max_auto_approve_paise", sa.BigInteger(), nullable=False, server_default="10000000"),
        )

    if "vendors" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("vendors")}
        _add_column_if_missing(
            "vendors",
            cols,
            sa.Column("is_msme", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        _add_column_if_missing("vendors", cols, sa.Column("udyam_number", sa.String(length=32), nullable=True))
        _add_column_if_missing("vendors", cols, sa.Column("bank_account_number", sa.String(length=64), nullable=True))
        _add_column_if_missing("vendors", cols, sa.Column("bank_account_enc", sa.Text(), nullable=True))
        _add_column_if_missing("vendors", cols, sa.Column("bank_ifsc", sa.String(length=16), nullable=True))
        _add_column_if_missing("vendors", cols, sa.Column("upi_id", sa.String(length=128), nullable=True))
        _add_column_if_missing(
            "vendors",
            cols,
            sa.Column("risk_score", sa.Integer(), nullable=False, server_default="10"),
        )

    if "invoices" in existing_tables:
        cols = {c["name"] for c in insp.get_columns("invoices")}
        for col in [
            sa.Column("buyer_gstin", sa.String(length=32), nullable=True),
            sa.Column("place_of_supply", sa.String(length=64), nullable=True),
            sa.Column("exchange_rate", sa.Numeric(precision=12, scale=6), nullable=False, server_default="1.000000"),
            sa.Column("exchange_rate_source", sa.String(length=64), nullable=True),
            sa.Column("exchange_rate_date", sa.String(length=32), nullable=True),
            sa.Column("subtotal_paise", sa.BigInteger(), nullable=True),
            sa.Column("cgst_paise", sa.BigInteger(), nullable=True),
            sa.Column("sgst_paise", sa.BigInteger(), nullable=True),
            sa.Column("igst_paise", sa.BigInteger(), nullable=True),
            sa.Column("cess_paise", sa.BigInteger(), nullable=True),
            sa.Column("tcs_paise", sa.BigInteger(), nullable=True),
            sa.Column("round_off_paise", sa.BigInteger(), nullable=True),
            sa.Column("total_paise", sa.BigInteger(), nullable=True),
            sa.Column("inr_total_paise", sa.BigInteger(), nullable=True),
            sa.Column("bank_details", sa.JSON(), nullable=True),
            sa.Column("bank_details_enc", sa.Text(), nullable=True),
            sa.Column("irn", sa.String(length=128), nullable=True),
            sa.Column("eway_bill_number", sa.String(length=32), nullable=True),
            sa.Column("qr_present", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("tds_section", sa.String(length=16), nullable=True),
            sa.Column("tds_amount_paise", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("net_payable_paise", sa.BigInteger(), nullable=True),
            sa.Column("gstr2b_status", sa.String(length=32), nullable=False, server_default="pending"),
            sa.Column("itc_at_risk_paise", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("compliance_results", sa.JSON(), nullable=True),
        ]:
            _add_column_if_missing("invoices", cols, col)


def downgrade() -> None:
    """Drop milestone 3-7 additions."""
    op.drop_table("billing_invoices")
    op.drop_table("billing_plans")
    op.drop_table("gstr2b_records")
    op.drop_table("approval_slabs")
    op.drop_table("user_activity_logs")
