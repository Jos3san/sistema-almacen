"""Database queries of the orders module. Locking lives here; rules live in the service."""

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from core.orders.models import Order, OrderLine, Payment

_CLOSED = ("CANCELLED", "DELIVERED")

# A line waits for stock while something is not reserved, dispatched or closed.
_WAITING = OrderLine.base_quantity > (
    OrderLine.reserved_quantity + OrderLine.dispatched_quantity + OrderLine.cancelled_quantity
)


def by_key(session: Session, key: UUID) -> Order | None:
    """The order created with this Idempotency-Key, if any (UC-16 4b)."""
    return session.scalar(
        select(Order).where(Order.idempotency_key == key).options(selectinload(Order.lines))
    )


def get(session: Session, order_id: int) -> Order | None:
    """An order with its lines, without locking (to read, or to know what to lock)."""
    return session.scalar(
        select(Order).where(Order.id == order_id).options(selectinload(Order.lines))
    )


def lock(session: Session, order_id: int) -> Order | None:
    """Lock the order, then its lines (rule 11: after the stock), and reload both."""
    order = session.scalar(
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.lines))
        .with_for_update(of=Order)
        .execution_options(populate_existing=True)
    )
    if order is not None:
        session.scalars(
            select(OrderLine)
            .where(OrderLine.order_id == order_id)
            .order_by(OrderLine.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    return order


def lock_order_only(session: Session, order_id: int) -> Order | None:
    """Lock only the order's row, not its lines (for a payment, which touches no stock).

    Its lines stay unlocked: rule 11 lets only who holds a product's balance lock
    the lines of that product. The row lock is enough to wait for a cancellation,
    which locks the same row.
    """
    return session.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def lock_waiting_lines(session: Session, product_id: int, location_id: int) -> list[OrderLine]:
    """Lines waiting for this product in this location, OLDEST order first (rule 4).

    The caller already holds the stock balance of (product, location): every
    operation that touches these lines must hold it too, so they never deadlock.
    """
    return list(
        session.scalars(
            select(OrderLine)
            .where(
                OrderLine.product_id == product_id,
                OrderLine.location_id == location_id,
                _WAITING,
            )
            .order_by(OrderLine.order_id, OrderLine.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )


def lock_reserved_lines(session: Session, product_id: int, location_id: int) -> list[OrderLine]:
    """Lines holding reserved units of this product in this location, oldest order first.

    Locked in the usual order (oldest first); the caller walks them backwards.
    """
    return list(
        session.scalars(
            select(OrderLine)
            .where(
                OrderLine.product_id == product_id,
                OrderLine.location_id == location_id,
                OrderLine.reserved_quantity > 0,
            )
            .order_by(OrderLine.order_id, OrderLine.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )


def payment_by_key(session: Session, key: UUID) -> Payment | None:
    """The payment registered with this Idempotency-Key, if any (DT-9)."""
    return session.scalar(select(Payment).where(Payment.idempotency_key == key))


def list_ready(
    session: Session, location_id: int | None, limit: int, offset: int
) -> tuple[list[Order], int]:
    """Orders with something reserved to dispatch, most urgent first (the tray, UC-21).

    An order without a delivery date counts as due the day it was created: it never
    ends up behind the ones promised for later. The oldest first within a day.
    """
    conditions = [
        Order.status.not_in(_CLOSED),
        Order.lines.any(OrderLine.reserved_quantity > 0),
    ]
    if location_id is not None:
        conditions.append(Order.location_id == location_id)
    total = session.scalar(select(func.count(Order.id)).where(*conditions))
    page = session.scalars(
        select(Order)
        .where(*conditions)
        .options(selectinload(Order.lines))
        .order_by(
            func.coalesce(
                Order.delivery_date, func.date(func.timezone("America/Lima", Order.created_at))
            ),
            Order.id,
        )
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


def get_many(session: Session, order_ids: Iterable[int]) -> list[Order]:
    """Several orders with their lines."""
    return list(
        session.scalars(
            select(Order).where(Order.id.in_(set(order_ids))).options(selectinload(Order.lines))
        )
    )


def paid(session: Session, order_ids: list[int]) -> dict[int, Decimal]:
    """Sum of the payments of each order (missing orders paid nothing)."""
    if not order_ids:
        return {}
    rows = session.execute(
        select(Payment.order_id, func.sum(Payment.amount))
        .where(Payment.order_id.in_(order_ids))
        .group_by(Payment.order_id)
    )
    return {order_id: amount for order_id, amount in rows}


def list_orders(
    session: Session,
    status: str | None,
    seller_id: str | None,
    customer_id: int | None,
    number: int | None,
    late_before: date | None,
    limit: int,
    offset: int,
) -> tuple[list[Order], int]:
    """Orders with their lines, newest first, with optional filters."""
    conditions = []
    if status is not None:
        conditions.append(Order.status == status)
    if seller_id is not None:
        conditions.append(Order.seller_id == seller_id)
    if customer_id is not None:
        conditions.append(Order.customer_id == customer_id)
    if number is not None:
        conditions.append(Order.number == number)
    if late_before is not None:
        conditions += [Order.delivery_date < late_before, Order.status.not_in(_CLOSED)]
    total = session.scalar(select(func.count(Order.id)).where(*conditions))
    page = session.scalars(
        select(Order)
        .where(*conditions)
        .options(selectinload(Order.lines))
        .order_by(Order.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


def payments_of(session: Session, order_id: int) -> list[Payment]:
    """Payments of an order, oldest first."""
    return list(
        session.scalars(select(Payment).where(Payment.order_id == order_id).order_by(Payment.id))
    )


def shortages(
    session: Session, location_id: int | None
) -> list[tuple[int, int, int, int, datetime]]:
    """(product_id, location_id, units to get, orders waiting, oldest order date) per product."""
    units = func.sum(
        OrderLine.base_quantity
        - OrderLine.reserved_quantity
        - OrderLine.dispatched_quantity
        - OrderLine.cancelled_quantity
    )
    query = (
        select(
            OrderLine.product_id,
            OrderLine.location_id,
            units,
            func.count(func.distinct(OrderLine.order_id)),
            func.min(Order.created_at),
        )
        .join(Order, Order.id == OrderLine.order_id)
        .where(_WAITING)
        .group_by(OrderLine.product_id, OrderLine.location_id)
        .order_by(func.min(Order.created_at))
    )
    if location_id is not None:
        query = query.where(OrderLine.location_id == location_id)
    return [tuple(row) for row in session.execute(query)]


def count_orders(
    session: Session, today: date, today_starts: datetime, seller_id: str | None
) -> tuple[int, int, int]:
    """(created today, still open, open and late), of one seller or of everybody."""
    is_open = Order.status.not_in(_CLOSED)
    query = select(
        func.count().filter(Order.created_at >= today_starts, Order.status != "CANCELLED"),
        func.count().filter(is_open),
        func.count().filter(is_open, Order.delivery_date < today),
    ).select_from(Order)
    if seller_id is not None:
        query = query.where(Order.seller_id == seller_id)
    return tuple(session.execute(query).one())


def collected_since(session: Session, moment: datetime) -> Decimal:
    """Money received since a moment, minus what was returned."""
    return session.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.paid_at >= moment)
    )


def total_balance_due(session: Session) -> Decimal:
    """What customers owe in all the orders. An order paid in excess does not lower it.

    The same formula as OrderLine.amount and payment_summary, in the database: reading
    every order into Python to add them up would get slower each month.
    """
    amount = func.round(
        OrderLine.unit_price
        * (OrderLine.base_quantity - OrderLine.cancelled_quantity)
        / OrderLine.factor,
        2,
    )
    totals = (
        select(OrderLine.order_id, func.sum(amount).label("total"))
        .group_by(OrderLine.order_id)
        .subquery()
    )
    payments = (
        select(Payment.order_id, func.sum(Payment.amount).label("paid"))
        .group_by(Payment.order_id)
        .subquery()
    )
    owed = func.greatest(totals.c.total - func.coalesce(payments.c.paid, 0), 0)
    return session.scalar(
        select(func.coalesce(func.sum(owed), 0))
        .select_from(totals)
        .outerjoin(payments, payments.c.order_id == totals.c.order_id)
    )


def reserved_sum(session: Session, product_id: int, location_id: int) -> int:
    """Units reserved by every line of a product in a location (must equal the balance's)."""
    return session.scalar(
        select(func.coalesce(func.sum(OrderLine.reserved_quantity), 0)).where(
            OrderLine.product_id == product_id, OrderLine.location_id == location_id
        )
    )
