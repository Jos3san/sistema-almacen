"""Public face of the stock for the other modules of core (ADR-0003, DT-1).

Orders and dispatches reserve, release and move stock ONLY through these
functions, never through the stock's models or repository. import-linter checks it.

The hooks the stock calls when it changes under the orders are in stock/hooks.py.
"""

from collections.abc import Iterable

from almacen_security import TokenClaims
from sqlalchemy.orm import Session

from core.errors import BusinessRuleError
from core.stock import repository as repo
from core.stock.hooks import ReservationHooks, register_reservation_hooks, reservation_hooks
from core.stock.models import StockBalance
from core.stock.service import Change, apply_movements


def lock(session: Session, keys: Iterable[tuple[int, int]]) -> dict[tuple[int, int], int]:
    """Lock these (product_id, location_id) balances in the fixed order of rule 11.

    Returns the units available in each one. Call it FIRST in any operation
    that reserves or releases: stock rows are always locked before order lines.
    """
    return {key: row.available for key, row in repo.lock_balances(session, keys).items()}


def _locked(session: Session, product_id: int, location_id: int) -> StockBalance:
    """A balance locked earlier in this transaction (it is in the session already)."""
    balance = session.get(StockBalance, (product_id, location_id))
    if balance is None:
        raise RuntimeError("Lock the balance with lock() before reserving or releasing")
    return balance


def available(session: Session, product_id: int, location_id: int) -> int:
    """Units available of a balance locked with lock()."""
    return _locked(session, product_id, location_id).available


def reserve(session: Session, product_id: int, location_id: int, units: int) -> None:
    """Reserve units of a locked balance for an order. Never more than available (rule 2)."""
    balance = _locked(session, product_id, location_id)
    if units > balance.available:
        raise BusinessRuleError(
            f"Product {product_id}: only {balance.available} units available to reserve"
        )
    balance.reserved += units


def release(session: Session, product_id: int, location_id: int, units: int) -> None:
    """Give back units reserved by an order (modified, closed or cancelled)."""
    balance = _locked(session, product_id, location_id)
    if units > balance.reserved:
        raise RuntimeError("Releasing more than what is reserved: the order lines are wrong")
    balance.reserved -= units


def take_out(
    session: Session,
    user: TokenClaims,
    dispatch_id: int,
    location_id: int,
    lines: Iterable[tuple[int, int]],
) -> None:
    """A dispatch leaves: its RESERVED units go out of the stock (docs/03 rule 7).

    lines are (product_id, units), with the balances locked by lock(). The
    reservation is released first, so the kardex function sees units that are
    free to go and does not take them from other orders.
    """
    lines = list(lines)
    for product_id, units in lines:
        release(session, product_id, location_id, units)
    changes = [Change(product_id, location_id, -units, "DISPATCH") for product_id, units in lines]
    apply_movements(session, user, changes, "DISPATCH", dispatch_id)


def take_back(
    session: Session,
    user: TokenClaims,
    dispatch_id: int,
    location_id: int,
    lines: Iterable[tuple[int, int]],
) -> None:
    """Rejected units come back (docs/03 rule 8) and fill the oldest shortages (rule 4)."""
    changes = [Change(product_id, location_id, units, "RETURN") for product_id, units in lines]
    apply_movements(session, user, changes, "DISPATCH", dispatch_id)


__all__ = [
    "ReservationHooks",
    "available",
    "lock",
    "register_reservation_hooks",
    "release",
    "reservation_hooks",
    "reserve",
    "take_back",
    "take_out",
]
