"""permission payment.correct for negative payments (orders, decision 5 of docs/09)

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-12-07 18:00:00
"""

from collections.abc import Sequence

from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "d5e6f7a8b9c0"
down_revision: str | Sequence[str] | None = "c4d5e6f7a8b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the permission and give it to the owner's profile only."""
    op.execute(
        "INSERT INTO permissions (code, description) VALUES "
        "('payment.correct', 'Corregir pagos y devolver dinero (pago negativo)')"
    )
    op.execute(
        "INSERT INTO profile_permissions (profile_code, permission_code) "
        "VALUES ('owner', 'payment.correct')"
    )


def downgrade() -> None:
    """Remove the permission from every user and profile, then the permission itself."""
    op.execute("DELETE FROM user_permissions WHERE permission_code = 'payment.correct'")
    op.execute("DELETE FROM profile_permissions WHERE permission_code = 'payment.correct'")
    op.execute("DELETE FROM permissions WHERE code = 'payment.correct'")
