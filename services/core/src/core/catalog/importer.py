"""Read the product template (docs/plantillas/Plantilla_Productos.xlsx) into typed rows.

Every problem is collected with its sheet and row, instead of stopping at the
first one, so the owner can fix the whole file at once (HU-10). Messages are in
Spanish because the owner reads them next to the Spanish template.

openpyxl uses defusedxml when it is installed (it is a dependency): a crafted
file cannot use XML tricks to exhaust memory (OWASP A05).
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any

from openpyxl import load_workbook

MAX_ROWS_PER_SHEET = 5000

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
YES_NO = {"SI": True, "SÍ": True, "NO": False}


@dataclass
class RowError:
    """A problem in one row of one sheet (row 0 = the whole file or sheet)."""

    sheet: str
    row: int
    message: str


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


class _CellError(Exception):
    """A value that cannot be used; becomes a RowError of its row."""


# ---------- cell readers ----------


def _text(value: Any, column: str, required: bool = True, max_length: int = 200) -> str | None:
    """A text cell. Whole numbers typed by Excel (e.g. a barcode) become their digits."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise _CellError(f"Falta «{column}»")
        return None
    if len(text) > max_length:
        raise _CellError(f"«{column}» tiene más de {max_length} caracteres")
    return text


def _integer(value: Any, column: str, minimum: int) -> int:
    """A whole number not below the minimum."""
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise _CellError(f"«{column}» debe ser un número entero") from None
    if value is None or number != number.to_integral_value():
        raise _CellError(f"«{column}» debe ser un número entero")
    if number < minimum:
        raise _CellError(f"«{column}» debe ser al menos {minimum}")
    return int(number)


def _money(value: Any, column: str, required: bool) -> Decimal | None:
    """An amount in soles with at most 2 decimals (never float in the database)."""
    if value is None or str(value).strip() == "":
        if required:
            raise _CellError(f"Falta «{column}»")
        return None
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation:
        raise _CellError(f"«{column}» debe ser un monto") from None
    if amount != amount.quantize(Decimal("0.01")):
        raise _CellError(f"«{column}» admite como máximo 2 decimales")
    return amount.quantize(Decimal("0.01"))


def _choice(value: Any, column: str, options: dict[str, Any]) -> Any:
    """One of a fixed list of values, written in any case."""
    key = _text(value, column).upper()
    if key not in options:
        raise _CellError(f"«{column}» debe ser {' o '.join(sorted(set(options)))}")
    return options[key]


def _not_an_example(sku_or_name: str) -> None:
    """The grey example rows of the template must be deleted before importing."""
    if sku_or_name.upper().startswith("EJ-") or "EJEMPLO" in sku_or_name.upper():
        raise _CellError("Es una fila de ejemplo: bórrela antes de importar")


# ---------- row readers ----------


def _location(row: int, cells: tuple) -> LocationRow:
    """Read a row of "Ubicaciones"."""
    name = _text(cells[0], "Nombre", max_length=60)
    _not_an_example(name)
    location_type = _choice(cells[1], "Tipo", LOCATION_TYPES)
    return LocationRow(row, name, location_type, _text(cells[2], "Dirección", False, 200))


def _product(row: int, cells: tuple) -> ProductRow:
    """Read a row of "Productos"."""
    sku = _text(cells[0], "SKU", max_length=40)
    _not_an_example(sku)
    return ProductRow(
        row=row,
        sku=sku,
        barcode=_text(cells[1], "Código de barras", False, 32),
        name=_text(cells[2], "Nombre"),
        category=_text(cells[3], "Categoría", max_length=60),
        brand=_text(cells[4], "Marca", False, 60),
        base_unit=_text(cells[5], "Unidad base", max_length=20).upper(),
        cost=_money(cells[6], "Costo por unidad base (S/)", required=False),
        active=_choice(cells[7], "Activo", YES_NO),
    )


def _presentation(row: int, cells: tuple) -> PresentationRow:
    """Read a row of "Presentaciones"."""
    sku = _text(cells[0], "SKU", max_length=40)
    _not_an_example(sku)
    return PresentationRow(
        row=row,
        sku=sku,
        name=_text(cells[1], "Presentación", max_length=30).upper(),
        factor=_integer(cells[2], "Factor", minimum=1),
        barcode=_text(cells[3], "Código de barras", False, 32),
    )


def _price(row: int, cells: tuple) -> PriceRow:
    """Read a row of "Precios"."""
    sku = _text(cells[0], "SKU", max_length=40)
    _not_an_example(sku)
    price = _money(cells[3], "Precio con IGV (S/)", required=True)
    if price <= 0:
        raise _CellError("«Precio con IGV (S/)» debe ser mayor que 0")
    return PriceRow(
        row=row,
        sku=sku,
        presentation=_text(cells[1], "Presentación", max_length=30).upper(),
        min_quantity=_integer(cells[2], "Desde cantidad", minimum=1),
        price=price,
    )


def _minimum_stock(row: int, cells: tuple) -> MinimumStockRow:
    """Read a row of "Stock mínimo"."""
    sku = _text(cells[0], "SKU", max_length=40)
    _not_an_example(sku)
    return MinimumStockRow(
        row=row,
        sku=sku,
        location=_text(cells[1], "Ubicación", max_length=60),
        quantity=_integer(cells[2], "Stock mínimo (unidades base)", minimum=0),
    )


READERS = {
    "Ubicaciones": ("locations", _location),
    "Productos": ("products", _product),
    "Presentaciones": ("presentations", _presentation),
    "Precios": ("prices", _price),
    "Stock mínimo": ("minimum_stock", _minimum_stock),
}


def _read_sheet(sheet, name: str, parsed: ParsedTemplate) -> None:
    """Check the headers, then read every non-empty row of one sheet."""
    expected = COLUMNS[name]
    rows = sheet.iter_rows(values_only=True)
    headers = [str(h).strip() if h is not None else "" for h in next(rows, ())][: len(expected)]
    if headers != expected:
        parsed.errors.append(
            RowError(name, 1, "Los encabezados no coinciden con la plantilla: no los modifique")
        )
        return
    attribute, reader = READERS[name]
    for number, cells in enumerate(rows, start=2):
        cells = tuple(cells[: len(expected)]) + (None,) * (len(expected) - len(cells))
        if all(cell is None or str(cell).strip() == "" for cell in cells):
            continue
        if number > MAX_ROWS_PER_SHEET + 1:
            parsed.errors.append(RowError(name, number, f"Máximo {MAX_ROWS_PER_SHEET} filas"))
            return
        try:
            getattr(parsed, attribute).append(reader(number, cells))
        except _CellError as error:
            parsed.errors.append(RowError(name, number, str(error)))


def read_template(content: bytes) -> ParsedTemplate:
    """Read the whole file. Problems never raise: they are returned in parsed.errors."""
    parsed = ParsedTemplate()
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001  (any unreadable file gets the same answer)
        parsed.errors.append(RowError("Archivo", 0, "No es un archivo Excel (.xlsx) válido"))
        return parsed
    try:
        for name in COLUMNS:
            if name not in workbook.sheetnames:
                parsed.errors.append(RowError(name, 0, "Falta la hoja en el archivo"))
                continue
            _read_sheet(workbook[name], name, parsed)
    finally:
        workbook.close()
    return parsed
