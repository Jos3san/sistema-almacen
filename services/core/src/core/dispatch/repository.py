"""Database queries of the dispatch module. Rules live in the service."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from core.dispatch.models import Dispatch


def by_key(session: Session, key: UUID) -> Dispatch | None:
    """The dispatch created with this Idempotency-Key, if any."""
    return session.scalar(
        select(Dispatch)
        .where(Dispatch.idempotency_key == key)
        .options(selectinload(Dispatch.lines))
    )


def get(session: Session, dispatch_id: int) -> Dispatch | None:
    """A dispatch with its lines, without locking."""
    return session.scalar(
        select(Dispatch).where(Dispatch.id == dispatch_id).options(selectinload(Dispatch.lines))
    )


def lock(session: Session, dispatch_id: int) -> Dispatch | None:
    """Lock a dispatch and reload it with its lines. Always after its order (rule 11)."""
    return session.scalar(
        select(Dispatch)
        .where(Dispatch.id == dispatch_id)
        .options(selectinload(Dispatch.lines))
        .with_for_update(of=Dispatch)
        .execution_options(populate_existing=True)
    )


def list_dispatches(
    session: Session,
    status: str | None,
    order_id: int | None,
    courier_id: str | None,
    pending: bool,
    limit: int,
    offset: int,
) -> tuple[list[Dispatch], int]:
    """Dispatches with their lines, newest first, with optional filters.

    pending keeps the ones not delivered yet, oldest first: they are work to do.
    """
    conditions = []
    if status is not None:
        conditions.append(Dispatch.status == status)
    if order_id is not None:
        conditions.append(Dispatch.order_id == order_id)
    if courier_id is not None:
        conditions.append(Dispatch.courier_id == courier_id)
    if pending:
        conditions.append(Dispatch.status != "DELIVERED")
    total = session.scalar(select(func.count(Dispatch.id)).where(*conditions))
    page = session.scalars(
        select(Dispatch)
        .where(*conditions)
        .options(selectinload(Dispatch.lines))
        .order_by(Dispatch.id if pending else Dispatch.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


# ---------- what orders ask (core.orders.hooks.DispatchReader) ----------


def statuses(session: Session, order_id: int) -> list[str]:
    """The status of every dispatch of an order."""
    return list(session.scalars(select(Dispatch.status).where(Dispatch.order_id == order_id)))


def is_courier(session: Session, order_id: int, user_id: str) -> bool:
    """Whether this user delivers any dispatch of the order."""
    query = select(Dispatch.id).where(Dispatch.order_id == order_id, Dispatch.courier_id == user_id)
    return session.scalar(query.limit(1)) is not None
