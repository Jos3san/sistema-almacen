"""Tables of the dispatch module (docs/09 "Despachos"). Quantities are in base units."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base


def _id() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


class Dispatch(Base):
    """Goods of one order that left together, with who prepared and who delivers them."""

    __tablename__ = "dispatches"

    id: Mapped[int] = _id()
    number: Mapped[int]
    idempotency_key: Mapped[UUID]
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    status: Mapped[str] = mapped_column(String(12), default="DISPATCHED")
    prepared_by_id: Mapped[str] = mapped_column(String(64))
    prepared_by_name: Mapped[str] = mapped_column(String(120))
    # Empty only when the customer picks the order up (snapshot from auth, docs/06 D1.3).
    courier_id: Mapped[str | None] = mapped_column(String(64))
    courier_name: Mapped[str | None] = mapped_column(String(120))
    # Boleta or factura issued in the other system; it can be completed later (UC-22 2b).
    receipt_type: Mapped[str | None] = mapped_column(String(10))
    receipt_number: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    on_the_way_at: Mapped[datetime | None]
    delivered_at: Mapped[datetime | None]

    lines: Mapped[list["DispatchLine"]] = relationship(
        order_by="DispatchLine.id", cascade="all, delete-orphan"
    )


class DispatchLine(Base):
    """Units of one order line in a dispatch, and how many the customer sent back."""

    __tablename__ = "dispatch_lines"

    id: Mapped[int] = _id()
    dispatch_id: Mapped[int] = mapped_column(ForeignKey("dispatches.id"))
    order_line_id: Mapped[int] = mapped_column(ForeignKey("order_lines.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int]
    rejected_quantity: Mapped[int] = mapped_column(default=0)
