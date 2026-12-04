"""Read Excel files sent by users. Shared by the catalog import and the initial inventory.

Every problem is collected with its sheet and row, instead of stopping at the
first one, so the owner can fix the whole file at once. Messages are in Spanish
because the owner reads them next to the Spanish template.

openpyxl uses defusedxml when it is installed (it is a dependency): a crafted
file cannot use XML tricks to exhaust memory (OWASP A05).
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any

from fastapi import HTTPException, UploadFile, status
from openpyxl import load_workbook

MAX_FILE_BYTES = 10 * 1024 * 1024  # Same limit as the gateway (Caddy).
MAX_ROWS_PER_SHEET = 5000
MAX_INTEGER = 1_000_000  # Same limit as the quantities of the API.


@dataclass
class RowError:
    """A problem in one row of one sheet (row 0 = the whole file or sheet)."""

    sheet: str
    row: int
    message: str


class CellError(Exception):
    """A value that cannot be used; becomes a RowError of its row."""


@dataclass(frozen=True)
class SheetFormat:
    """What a sheet must look like: its headers and how to read one row."""

    headers: list[str]
    read_row: Callable[[int, tuple], Any]


def read_upload(file: UploadFile) -> bytes:
    """Content of an uploaded .xlsx file of at most 10 MB (422 or 413 otherwise)."""
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Send the template as an .xlsx file"
        )
    content = file.file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 10 MB")
    return content


def text_cell(value: Any, column: str, required: bool = True, max_length: int = 200) -> str | None:
    """A text cell. Whole numbers typed by Excel (e.g. a barcode) become their digits."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise CellError(f"Falta «{column}»")
        return None
    if len(text) > max_length:
        raise CellError(f"«{column}» tiene más de {max_length} caracteres")
    return text


def integer_cell(value: Any, column: str, minimum: int) -> int:
    """A whole number between the minimum and MAX_INTEGER."""
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        raise CellError(f"«{column}» debe ser un número entero") from None
    if not number.is_finite() or number != number.to_integral_value():
        raise CellError(f"«{column}» debe ser un número entero")
    if number < minimum:
        raise CellError(f"«{column}» debe ser al menos {minimum}")
    if number > MAX_INTEGER:
        raise CellError(f"«{column}» debe ser como máximo {MAX_INTEGER}")
    return int(number)


def reject_example(code_or_name: str) -> None:
    """The grey example rows of the templates must be deleted before importing."""
    if code_or_name.upper().startswith("EJ-") or "EJEMPLO" in code_or_name.upper():
        raise CellError("Es una fila de ejemplo: bórrela antes de importar")


def _read_sheet(sheet, name: str, layout: SheetFormat, errors: list[RowError]) -> list[Any]:
    """Check the headers, then read every non-empty row of one sheet."""
    width = len(layout.headers)
    rows = sheet.iter_rows(values_only=True)
    headers = [str(h).strip() if h is not None else "" for h in next(rows, ())][:width]
    if headers != layout.headers:
        errors.append(
            RowError(name, 1, "Los encabezados no coinciden con la plantilla: no los modifique")
        )
        return []
    result = []
    for number, cells in enumerate(rows, start=2):
        cells = tuple(cells[:width]) + (None,) * (width - len(cells))
        if all(cell is None or str(cell).strip() == "" for cell in cells):
            continue
        if number > MAX_ROWS_PER_SHEET + 1:
            errors.append(RowError(name, number, f"Máximo {MAX_ROWS_PER_SHEET} filas"))
            break
        try:
            result.append(layout.read_row(number, cells))
        except CellError as error:
            errors.append(RowError(name, number, str(error)))
    return result


def read_sheets(
    content: bytes, sheets: dict[str, SheetFormat]
) -> tuple[dict[str, list[Any]], list[RowError]]:
    """Rows of each sheet, and every problem found. Problems never raise."""
    rows: dict[str, list[Any]] = {name: [] for name in sheets}
    errors: list[RowError] = []
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception:  # noqa: BLE001  (any unreadable file gets the same answer)
        return rows, [RowError("Archivo", 0, "No es un archivo Excel (.xlsx) válido")]
    try:
        for name, layout in sheets.items():
            if name not in workbook.sheetnames:
                errors.append(RowError(name, 0, "Falta la hoja en el archivo"))
                continue
            rows[name] = _read_sheet(workbook[name], name, layout, errors)
    finally:
        workbook.close()
    return rows, errors
