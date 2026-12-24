"""Request and response bodies of the stock API (docs/09). Quantities are whole numbers."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from core.excel import RowError

Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class _In(BaseModel):
    """Request bodies reject unknown fields (same rule as the catalog, ADR-0010)."""

    model_config = ConfigDict(extra="forbid")


class _Out(BaseModel):
    """Responses are read straight from the database objects."""

    model_config = ConfigDict(from_attributes=True)


# ---------- receipts ----------


class ReceiptLineIn(_In):
    """A product received, counted in one of its presentations (e.g. 3 CAJA)."""

    presentation_id: int
    quantity: int = Field(ge=1, le=1_000_000)


class ReceiptCreate(_In):
    """Goods received from a supplier, with the invoice or delivery note number."""

    location_id: int
    supplier_id: int
    document_number: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)
    ]
    notes: Notes | None = None
    lines: list[ReceiptLineIn] = Field(min_length=1, max_length=200)


class ReceiptLineOut(_Out):
    """A received line, with the factor frozen when it arrived."""

    product_id: int
    presentation_id: int
    quantity: int
    factor: int
    base_quantity: int
    sku: str
    product_name: str
    presentation_name: str
    base_unit: str


class ReceiptOut(_Out):
    """A registered receipt."""

    id: int
    location_id: int
    location_name: str
    supplier_id: int
    supplier_name: str
    document_number: str
    received_at: datetime
    user_name: str
    notes: str | None
    lines: list[ReceiptLineOut]


# ---------- transfers ----------


class ProductQuantityIn(_In):
    """A product and a quantity in base units (positive)."""

    product_id: int
    quantity: int = Field(ge=1, le=1_000_000)


class TransferCreate(_In):
    """Move available stock from one location to another, at once."""

    from_location_id: int
    to_location_id: int
    notes: Notes | None = None
    lines: list[ProductQuantityIn] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _different_locations(self) -> "TransferCreate":
        """A transfer goes somewhere else."""
        if self.from_location_id == self.to_location_id:
            raise ValueError("The origin and the destination must be different")
        return self


class TransferLineOut(_Out):
    """A transferred product."""

    product_id: int
    base_quantity: int
    sku: str
    product_name: str
    base_unit: str


class TransferOut(_Out):
    """A registered transfer."""

    id: int
    from_location_id: int
    from_location_name: str
    to_location_id: int
    to_location_name: str
    transferred_at: datetime
    user_name: str
    notes: str | None
    lines: list[TransferLineOut]


# ---------- adjustments ----------


class AdjustmentLineIn(_In):
    """A correction in base units: positive adds, negative removes."""

    product_id: int
    quantity: int = Field(ge=-1_000_000, le=1_000_000)

    @model_validator(mode="after")
    def _not_zero(self) -> "AdjustmentLineIn":
        """An adjustment of 0 changes nothing."""
        if self.quantity == 0:
            raise ValueError("The quantity cannot be 0")
        return self


class AdjustmentCreate(_In):
    """Propose an adjustment. The initial count has its own endpoint (UC-09)."""

    location_id: int
    reason: Literal["LOSS", "DAMAGE", "COUNT"]
    notes: Notes | None = None
    lines: list[AdjustmentLineIn] = Field(min_length=1, max_length=200)


class AdjustmentLineOut(_Out):
    """An adjustment line."""

    product_id: int
    quantity: int
    sku: str
    product_name: str
    base_unit: str


class AdjustmentOut(_Out):
    """An adjustment and its decision."""

    id: int
    location_id: int
    location_name: str
    reason: str
    status: str
    requested_by_name: str
    requested_at: datetime
    decided_by_name: str | None
    decided_at: datetime | None
    notes: str | None
    lines: list[AdjustmentLineOut]


class BoxOpeningCreate(_In):
    """Closed boxes someone opened. It is a notice: the stock does not change."""

    presentation_id: int
    location_id: int
    quantity: int = Field(1, ge=1, le=1000, description="How many boxes, not units")


class BoxOpeningOut(_Out):
    """Who opened a box, when and where."""

    id: int
    presentation_id: int
    location_id: int
    location_name: str
    quantity: int
    sku: str
    product_name: str
    presentation_name: str
    opened_at: datetime
    user_name: str


class InitialInventoryReport(BaseModel):
    """Result of loading a physical count: what was (or would be) loaded, or the problems."""

    dry_run: bool
    products: int = Field(description="Products with at least 1 unit counted")
    units: int = Field(description="Total base units counted")
    adjustment_id: int | None = Field(None, description="Null in a dry run or with problems")
    errors: list[RowError]


class Page[T](BaseModel):
    """One page of a list."""

    items: list[T]
    total: int


# ---------- reading stock (UC-10, UC-15) ----------


class LocationStockOut(BaseModel):
    """Stock of a product in one location."""

    location_id: int
    location_name: str
    physical: int
    reserved: int
    available: int
    minimum: int | None
    below_minimum: bool


class StockPresentationOut(BaseModel):
    """A way to count the product (CAJA of 12). The app shows the stock with them."""

    id: int
    name: str
    factor: int


class ProductStockOut(BaseModel):
    """A product with its stock in each active location, in base units."""

    product_id: int
    sku: str
    name: str
    base_unit: str
    presentations: list[StockPresentationOut]
    locations: list[LocationStockOut]


class LowStockOut(BaseModel):
    """A product below its minimum in one location (RF-24), in base units."""

    product_id: int
    sku: str
    product_name: str
    location_id: int
    location_name: str
    available: int
    minimum: int


class MovementOut(_Out):
    """One line of the kardex."""

    id: int
    occurred_at: datetime
    location_id: int
    type: str
    quantity: int
    balance_after: int
    document_type: str
    document_id: int
    user_name: str


AdjustmentStatus = Literal["PENDING", "APPROVED", "REJECTED"]
