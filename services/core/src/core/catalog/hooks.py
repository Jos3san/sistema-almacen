"""What the catalog needs from the stock, without importing it.

A product or a location that still has stock cannot be deactivated: its units
would disappear from every screen and could not be moved. But the stock depends
on the catalog, so the dependency is INVERTED, as between stock and orders: the
catalog declares what it asks and main.py connects the stock module.
"""

from typing import Protocol

from sqlalchemy.orm import Session


class StockReader(Protocol):
    """What the catalog asks about the stock."""

    def product_has_stock(self, session: Session, product_id: int) -> bool:
        """Whether the product has physical units in any location."""
        ...

    def location_has_stock(self, session: Session, location_id: int) -> bool:
        """Whether any product has physical units in the location."""
        ...


_reader: StockReader | None = None


def register_stock_reader(reader: StockReader) -> None:
    """Connect the stock module (called once by main.py)."""
    global _reader  # noqa: PLW0603 - one registration at start-up, on purpose
    _reader = reader


def stock_reader() -> StockReader:
    """The registered reader. Without it units could be hidden, so it fails loudly."""
    if _reader is None:
        raise RuntimeError("main.py must register the stock reader")
    return _reader
