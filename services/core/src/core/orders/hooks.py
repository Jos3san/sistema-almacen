"""What orders need from the dispatch module, without importing it.

An order's status depends on its dispatches (docs/03), and a courier may only
touch the payments of the orders they deliver (docs/06 D2). But dispatch
depends on orders, so the dependency is INVERTED, as between stock and orders:
orders declare what they need and main.py connects the dispatch module.
"""

from typing import Protocol

from sqlalchemy.orm import Session


class DispatchReader(Protocol):
    """What orders ask about dispatches."""

    def statuses(self, session: Session, order_id: int) -> list[str]:
        """The status of every dispatch of the order."""
        ...

    def is_courier(self, session: Session, order_id: int, user_id: str) -> bool:
        """Whether this user delivers any dispatch of the order."""
        ...


_reader: DispatchReader | None = None


def register_dispatch_reader(reader: DispatchReader) -> None:
    """Connect the dispatch module (called once by main.py)."""
    global _reader  # noqa: PLW0603 - one registration at start-up, on purpose
    _reader = reader


def dispatch_reader() -> DispatchReader:
    """The registered reader. Without it a status would be wrong, so it fails loudly."""
    if _reader is None:
        raise RuntimeError("main.py must register the dispatch reader")
    return _reader
