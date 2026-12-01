"""suppliers

Revision ID: e127f580ea62
Revises: 5e0eb08f0459
Create Date: 2026-12-01 15:51:09.658044
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "e127f580ea62"
down_revision: str | Sequence[str] | None = "5e0eb08f0459"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the suppliers table (docs/09): the RUC has 11 digits and does not repeat."""
    op.create_table(
        "suppliers",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("ruc", sa.String(11), nullable=False),
        sa.Column("business_name", sa.String(200), nullable=False),
        sa.Column("contact", sa.String(120)),
        sa.Column("phone", sa.String(20)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("ruc ~ '^[0-9]{11}$'", name="supplier_ruc_format"),
        sa.UniqueConstraint("ruc", name="uq_suppliers_ruc"),
    )
    op.create_index(
        "ix_suppliers_business_name",
        "suppliers",
        [sa.text("lower(business_name) text_pattern_ops")],
    )


def downgrade() -> None:
    """Drop the suppliers table."""
    op.drop_index("ix_suppliers_business_name", table_name="suppliers")
    op.drop_table("suppliers")
