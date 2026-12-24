"""What the stock needs from whoever holds reservations (the orders module).

The stock must tell orders when stock comes in (to fill shortages, RF-42) or
falls below what is reserved (decision 2 of the stock). It cannot import
orders: orders depends on the stock, and a cycle would tie both forever. So the
dependency is INVERTED: the stock declares what it needs (ReservationHooks) and
orders provides it; main.py connects them at start-up.
"""

from typing import Protocol

from sqlalchemy.orm import Session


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
