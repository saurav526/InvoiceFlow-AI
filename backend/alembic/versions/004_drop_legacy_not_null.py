"""Make legacy float rate/amount columns on invoice_line_items nullable.

Revision ID: 004_drop_legacy_not_null
Revises: 003_complete_schema
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "004_drop_legacy_not_null"
down_revision: str | None = "003_complete_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop NOT NULL constraints from legacy rate/amount columns if present."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "invoice_line_items" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("invoice_line_items")}
    with op.batch_alter_table("invoice_line_items") as batch_op:
        if "rate" in cols:
            batch_op.alter_column("rate", existing_type=sa.Numeric(14, 2), nullable=True)
        if "amount" in cols:
            batch_op.alter_column("amount", existing_type=sa.Numeric(14, 2), nullable=True)


def downgrade() -> None:
    """No-op downgrade."""
