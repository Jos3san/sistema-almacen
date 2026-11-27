"""customers

Revision ID: 5e0eb08f0459
Revises: b7c1d2e3f4a5
Create Date: 2026-11-25 17:27:32.698285
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "5e0eb08f0459"
down_revision: str | Sequence[str] | None = "b7c1d2e3f4a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this change to the schema."""
    op.create_table(
        "customers",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("document_type", sa.String(3)),
        sa.Column("document_number", sa.String(15)),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("address", sa.String(250)),
        sa.Column("phone", sa.String(20)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "document_type IN ('DNI', 'RUC', 'CE')", name="customer_document_type_valid"
        ),
        sa.CheckConstraint(
            "(document_type IS NULL) = (document_number IS NULL)",
            name="customer_document_complete",
        ),
        sa.CheckConstraint(
            "document_type <> 'DNI' OR document_number ~ '^[0-9]{8}$'", name="customer_dni_format"
        ),
        sa.CheckConstraint(
            "document_type <> 'RUC' OR document_number ~ '^[0-9]{11}$'", name="customer_ruc_format"
        ),
        sa.UniqueConstraint("document_type", "document_number", name="uq_customers_document"),
    )
    op.create_index("ix_customers_name", "customers", [sa.text("lower(name) text_pattern_ops")])


def downgrade() -> None:
    """Undo this change."""
    op.drop_index("ix_customers_name", table_name="customers")
    op.drop_table("customers")
