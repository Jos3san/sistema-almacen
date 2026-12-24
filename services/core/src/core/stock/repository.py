"""Database queries of the stock module. Locking lives here; rules live in the service."""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from core.stock.models import (
    Adjustment,
    BoxOpening,
    Receipt,
    StockBalance,
    StockMovement,
    Transfer,
)


def lock_balances(
    session: Session, keys: Iterable[tuple[int, int]]
) -> dict[tuple[int, int], StockBalance]:
    """Lock the balance rows of these (product_id, location_id) pairs, creating missing ones.

    The rows are locked with SELECT ... FOR UPDATE ALWAYS in the same order
    (product, then location; docs/03 rule 11): two operations on the same
    products wait for each other instead of locking each other forever.
    """
    ordered = sorted(set(keys))
    if not ordered:
        return {}
    session.execute(
        insert(StockBalance)
        .values([{"product_id": p, "location_id": loc} for p, loc in ordered])
        .on_conflict_do_nothing(index_elements=["product_id", "location_id"])
    )
    rows = session.scalars(
        select(StockBalance)
        .where(tuple_(StockBalance.product_id, StockBalance.location_id).in_(ordered))
        .order_by(StockBalance.product_id, StockBalance.location_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {(row.product_id, row.location_id): row for row in rows}


def balances_of(
    session: Session, product_ids: Iterable[int]
) -> dict[tuple[int, int], StockBalance]:
    """Current balances of these products in every location (read only, no lock)."""
    ids = list(product_ids)
    if not ids:
        return {}
    rows = session.scalars(select(StockBalance).where(StockBalance.product_id.in_(ids)))
    return {(row.product_id, row.location_id): row for row in rows}


def location_has_stock(session: Session, location_id: int) -> bool:
    """Tell whether any product has physical stock in this location."""
    return session.scalar(
        select(exists().where(StockBalance.location_id == location_id, StockBalance.physical != 0))
    )


def product_has_stock(session: Session, product_id: int) -> bool:
    """Tell whether the product has physical stock in any location."""
    return session.scalar(
        select(exists().where(StockBalance.product_id == product_id, StockBalance.physical != 0))
    )


def has_initial_count(session: Session, location_id: int) -> bool:
    """Tell whether the location already loaded its initial inventory (rule 16)."""
    return session.scalar(
        select(
            exists().where(
                Adjustment.location_id == location_id,
                Adjustment.reason == "INITIAL_COUNT",
                Adjustment.status == "APPROVED",
            )
        )
    )


def kardex(
    session: Session, product_id: int, location_id: int | None, limit: int, offset: int
) -> tuple[list[StockMovement], int]:
    """Movements of a product (optionally in one location), newest first."""
    conditions = [StockMovement.product_id == product_id]
    if location_id is not None:
        conditions.append(StockMovement.location_id == location_id)
    total = session.scalar(select(func.count(StockMovement.id)).where(*conditions))
    page = session.scalars(
        select(StockMovement)
        .where(*conditions)
        .order_by(StockMovement.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


def movement_sum(session: Session, product_id: int, location_id: int) -> int:
    """Sum of every movement of a product in a location: what the balance must equal."""
    return session.scalar(
        select(func.coalesce(func.sum(StockMovement.quantity), 0)).where(
            StockMovement.product_id == product_id, StockMovement.location_id == location_id
        )
    )


def get_adjustment_for_update(session: Session, adjustment_id: int) -> Adjustment | None:
    """An adjustment with its lines, locked so two people cannot decide it at once."""
    return session.scalar(
        select(Adjustment)
        .where(Adjustment.id == adjustment_id)
        .options(selectinload(Adjustment.lines))
        .with_for_update(of=Adjustment)
    )


def by_key[M: (Receipt, Transfer, Adjustment, BoxOpening)](
    session: Session, model: type[M], key: UUID
) -> M | None:
    """The document created with this Idempotency-Key, if any."""
    query = select(model).where(model.idempotency_key == key)
    if model is not BoxOpening:  # the only one without lines
        query = query.options(selectinload(model.lines))
    return session.scalar(query)


def list_box_openings(
    session: Session, since: datetime | None, limit: int, offset: int
) -> tuple[list[BoxOpening], int]:
    """Notices of opened boxes, newest first, optionally only from a moment on."""
    conditions = [] if since is None else [BoxOpening.opened_at >= since]
    total = session.scalar(select(func.count(BoxOpening.id)).where(*conditions))
    page = session.scalars(
        select(BoxOpening)
        .where(*conditions)
        .order_by(BoxOpening.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


def list_documents(
    session: Session, model, limit: int, offset: int, status: str | None = None
) -> tuple[list, int]:
    """Receipts, transfers or adjustments, newest first, with their lines."""
    conditions = [] if status is None else [model.status == status]
    total = session.scalar(select(func.count(model.id)).where(*conditions))
    page = session.scalars(
        select(model)
        .where(*conditions)
        .options(selectinload(model.lines))
        .order_by(model.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0
