"""Request and response bodies of the dispatch API (docs/09)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

DispatchStatus = Literal["DISPATCHED", "ON_THE_WAY", "DELIVERED"]
ReceiptType = Literal["BOLETA", "FACTURA"]
ReceiptNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)
]
UserId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
UserName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class _In(BaseModel):
    """Request bodies reject unknown fields (ADR-0010)."""

    model_config = ConfigDict(extra="forbid")


class CourierIn(_In):
    """Who delivers: id and name chosen from auth's list of couriers (docs/06 D1.3)."""

    id: UserId
    name: UserName


class ReceiptIn(_In):
    """The boleta or factura issued in the other system."""

    type: ReceiptType
    number: ReceiptNumber


class DispatchLineIn(_In):
    """How many whole presentations of an order line leave now."""

    order_line_id: int
    quantity: int = Field(ge=1, le=100_000)


class DispatchCreate(_In):
    """What leaves. Without lines: everything reserved, in whole presentations."""

    lines: list[DispatchLineIn] | None = Field(default=None, min_length=1, max_length=200)
    close_rest: bool = Field(
        default=False,
        description="The customer does not wait: close what is still to get and send the rest",
    )
    courier: CourierIn | None = Field(
        default=None, description="Required unless the customer picks the order up"
    )
    receipt: ReceiptIn | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "DispatchCreate":
        """Each line once; closing the rest always sends everything that is left."""
        if self.lines is not None:
            if self.close_rest:
                raise ValueError("close_rest sends everything reserved: do not list lines")
            ids = [line.order_line_id for line in self.lines]
            if len(ids) != len(set(ids)):
                raise ValueError("An order line appears twice")
        return self


class DispatchUpdate(_In):
    """Complete the receipt, or change the courier before it leaves."""

    courier: CourierIn | None = None
    receipt: ReceiptIn | None = None


class RejectedIn(_In):
    """Units (base unit) of a dispatch line that the customer did not accept."""

    line_id: int
    units: int = Field(ge=1)


class DeliveryIn(_In):
    """The delivery: by default the customer accepts everything (UC-25)."""

    rejected: list[RejectedIn] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def _no_repeated_line(self) -> "DeliveryIn":
        ids = [item.line_id for item in self.rejected]
        if len(ids) != len(set(ids)):
            raise ValueError("A dispatch line appears twice")
        return self


# ---------- responses ----------


class DispatchLineOut(BaseModel):
    """What was sent of a product, without prices."""

    id: int
    order_line_id: int
    sku: str
    product_name: str
    presentation_name: str
    factor: int
    quantity: int = Field(description="Units sent, in the base unit")
    rejected_quantity: int = Field(description="Units sent back, in the base unit")


class DispatchOut(BaseModel):
    """A dispatch with what is needed to deliver it and collect the money."""

    id: int
    number: int
    order_id: int
    order_number: int
    status: DispatchStatus
    delivery_mode: str
    delivery_date: date | None
    location_id: int
    customer_name: str
    customer_address: str | None
    customer_phone: str | None
    order_notes: str | None
    balance_due: Decimal = Field(description="What the customer still owes of the whole order")
    prepared_by_name: str
    courier_id: str | None
    courier_name: str | None
    receipt_type: str | None
    receipt_number: str | None
    created_at: datetime
    on_the_way_at: datetime | None
    delivered_at: datetime | None
    lines: list[DispatchLineOut]


class ReadyLineOut(BaseModel):
    """An order line in the tray."""

    order_line_id: int
    sku: str
    product_name: str
    presentation_name: str
    factor: int
    reserved: int = Field(description="Units reserved, in the base unit")
    shortage: int = Field(description="Units still to get, in the base unit")
    ready: int = Field(description="Whole presentations that can leave now")


class ReadyOrderOut(BaseModel):
    """An order in the tray of the warehouse. No prices."""

    id: int
    number: int
    status: str
    delivery_mode: str
    delivery_date: date | None
    location_id: int
    customer_name: str
    seller_name: str
    notes: str | None
    lines: list[ReadyLineOut]


class Page[T](BaseModel):
    """One page of a list."""

    items: list[T]
    total: int
