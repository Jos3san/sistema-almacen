"""What orders do when the stock changes under them (the stock's ReservationHooks).

The stock calls these two functions inside its own transaction, with the
balance of (product, location) already locked. main.py registers this module
with core.stock.public.register_reservation_hooks: the stock never imports orders.
"""

from sqlalchemy.orm import Session

from core.orders import repository as repo


def fill_shortages(session: Session, product_id: int, location_id: int, available: int) -> int:
    """Reserve up to `available` units for the lines waiting, OLDEST order first (rule 4, RF-42).

    Returns how many units were reserved; the caller adds them to the balance.
    """
    granted = 0
    for line in repo.lock_waiting_lines(session, product_id, location_id):
        units = min(line.shortage, available - granted)
        if units <= 0:
            break
        line.reserved_quantity += units
        granted += units
    return granted


def release_newest(session: Session, product_id: int, location_id: int, units: int) -> int:
    """Release up to `units` reserved units, NEWEST order first (decision 2 of the stock).

    The orders that asked first keep their place; what is released goes back to
    "to get" for the newer orders. Returns how many units were released.
    """
    released = 0
    for line in reversed(repo.lock_reserved_lines(session, product_id, location_id)):
        take = min(line.reserved_quantity, units - released)
        if take <= 0:
            break
        line.reserved_quantity -= take
        released += take
    return released
