"""Read the product template (docs/plantillas/Plantilla_Productos.xlsx) into typed rows.

The generic part (opening the file, checking headers, collecting every problem)
lives in core/excel.py; here is only what is specific to this template (HU-10).
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from core.excel import (
    CellError,
    RowError,
    SheetFormat,
    integer_cell,
    read_sheets,
    reject_example,
    text_cell,
)

COLUMNS = {
    "Ubicaciones": ["Nombre", "Tipo", "Dirección"],
    "Productos": [
        "SKU", "Código de barras", "Nombre", "Categoría", "Marca", "Unidad base",
        "Costo por unidad base (S/)", "Activo",
    ],
    "Presentaciones": ["SKU", "Presentación", "Factor", "Código de barras"],
    "Precios": ["SKU", "Presentación", "Desde cantidad", "Precio con IGV (S/)"],
    "Stock mínimo": ["SKU", "Ubicación", "Stock mínimo (unidades base)"],
}  # fmt: skip
LOCATION_TYPES = {"TIENDA": "STORE", "ALMACEN": "WAREHOUSE", "ALMACÉN": "WAREHOUSE"}
MAX_MONEY = Decimal(10) ** 10  # NUMERIC(12,2) in the database.
YES_NO = {"SI": True, "SÍ": True, "NO": False}


@dataclass
class LocationRow:
    """A row of "Ubicaciones"."""

    row: int
    name: str
    type: str
    address: str | None


@dataclass
class ProductRow:
    """A row of "Productos"."""

    row: int
    sku: str
    barcode: str | None
    name: str
    category: str
    brand: str | None
    base_unit: str
    cost: Decimal | None
    active: bool


@dataclass
class PresentationRow:
    """A row of "Presentaciones"."""

    row: int
    sku: str
    name: str
    factor: int
    barcode: str | None


@dataclass
class PriceRow:
    """A row of "Precios"."""

    row: int
    sku: str
    presentation: str
    min_quantity: int
    price: Decimal


@dataclass
class MinimumStockRow:
    """A row of "Stock mínimo"."""

    row: int
    sku: str
    location: str
    quantity: int


@dataclass
class ParsedTemplate:
    """Everything read from the file, plus the problems found while reading it."""

    locations: list[LocationRow] = field(default_factory=list)
    products: list[ProductRow] = field(default_factory=list)
    presentations: list[PresentationRow] = field(default_factory=list)
    prices: list[PriceRow] = field(default_factory=list)
    minimum_stock: list[MinimumStockRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


# ---------- cell readers ----------


def _money(value: Any, column: str, required: bool) -> Decimal | None:
    """An amount in soles with at most 2 decimals (never float in the database)."""
    if value is None or str(value).strip() == "":
        if required:
            raise CellError(f"Falta «{column}»")
        return None
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation:
        raise CellError(f"«{column}» debe ser un monto") from None
    if not amount.is_finite() or abs(amount) >= MAX_MONEY:
        raise CellError(f"«{column}» debe ser un monto")
    if amount != amount.quantize(Decimal("0.01")):
        raise CellError(f"«{column}» admite como máximo 2 decimales")
    return amount.quantize(Decimal("0.01"))


def _choice(value: Any, column: str, options: dict[str, Any]) -> Any:
    """One of a fixed list of values, written in any case."""
    key = text_cell(value, column).upper()
    if key not in options:
        raise CellError(f"«{column}» debe ser {' o '.join(sorted(set(options)))}")
    return options[key]


# ---------- row readers ----------


def _location(row: int, cells: tuple) -> LocationRow:
    """Read a row of "Ubicaciones"."""
    name = text_cell(cells[0], "Nombre", max_length=60)
    reject_example(name)
    location_type = _choice(cells[1], "Tipo", LOCATION_TYPES)
    return LocationRow(row, name, location_type, text_cell(cells[2], "Dirección", False, 200))


def _product(row: int, cells: tuple) -> ProductRow:
    """Read a row of "Productos"."""
    sku = text_cell(cells[0], "SKU", max_length=40)
    reject_example(sku)
    return ProductRow(
        row=row,
        sku=sku,
        barcode=text_cell(cells[1], "Código de barras", False, 32),
        name=text_cell(cells[2], "Nombre"),
        category=text_cell(cells[3], "Categoría", max_length=60),
        brand=text_cell(cells[4], "Marca", False, 60),
        base_unit=text_cell(cells[5], "Unidad base", max_length=20).upper(),
        cost=_money(cells[6], "Costo por unidad base (S/)", required=False),
        active=_choice(cells[7], "Activo", YES_NO),
    )


def _presentation(row: int, cells: tuple) -> PresentationRow:
    """Read a row of "Presentaciones"."""
    sku = text_cell(cells[0], "SKU", max_length=40)
    reject_example(sku)
    return PresentationRow(
        row=row,
        sku=sku,
        name=text_cell(cells[1], "Presentación", max_length=30).upper(),
        factor=integer_cell(cells[2], "Factor", minimum=1),
        barcode=text_cell(cells[3], "Código de barras", False, 32),
    )


def _price(row: int, cells: tuple) -> PriceRow:
    """Read a row of "Precios"."""
    sku = text_cell(cells[0], "SKU", max_length=40)
    reject_example(sku)
    price = _money(cells[3], "Precio con IGV (S/)", required=True)
    if price <= 0:
        raise CellError("«Precio con IGV (S/)» debe ser mayor que 0")
    return PriceRow(
        row=row,
        sku=sku,
        presentation=text_cell(cells[1], "Presentación", max_length=30).upper(),
        min_quantity=integer_cell(cells[2], "Desde cantidad", minimum=1),
        price=price,
    )


def _minimum_stock(row: int, cells: tuple) -> MinimumStockRow:
    """Read a row of "Stock mínimo"."""
    sku = text_cell(cells[0], "SKU", max_length=40)
    reject_example(sku)
    return MinimumStockRow(
        row=row,
        sku=sku,
        location=text_cell(cells[1], "Ubicación", max_length=60),
        quantity=integer_cell(cells[2], "Stock mínimo (unidades base)", minimum=0),
    )


READERS = {
    "Ubicaciones": ("locations", _location),
    "Productos": ("products", _product),
    "Presentaciones": ("presentations", _presentation),
    "Precios": ("prices", _price),
    "Stock mínimo": ("minimum_stock", _minimum_stock),
}


def read_template(content: bytes) -> ParsedTemplate:
    """Read the whole file. Problems never raise: they are returned in parsed.errors."""
    formats = {name: SheetFormat(COLUMNS[name], reader) for name, (_, reader) in READERS.items()}
    rows, errors = read_sheets(content, formats)
    by_attribute = {attribute: rows[name] for name, (attribute, _) in READERS.items()}
    return ParsedTemplate(**by_attribute, errors=errors)
