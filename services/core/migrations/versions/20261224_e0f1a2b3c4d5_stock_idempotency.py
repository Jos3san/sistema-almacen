"""receipts, transfers and adjustments: idempotency_key, so a retry never moves stock twice

Empty in the existing rows and in the initial inventory, which can only be loaded once.

Revision ID: e0f1a2b3c4d5
Revises: d9e0f1a2b3c4
Create Date: 2026-12-24 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "e0f1a2b3c4d5"
down_revision: str | Sequence[str] | None = "d9e0f1a2b3c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("receipts", "transfers", "adjustments")


def upgrade() -> None:
    """Add the column; the UNIQUE lets only one of two identical requests in."""
    for table in _TABLES:
        op.add_column(table, sa.Column("idempotency_key", sa.Uuid(), unique=True))


def downgrade() -> None:
    """Remove the column."""
    for table in _TABLES:
        op.drop_column(table, "idempotency_key")
