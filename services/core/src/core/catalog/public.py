"""Public face of the catalog for the other modules of core (ADR-0003, DT-1).

Other modules (stock now, orders and dispatch later) may import ONLY this file
from the catalog, never its models, repository or service. import-linter checks
it in CI. That keeps the catalog replaceable: if one day it becomes its own
service, only these functions need a new implementation (for example, HTTP calls).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.catalog import repository as repo
from core.catalog.models import (
    Customer,
    Location,
    MinimumStock,
    Presentation,
    Product,
    Supplier,
)
from core.errors import BusinessRuleError


@dataclass(frozen=True)
class PresentationInfo:
    """What other modules need to know about a presentation."""

    id: int
    product_id: int
    name: str
    factor: int
    active: bool
    product_active: bool
    tiers: tuple[tuple[int, Decimal], ...] = ()  # (min_quantity, price), smallest first

    @property
    def sellable(self) -> bool:
        """Active, of an active product, and with a price from 1 unit (docs/09, catalog rules)."""
        return self.active and self.product_active and bool(self.tiers) and self.tiers[0][0] == 1

    def price_for(self, quantity: int) -> Decimal:
        """Price of the tier with the largest min_quantity <= quantity (docs/03 rule 6)."""
        return price_in(self.tiers, quantity)


def price_in(tiers: Iterable[tuple[int, Decimal]], quantity: int) -> Decimal:
    """Price of the tier with the largest min_quantity <= quantity; tiers smallest first.

    Also used with the tiers an order line froze (docs/03 rule 6).
    """
    return [price for min_quantity, price in tiers if min_quantity <= quantity][-1]


# The most base units one line of a document may move. Far above any real order of a
# bookstore, and far below the ~2,100 million an INTEGER column holds (no error 500).
MAX_LINE_UNITS = 10_000_000


def base_units(quantity: int, factor: int) -> int:
    """quantity x factor in base units, refusing absurd amounts (usually a typo)."""
    units = quantity * factor
    if units > MAX_LINE_UNITS:
        raise BusinessRuleError(
            f"{quantity} x {factor} = {units} units in one line: the most is {MAX_LINE_UNITS}"
        )
    return units


@dataclass(frozen=True)
class ProductInfo:
    """A product as other modules see it, with its active presentations."""

    id: int
    sku: str
    name: str
    base_unit: str
    active: bool
    presentations: tuple[tuple[int, str, int], ...]  # (id, name, factor), largest first


@dataclass(frozen=True)
class CustomerInfo:
    """A customer as an order needs it."""

    id: int
    name: str
    document_type: str | None
    document_number: str | None
    address: str | None
    phone: str | None
    active: bool


@dataclass(frozen=True)
class LocationInfo:
    """A store or warehouse."""

    id: int
    name: str
    active: bool


@dataclass(frozen=True)
class CodeMatch:
    """The product behind a SKU or barcode, and how many base units that code stands for."""

    product_id: int
    active: bool
    factor: int  # 1 for a SKU or product barcode; 12 for the barcode of a box of 12


def _product_info(product: Product) -> ProductInfo:
    presentations = sorted(
        ((p.id, p.name, p.factor) for p in product.presentations if p.active),
        key=lambda item: -item[2],
    )
    return ProductInfo(
        product.id, product.sku, product.name, product.base_unit, product.active,
        tuple(presentations),
    )  # fmt: skip


def _presentation_info(presentation: Presentation, product_active: bool) -> PresentationInfo:
    return PresentationInfo(
        presentation.id, presentation.product_id, presentation.name, presentation.factor,
        presentation.active, product_active,
        tuple((t.min_quantity, t.price) for t in presentation.price_tiers),
    )  # fmt: skip


def get_presentation(session: Session, presentation_id: int) -> PresentationInfo | None:
    """A presentation with its prices and its product's status, or None."""
    presentation = repo.get_presentation(session, presentation_id)
    if presentation is None:
        return None
    return _presentation_info(presentation, presentation.product.active)


def presentations_of(session: Session, product_id: int) -> list[PresentationInfo]:
    """Every presentation of a product with its prices, largest factor first."""
    product = repo.get_product(session, product_id)
    if product is None:
        return []
    infos = [_presentation_info(p, product.active) for p in product.presentations]
    return sorted(infos, key=lambda info: -info.factor)


def describe_presentations(
    session: Session, presentation_ids: Iterable[int]
) -> dict[int, tuple[str, str, str]]:
    """{presentation_id: (product SKU, product name, presentation name)} in one query."""
    ids = set(presentation_ids)
    if not ids:
        return {}
    rows = session.execute(
        select(Presentation.id, Product.sku, Product.name, Presentation.name)
        .join(Product, Product.id == Presentation.product_id)
        .where(Presentation.id.in_(ids))
    )
    return {row[0]: (row[1], row[2], row[3]) for row in rows}


def describe_products(
    session: Session, product_ids: Iterable[int]
) -> dict[int, tuple[str, str, str]]:
    """{product_id: (SKU, name, base unit)} in one query, active or not, for lists."""
    ids = set(product_ids)
    if not ids:
        return {}
    rows = session.execute(
        select(Product.id, Product.sku, Product.name, Product.base_unit).where(Product.id.in_(ids))
    )
    return {row[0]: (row[1], row[2], row[3]) for row in rows}


