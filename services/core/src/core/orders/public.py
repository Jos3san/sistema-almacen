"""Public face of the orders for the dispatch module (ADR-0003, DT-1).

Dispatches change orders ONLY through these functions, never through the
orders' models or repository. import-linter checks it. The functions that
change something run inside the caller's transaction, after lock_order().
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from core.catalog import public as catalog
from core.errors import BusinessRuleError, NotFoundError
from core.orders import repository as repo
from core.orders import service
from core.orders.models import Order


@dataclass(frozen=True)
class LineInfo:
    """An order line as a dispatch needs it: names and quantities, never prices."""

    id: int
    product_id: int
    sku: str
    product_name: str
    presentation_name: str
    factor: int
    reserved: int
    shortage: int

    @property
    def ready(self) -> int:
        """Whole presentations that can leave now (only whole ones are dispatched)."""
        return self.reserved // self.factor


@dataclass(frozen=True)
class OrderInfo:
    """An order as a dispatch needs it."""

    id: int
    number: int
    status: str
    delivery_mode: str
    delivery_date: date | None
    location_id: int
    customer_id: int
    seller_name: str
    notes: str | None
    balance_due: Decimal
    lines: tuple[LineInfo, ...]


def _describe(session: Session, orders: list[Order]) -> list[OrderInfo]:
    """Turn orders into OrderInfo with few queries, whatever the number of orders."""
    names = catalog.describe_presentations(
        session, (line.presentation_id for order in orders for line in order.lines)
    )
    paid = repo.paid(session, [order.id for order in orders])
    return [
        OrderInfo(
            id=order.id,
            number=order.number,
            status=order.status,
            delivery_mode=order.delivery_mode,
            delivery_date=order.delivery_date,
            location_id=order.location_id,
            customer_id=order.customer_id,
            seller_name=order.seller_name,
            notes=order.notes,
            balance_due=service.payment_summary(
                order.total, paid.get(order.id, service.ZERO)
            ).balance_due,
            lines=tuple(
                LineInfo(
                    line.id,
                    line.product_id,
                    *names[line.presentation_id],
                    line.factor,
                    line.reserved_quantity,
                    line.shortage,
                )
                for line in order.lines
            ),
        )
        for order in orders
    ]


def lock_order(session: Session, order_id: int) -> OrderInfo:
    """Lock the balances of the order's products, the order and its lines (rule 11).

    404 if it does not exist, 409 if it is already delivered or cancelled.
    """
    return _describe(session, [service.lock_for_change(session, order_id)])[0]


def _locked(session: Session, order_id: int) -> Order:
    """The order locked before in this transaction."""
    order = session.get(Order, order_id)
    if order is None:
        raise NotFoundError("The order does not exist")
    return order


def start_preparing(session: Session, order_id: int) -> None:
    """Somebody is preparing the order (UC-21); only while nothing was dispatched."""
    order = _locked(session, order_id)
    if order.status not in ("PENDING", "PREPARING"):
        raise BusinessRuleError("Part of the order was already dispatched")
    order.status = "PREPARING"
    refresh_status(session, order_id)


def close_rest(session: Session, order_id: int) -> tuple[OrderInfo, dict[int, int]]:
    """Close everything still to get (rule 17), opening boxes if needed.

    Returns the order as it is left and {line id: units closed}.
    """
    order = _locked(session, order_id)
    closed = service.close_lines(session, order, list(order.lines))
    session.flush()  # gives an id to the lines born from an open box
    return _describe(session, [order])[0], closed


def mark_dispatched(session: Session, order_id: int, units: Mapping[int, int]) -> None:
    """Move {line id: units} from reserved to dispatched. The stock is moved by the caller."""
    for line in _locked(session, order_id).lines:
        taken = units.get(line.id, 0)
        line.reserved_quantity -= taken
        line.dispatched_quantity += taken


def mark_rejected(session: Session, order_id: int, units: Mapping[int, int]) -> None:
    """Move {line id: units} from dispatched to cancelled (rule 8). The price stays."""
    for line in _locked(session, order_id).lines:
        back = units.get(line.id, 0)
        line.dispatched_quantity -= back
        line.cancelled_quantity += back
        line.rejected_quantity += back


def refresh_status(session: Session, order_id: int) -> None:
    """Recalculate the order's status after its dispatches changed (docs/03)."""
    service.after_change(session, _locked(session, order_id))
    session.flush()


def describe(session: Session, order_ids: Iterable[int]) -> dict[int, OrderInfo]:
    """Orders by id, to show them next to their dispatches."""
    return {info.id: info for info in _describe(session, repo.get_many(session, order_ids))}


def ready_to_dispatch(
    session: Session, location_id: int | None, limit: int, offset: int
) -> tuple[list[OrderInfo], int]:
    """Orders with something reserved, most urgent first (the tray, UC-21)."""
    orders, total = repo.list_ready(session, location_id, limit, offset)
    return _describe(session, orders), total


__all__ = [
    "LineInfo",
    "OrderInfo",
    "close_rest",
    "describe",
    "lock_order",
    "mark_dispatched",
    "mark_rejected",
    "ready_to_dispatch",
    "refresh_status",
    "start_preparing",
]
