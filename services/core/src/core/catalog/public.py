"""Public face of the catalog for the other modules of core (ADR-0003, DT-1).

Other modules (stock now, orders and dispatch later) may import ONLY this file
from the catalog, never its models, repository or service. import-linter checks
it in CI. That keeps the catalog replaceable: if one day it becomes its own
service, only these functions need a new implementation (for example, HTTP calls).
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.catalog import repository as repo
from core.catalog.models import Location, MinimumStock, Presentation, Product, Supplier


@dataclass(frozen=True)
class PresentationInfo:
    """What other modules need to know about a presentation."""

    id: int
    product_id: int
    name: str
    factor: int
    active: bool
    product_active: bool


@dataclass(frozen=True)
class ProductInfo:
    """A product as other modules see it, with its active presentations."""

    id: int
    sku: str
    name: str
    base_unit: str
    active: bool
    presentations: tuple[tuple[str, int], ...]  # (name, factor), largest factor first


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
        ((p.name, p.factor) for p in product.presentations if p.active),
        key=lambda item: -item[1],
    )
    return ProductInfo(
        product.id, product.sku, product.name, product.base_unit, product.active,
        tuple(presentations),
    )  # fmt: skip


def get_presentation(session: Session, presentation_id: int) -> PresentationInfo | None:
    """A presentation with its product's status, or None."""
    presentation = repo.get_presentation(session, presentation_id)
    if presentation is None:
        return None
    return PresentationInfo(
        presentation.id, presentation.product_id, presentation.name, presentation.factor,
        presentation.active, presentation.product.active,
    )  # fmt: skip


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


def supplier_is_active(session: Session, supplier_id: int) -> bool:
    """Tell whether the supplier exists and is active."""
    supplier = session.get(Supplier, supplier_id)
    return supplier is not None and supplier.active


def minimum_stock(session: Session, product_ids: Iterable[int]) -> dict[tuple[int, int], int]:
    """Alert thresholds of these products: {(product_id, location_id): quantity}."""
    ids = list(product_ids)
    if not ids:
        return {}
    rows = session.scalars(select(MinimumStock).where(MinimumStock.product_id.in_(ids)))
    return {(row.product_id, row.location_id): row.quantity for row in rows}


__all__ = [
    "CodeMatch",
    "LocationInfo",
    "PresentationInfo",
    "ProductInfo",
    "active_locations",
    "find_by_codes",
    "get_location",
    "get_presentation",
    "get_product",
    "minimum_stock",
    "search_products",
    "supplier_is_active",
]