def get_customer(session: Session, customer_id: int) -> CustomerInfo | None:
    """A customer, or None."""
    c = session.get(Customer, customer_id)
    if c is None:
        return None
    return CustomerInfo(
        c.id, c.name, c.document_type, c.document_number, c.address, c.phone, c.active
    )


def customer_names(session: Session, customer_ids: Iterable[int]) -> dict[int, str]:
    """{customer_id: name} in one query, for lists."""
    ids = set(customer_ids)
    if not ids:
        return {}
    rows = session.execute(select(Customer.id, Customer.name).where(Customer.id.in_(ids)))
    return {customer_id: name for customer_id, name in rows}


def get_product(session: Session, product_id: int) -> ProductInfo | None:
    """A product, or None."""
    product = repo.get_product(session, product_id)
    return _product_info(product) if product else None


def search_products(
    session: Session, text: str | None, limit: int, offset: int
) -> tuple[list[ProductInfo], int]:
    """Active products by name, SKU or barcode (same search as the catalog)."""
    products, total = repo.search_products(session, text, None, True, limit, offset)
    return [_product_info(p) for p in products], total


def find_by_codes(session: Session, codes: Iterable[str]) -> dict[str, set[CodeMatch]]:
    """Products by SKU (any case) or barcode, with the lowercase code as key.

    A code can match two products (the SKU of one is the barcode of another):
    the caller decides, so the wrong product is never picked silently.
    """
    wanted = {code.lower() for code in codes}
    matches: dict[str, set[CodeMatch]] = {code: set() for code in wanted}
    sku, barcode = func.lower(Product.sku), func.lower(Product.barcode)
    for column in (sku, barcode):
        rows = session.execute(select(column, Product.id, Product.active).where(column.in_(wanted)))
        for code, product_id, active in rows:
            matches[code].add(CodeMatch(product_id, active, 1))
    box_barcode = func.lower(Presentation.barcode)
    rows = session.execute(
        select(box_barcode, Product.id, Product.active, Presentation.factor)
        .join(Product, Product.id == Presentation.product_id)
        .where(box_barcode.in_(wanted))
    )
    for code, product_id, active, factor in rows:
        matches[code].add(CodeMatch(product_id, active, factor))
    return matches


def get_location(session: Session, location_id: int) -> LocationInfo | None:
    """A location, or None."""
    location = session.get(Location, location_id)
    return LocationInfo(location.id, location.name, location.active) if location else None


def active_locations(session: Session) -> list[LocationInfo]:
    """Every active store and warehouse, sorted by name."""
    return [
        LocationInfo(loc.id, loc.name, loc.active)
        for loc in repo.list_all(session, Location, only_active=True)
    ]


def location_names(session: Session, location_ids: Iterable[int]) -> dict[int, str]:
    """{location_id: name} in one query, active or not, for lists."""
    ids = set(location_ids)
    if not ids:
        return {}
    rows = session.execute(select(Location.id, Location.name).where(Location.id.in_(ids)))
    return {location_id: name for location_id, name in rows}


def supplier_names(session: Session, supplier_ids: Iterable[int]) -> dict[int, str]:
    """{supplier_id: business name} in one query, active or not, for lists."""
    ids = set(supplier_ids)
    if not ids:
        return {}
    rows = session.execute(select(Supplier.id, Supplier.business_name).where(Supplier.id.in_(ids)))
    return {supplier_id: name for supplier_id, name in rows}


def supplier_is_active(session: Session, supplier_id: int) -> bool:
    """Tell whether the supplier exists and is active."""
    supplier = session.get(Supplier, supplier_id)
    return supplier is not None and supplier.active


@dataclass(frozen=True)
class MinimumInfo:
    """The alert threshold of an active product in an active location."""

    product_id: int
    sku: str
    product_name: str
    location_id: int
    location_name: str
    quantity: int


def every_minimum(session: Session) -> list[MinimumInfo]:
    """Every threshold above 0 of active products and locations, in one query."""
    rows = session.execute(
        select(
            Product.id, Product.sku, Product.name, Location.id, Location.name, MinimumStock.quantity
        )
        .select_from(MinimumStock)
        .join(Product, Product.id == MinimumStock.product_id)
        .join(Location, Location.id == MinimumStock.location_id)
        .where(Product.active, Location.active, MinimumStock.quantity > 0)
        .order_by(Product.name, Location.name)
    )
    return [MinimumInfo(*row) for row in rows]


def minimum_stock(session: Session, product_ids: Iterable[int]) -> dict[tuple[int, int], int]:
    """Alert thresholds of these products: {(product_id, location_id): quantity}."""
    ids = list(product_ids)
    if not ids:
        return {}
    rows = session.scalars(select(MinimumStock).where(MinimumStock.product_id.in_(ids)))
    return {(row.product_id, row.location_id): row.quantity for row in rows}


__all__ = [
    "CodeMatch",
    "CustomerInfo",
    "LocationInfo",
    "PresentationInfo",
    "ProductInfo",
    "active_locations",
    "customer_names",
    "describe_presentations",
    "describe_products",
    "find_by_codes",
    "get_customer",
    "get_location",
    "get_presentation",
    "get_product",
    "every_minimum",
    "location_names",
    "minimum_stock",
    "presentations_of",
    "search_products",
    "supplier_is_active",
    "supplier_names",
]
