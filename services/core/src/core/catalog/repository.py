"""Database queries of the catalog. No business rules here (docs/06 D1.11)."""

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from core.catalog.models import (
    Brand,
    Category,
    Customer,
    Location,
    MinimumStock,
    Presentation,
    Product,
    Supplier,
)

NamedModel = type[Category] | type[Brand] | type[Location]

# Searches ignore case and Spanish accents: on a phone people type "lapiz" for "Lápiz"
# and "nino" for "Niño". translate() is built into PostgreSQL (no extension needed).
_ACCENTED = "ÁÉÍÓÚÜÑáéíóúüñ"
_PLAIN = "AEIOUUNaeiouun"
_FOLD = str.maketrans(_ACCENTED, _PLAIN)


def _folded(column):
    """The column without accents and in lower case, for a search."""
    return func.lower(func.translate(column, _ACCENTED, _PLAIN))


def _contains(text: str) -> str:
    """LIKE pattern for 'contains the text', folded like _folded.

    The backslash (the escape character) is escaped first, then % and _, so a
    search for "50%" or "a_b" looks for those characters literally.
    """
    folded = text.strip().translate(_FOLD).lower()
    escaped = folded.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


def list_all(session: Session, model: NamedModel, only_active: bool) -> list:
    """All categories, brands or locations, sorted by name."""
    query = select(model).order_by(func.lower(model.name))
    if only_active:
        query = query.where(model.active.is_(True))
    return list(session.scalars(query))


def name_taken(session: Session, model: NamedModel, name: str, exclude_id: int | None) -> bool:
    """Tell whether another row already uses this name (case-insensitive)."""
    query = select(model.id).where(func.lower(model.name) == name.lower())
    if exclude_id is not None:
        query = query.where(model.id != exclude_id)
    return session.scalar(query.limit(1)) is not None


def sku_taken(session: Session, sku: str) -> bool:
    """Tell whether a product already uses this SKU (case-insensitive)."""
    return session.scalar(select(exists().where(func.lower(Product.sku) == sku.lower())))


def barcode_taken(
    session: Session,
    barcode: str,
    exclude_product_id: int | None = None,
    exclude_presentation_id: int | None = None,
) -> bool:
    """Tell whether a product OR a presentation already uses this barcode.

    Both are checked together: a scanned code must point to exactly one thing.
    """
    product_query = select(Product.id).where(Product.barcode == barcode)
    if exclude_product_id is not None:
        product_query = product_query.where(Product.id != exclude_product_id)
    presentation_query = select(Presentation.id).where(Presentation.barcode == barcode)
    if exclude_presentation_id is not None:
        presentation_query = presentation_query.where(Presentation.id != exclude_presentation_id)
    return (
        session.scalar(product_query.limit(1)) is not None
        or session.scalar(presentation_query.limit(1)) is not None
    )


def _with_presentations():
    """Load presentations and their prices in two extra queries (not one per product)."""
    return selectinload(Product.presentations).selectinload(Presentation.price_tiers)


def get_product(session: Session, product_id: int) -> Product | None:
    """A product with its presentations and prices."""
    return session.scalar(
        select(Product).where(Product.id == product_id).options(_with_presentations())
    )


def search_products(
    session: Session,
    text: str | None,
    category_id: int | None,
    only_active: bool,
    limit: int,
    offset: int,
) -> tuple[list[Product], int]:
    """Products whose name contains the text, or whose SKU or barcode equals it."""
    conditions = []
    if text:
        lowered = text.strip().lower()
        pattern = _contains(text)
        conditions.append(
            or_(
                _folded(Product.name).like(pattern, escape="\\"),
                func.lower(Product.sku) == lowered,
                Product.barcode == text.strip(),
            )
        )
    if category_id is not None:
        conditions.append(Product.category_id == category_id)
    if only_active:
        conditions.append(Product.active.is_(True))

    total = session.scalar(select(func.count(Product.id)).where(*conditions))
    page = session.scalars(
        select(Product)
        .where(*conditions)
        .options(_with_presentations())
        .order_by(func.lower(Product.name), Product.id)
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


def get_presentation(session: Session, presentation_id: int) -> Presentation | None:
    """A presentation with its prices and its product."""
    return session.scalar(
        select(Presentation)
        .where(Presentation.id == presentation_id)
        .options(selectinload(Presentation.price_tiers), selectinload(Presentation.product))
    )


def presentation_name_taken(
    session: Session, product_id: int, name: str, exclude_id: int | None = None
) -> bool:
    """Tell whether the product already has a presentation with this name."""
    query = select(Presentation.id).where(
        Presentation.product_id == product_id, Presentation.name == name
    )
    if exclude_id is not None:
        query = query.where(Presentation.id != exclude_id)
    return session.scalar(query.limit(1)) is not None


def get_minimum_stock(session: Session, product_id: int, location_id: int) -> MinimumStock | None:
    """The alert threshold of a product in a location, if any."""
    return session.get(MinimumStock, (product_id, location_id))


def minimums_of(session: Session, product_id: int) -> list[MinimumStock]:
    """Every alert threshold of a product, one per location that has it."""
    return list(session.scalars(select(MinimumStock).where(MinimumStock.product_id == product_id)))


def document_taken(
    session: Session, document_type: str, document_number: str, exclude_id: int | None = None
) -> bool:
    """Tell whether another customer already has this document."""
    query = select(Customer.id).where(
        Customer.document_type == document_type, Customer.document_number == document_number
    )
    if exclude_id is not None:
        query = query.where(Customer.id != exclude_id)
    return session.scalar(query.limit(1)) is not None


def search_customers(
    session: Session, text: str | None, only_active: bool, limit: int, offset: int
) -> tuple[list[Customer], int]:
    """Customers whose name contains the text, or whose document number equals it."""
    conditions = []
    if text:
        pattern = _contains(text)
        conditions.append(
            or_(
                _folded(Customer.name).like(pattern, escape="\\"),
                Customer.document_number == text.strip(),
            )
        )
    if only_active:
        conditions.append(Customer.active.is_(True))
    total = session.scalar(select(func.count(Customer.id)).where(*conditions))
    page = session.scalars(
        select(Customer)
        .where(*conditions)
        .order_by(func.lower(Customer.name), Customer.id)
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0


def ruc_taken(session: Session, ruc: str) -> bool:
    """Tell whether a supplier already has this RUC."""
    return session.scalar(select(Supplier.id).where(Supplier.ruc == ruc).limit(1)) is not None


def search_suppliers(
    session: Session, text: str | None, only_active: bool, limit: int, offset: int
) -> tuple[list[Supplier], int]:
    """Suppliers whose business name contains the text, or whose RUC equals it."""
    conditions = []
    if text:
        pattern = _contains(text)
        conditions.append(
            or_(
                _folded(Supplier.business_name).like(pattern, escape="\\"),
                Supplier.ruc == text.strip(),
            )
        )
    if only_active:
        conditions.append(Supplier.active.is_(True))
    total = session.scalar(select(func.count(Supplier.id)).where(*conditions))
    page = session.scalars(
        select(Supplier)
        .where(*conditions)
        .order_by(func.lower(Supplier.business_name), Supplier.id)
        .limit(limit)
        .offset(offset)
    )
    return list(page), total or 0
