"""orders: each line keeps the price tiers it was priced with (docs/03 rule 6)

Closing shortages re-prices a line by what the customer takes (decision 2 of
orders). It must use the tiers agreed in the order, not the catalog of that day:
if the owner raised prices in between, the customer would pay the new price.

Revision ID: b7c8d9e0f1a2
Revises: 9a1b2c3d4e5f
Create Date: 2026-12-08 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

# Revision identifiers, used by Alembic.
revision: str = "b7c8d9e0f1a2"
down_revision: str | Sequence[str] | None = "9a1b2c3d4e5f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add order_lines.price_tiers; lines created before keep their price as it is."""
    op.add_column(
        "order_lines",
        sa.Column("price_tiers", JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False),
    )


def downgrade() -> None:
    """Remove the column."""
    op.drop_column("order_lines", "price_tiers")
