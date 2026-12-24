"""Request and response bodies of the orders API (docs/09). Quantities are whole numbers."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
DeliveryMode = Literal["PICKUP", "OWN_DELIVERY", "AGENCY"]
OrderStatus = Literal[
    "PENDING",
    "PREPARING",
    "PARTIALLY_DISPATCHED",
    "DISPATCHED",
    "ON_THE_WAY",
    "DELIVERED",
    "CANCELLED",
]
PaymentMethod = Literal["CASH", "YAPE", "TRANSFER"]
PaymentStatus = Literal["PENDING", "PARTIAL", "PAID"]


class _In(BaseModel):
    """Request bodies reject unknown fields (same rule as the catalog, ADR-0010)."""

    model_config = ConfigDict(extra="forbid")


# ---------- requests ----------


class OrderLineIn(_In):
    """A presentation and how many of it (e.g. 2 CAJA)."""

    presentation_id: int
    quantity: int = Field(ge=1, le=100_000)


class OrderCreate(_In):
    """A new order. The seller comes from the token, never from the body (docs/06 D1.3)."""

    customer_id: int
    location_id: int = Field(description="Location the order is served from")
    delivery_mode: DeliveryMode
    delivery_date: date | None = Field(
        default=None, description="Day the customer expects it; empty: as soon as possible"
    )
    notes: Notes | None = None
    lines: list[OrderLineIn] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _no_repeated_presentation(self) -> "OrderCreate":
        """Each presentation appears once: two lines of "2 CAJA" are one line of 4."""
        ids = [line.presentation_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("A presentation appears twice: use one line with the total")
        return self


class OrderUpdate(_In):
    """Reschedule an order. null removes the date: as soon as possible."""

    delivery_date: date | None


class LineQuantityIn(_In):
    """The new total quantity of a line, in its presentation. 0 removes what is not dispatched."""

    quantity: int = Field(ge=0, le=100_000)


class CloseShortagesIn(_In):
    """Close what is still to get: of one line, or of every line when line_id is empty."""

    line_id: int | None = None


class PaymentIn(_In):
    """Money received. A negative amount returns money or fixes a mistake (owner only)."""

    amount: Decimal = Field(max_digits=12, decimal_places=2, ge=-1_000_000, le=1_000_000)
    method: PaymentMethod
    notes: Notes | None = None

    @model_validator(mode="after")
    def _valid_amount(self) -> "PaymentIn":
        """0 changes nothing, and a correction must say why."""
        if self.amount == 0:
            raise ValueError("The amount cannot be 0")
        if self.amount < 0 and not self.notes:
            raise ValueError("A negative payment needs a note explaining it")
        return self


# ---------- responses ----------


class OrderLineOut(BaseModel):
    """A line with its frozen price and its quantities in base units."""

    id: int
    product_id: int
    sku: str
    product_name: str
    presentation_id: int
    presentation_name: str
    quantity: int
    factor: int
    unit_price: Decimal
    base_quantity: int
    reserved_quantity: int
    dispatched_quantity: int
    cancelled_quantity: int
    rejected_quantity: int = Field(description="Part of cancelled: sent back at the delivery")
    shortage: int = Field(description="Units still to get (waiting for stock)")
    amount: Decimal = Field(description="unit_price x (base - cancelled) / factor")


class PaymentSummary(BaseModel):
    """How much was paid and what is left (docs/03 rule 10)."""

    total: Decimal = Field(description="Estimated total: asked for minus closed")
    paid: Decimal
    payment_status: PaymentStatus
    balance_due: Decimal = Field(description="What the customer still owes (0 or more)")
    balance_in_favor: Decimal = Field(description="Paid beyond the total (0 or more)")


class OrderSummaryOut(PaymentSummary):
    """An order in a list."""

    id: int
    number: int
    customer_id: int
    customer_name: str
    location_id: int
    delivery_mode: str
    delivery_date: date | None
    status: str
    seller_name: str
    created_at: datetime
    has_shortage: bool


class OrderOut(OrderSummaryOut):
    """An order with its lines."""

    notes: str | None
    seller_id: str
    updated_at: datetime
    lines: list[OrderLineOut]


class OrdersSummaryOut(BaseModel):
    """The figures of the home screen (RF-47). Money only for who sees reports."""

    orders_today: int = Field(description="Created today, without the cancelled ones")
    open_orders: int = Field(description="Neither delivered nor cancelled")
    late_orders: int = Field(description="Open, with a delivery date before today")
    collected_today: Decimal | None = Field(description="Needs report.view; null without it")
    balance_due: Decimal | None = Field(
        description="What customers owe in total. Needs report.view; null without it"
    )


class PaymentOut(BaseModel):
    """A registered payment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    paid_at: datetime
    amount: Decimal
    method: str
    notes: str | None
    user_name: str


class ShortageOut(BaseModel):
    """A product that orders are waiting for in one location (UC-30, RF-41)."""

    product_id: int
    sku: str
    product_name: str
    location_id: int
    units: int = Field(description="Units to get, in the base unit")
    orders: int = Field(description="How many orders are waiting")
    oldest_order_at: datetime


class Page[T](BaseModel):
    """One page of a list."""

    items: list[T]
    total: int
