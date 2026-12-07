"""Public face of the stock for the other modules of core (ADR-0003, DT-1).

Orders (and dispatches, in week 7) reserve and release stock ONLY through these
functions, never through the stock's models or repository. import-linter checks it.

The stock must also tell orders when stock comes in (to fill shortages, RF-42)
or falls below what is reserved (decision 2 of the stock). It cannot import
orders: orders depends on the stock, and a cycle would tie both forever. So the
dependency is INVERTED: the stock declares what it needs (ReservationHooks) and
orders provides it; main.py connects them at start-up.
"""

from collections.abc import Iterable
from typing import Protocol

from sqlalchemy.orm import Session

from core.errors import BusinessRuleError
from core.stock import repository as repo
from core.stock.models import StockBalance


class ReservationHooks(Protocol):
    """What the stock needs from whoever holds reservations (the orders module).

    Both run inside the stock's transaction, with the balance ALREADY locked.
    """

    def fill_shortages(
        self, session: Session, product_id: int, location_id: int, available: int
    ) -> int:
        """Reserve up to `available` units for waiting lines, oldest order first.

        Returns how many units were reserved.
        """
        ...

    def release_newest(
        self, session: Session, product_id: int, location_id: int, units: int
    ) -> int:
        """Release up to `units` reserved units, newest order first. Returns how many."""
        ...


_hooks: ReservationHooks | None = None


def register_reservation_hooks(hooks: ReservationHooks) -> None:
    """Connect the holder of reservations (called once by main.py)."""
    global _hooks  # noqa: PLW0603 - one registration at start-up, on purpose
    _hooks = hooks


def reservation_hooks() -> ReservationHooks | None:
    """The registered hooks (None only in a test that does not load main.py)."""
    return _hooks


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


__all__ = [
    "ReservationHooks",
    "available",
    "lock",
    "register_reservation_hooks",
    "release",
    "reservation_hooks",
    "reserve",
]
