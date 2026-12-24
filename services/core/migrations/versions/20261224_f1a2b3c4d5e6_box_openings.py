"""box_openings: notices that someone opened a closed box, for the owner to see

Insert-only, like the kardex: it says who did what. It never moves stock.

Revision ID: f1a2b3c4d5e6
Revises: e0f1a2b3c4d5
Create Date: 2026-12-24 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "f1a2b3c4d5e6"
down_revision: str | Sequence[str] | None = "e0f1a2b3c4d5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table; core_app may only add and read."""
    op.create_table(
        "box_openings",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "presentation_id", sa.BigInteger(), sa.ForeignKey("presentations.id"), nullable=False
        ),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False, unique=True),
        sa.Column(
            "opened_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("user_id", sa.String(64), nullable=False),
        sa.Column("user_name", sa.String(120), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_box_openings_quantity"),
    )
    op.create_index("ix_box_openings_opened_at", "box_openings", ["opened_at"])
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON box_openings FROM core_app")


def downgrade() -> None:
    """Remove the table."""
    op.drop_table("box_openings")
