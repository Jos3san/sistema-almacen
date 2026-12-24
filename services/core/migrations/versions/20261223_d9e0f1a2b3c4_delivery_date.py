"""orders.delivery_date: the day the customer expects the order (RF-44)

Optional: an order without a date leaves as soon as possible.

Revision ID: d9e0f1a2b3c4
Revises: c8d9e0f1a2b3
Create Date: 2026-12-23 21:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "d9e0f1a2b3c4"
down_revision: str | Sequence[str] | None = "c8d9e0f1a2b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column, empty in the existing orders."""
    op.add_column("orders", sa.Column("delivery_date", sa.Date()))


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("orders", "delivery_date")
