"""Add multi-tenancy, 3-way match, vendor memory, integrations, and hash-chain columns.

Revision ID: 002_milestone_upgrade
Revises: 001_initial_schema
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision: str = "002_milestone_upgrade"
down_revision: str | None = "001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    vec_type = Vector(384) if bind.dialect.name == "postgresql" else sa.JSON()

    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False, unique=True),
        sa.Column("plan", sa.String(length=32), nullable=False, server_default="free"),
        sa.Column("monthly_invoice_limit", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("billing_provider", sa.String(length=32), nullable=False, server_default="razorpay"),
        sa.Column("subscription_status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("grn_number", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "po_id",
            sa.Integer(),
            sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("received_amount", sa.Float(), nullable=False),
        sa.Column("received_date", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "vendor_corrections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("vendor_id", sa.Integer(), sa.ForeignKey("vendors.id", ondelete="CASCADE"), nullable=True),
        sa.Column("vendor_gstin", sa.String(length=32), nullable=True),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_name", sa.String(length=64), nullable=False),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("corrected_value", sa.Text(), nullable=False),
        sa.Column("embedding", vec_type, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "integration_configs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("credentials_enc", sa.Text(), nullable=True),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "usage_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("invoice_id", sa.Integer(), sa.ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    for tbl in ("users", "vendors", "purchase_orders", "invoices", "system_settings"):
        op.add_column(
            tbl,
            sa.Column("organization_id", sa.Integer(), nullable=False, server_default="1"),
        )

    op.add_column("vendors", sa.Column("early_pay_discount_pct", sa.Float(), nullable=False, server_default="0"))
    op.add_column("vendors", sa.Column("payment_terms_days", sa.Integer(), nullable=False, server_default="30"))

    op.add_column("invoices", sa.Column("grn_number", sa.String(length=64), nullable=True))
    op.add_column("invoices", sa.Column("three_way_match", sa.JSON(), nullable=True))
    op.add_column("invoices", sa.Column("model_used", sa.String(length=64), nullable=True))

    op.add_column("audit_logs", sa.Column("model_name", sa.String(length=64), nullable=True))
    op.add_column("audit_logs", sa.Column("prev_hash", sa.String(length=64), nullable=True))
    op.add_column("audit_logs", sa.Column("entry_hash", sa.String(length=64), nullable=True))

    op.add_column("system_settings", sa.Column("po_tolerance_pct", sa.Float(), nullable=False, server_default="5.0"))


def downgrade() -> None:
    op.drop_table("usage_events")
    op.drop_table("integration_configs")
    op.drop_table("vendor_corrections")
    op.drop_table("goods_receipts")
    op.drop_table("organizations")
