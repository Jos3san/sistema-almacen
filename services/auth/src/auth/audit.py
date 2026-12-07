"""Insert-only record of who changed users and permissions (RF-23, RNF-05).

auth_app can only INSERT and SELECT this table. Passwords and their hashes are
never written here.
"""

from datetime import datetime
from typing import Any

from almacen_security import TokenClaims
from sqlalchemy import BigInteger, Identity, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from auth.db import Base


class AuditLog(Base):
    """One change: who, what, when, and the data before and after (same shape as core's)."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now())
    user_id: Mapped[str] = mapped_column(String(64))
    user_name: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(40))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


def record(
    session: Session,
    actor: TokenClaims,
    action: str,
    user_id: object,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Add one entry about a user, saved or discarded together with the change."""
    session.add(
        AuditLog(
            user_id=actor.user_id,
            user_name=actor.name,
            action=action,
            entity="user",
            entity_id=str(user_id),
            before=before,
            after=after,
        )
    )
