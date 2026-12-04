"""Build the initial inventory template (Excel): the physical count of ONE location (HU-14).

Run from the repo root:
    uv run --with openpyxl python docs/plantillas/build_plantilla_inventario.py

The example rows are fictitious and shaded grey.
"""

from pathlib import Path

from build_plantilla_productos import (
    EXAMPLE_FILL,
    EXAMPLE_FONT,
    HEADER_FONT,
    MAX_ROWS,
    REQUIRED_FILL,
    add_number,
)
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

OUTPUT = Path(__file__).with_name("Plantilla_Inventario_Inicial.xlsx")

INSTRUCTIONS = [
    "Plantilla de inventario inicial",
    "Usen UN archivo por cada tienda o almacén. Se carga una sola vez por lugar; después, las diferencias se corrigen con ajustes.",
    "Cuenten con el local cerrado y carguen el archivo antes de volver a vender.",
    "Escriban el SKU o el código de barras del producto, y cuántas unidades base hay (lapiceros sueltos, no cajas).",
    "Si hay 3 cajas de 12, escriban 36. No usen el código de barras de la caja.",
    "Cada producto va en una sola fila: si está en varios estantes, sumen las cantidades.",
    "Borren las filas grises: son ejemplos.",
]
HEADERS = [("SKU o código de barras", 28), ("Cantidad contada (unidades base)", 34)]
EXAMPLES = [("EJ-0001", 36), ("EJ-0002", 10)]


def build() -> None:
    """Write the workbook: instructions and the sheet to fill in."""
    wb = Workbook()
    intro = wb.active
    intro.title = "Instrucciones"
    intro.column_dimensions["A"].width = 120
    for row, text in enumerate(INSTRUCTIONS, start=1):
        cell = intro.cell(row=row, column=1, value=text)
        cell.font = Font(bold=row == 1, size=14 if row == 1 else 11)
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    ws = wb.create_sheet("Conteo")
    ws.freeze_panes = "A2"
    for col, (title, width) in enumerate(HEADERS, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.fill, cell.font = REQUIRED_FILL, HEADER_FONT
        ws.column_dimensions[cell.column_letter].width = width
    for row, values in enumerate(EXAMPLES, start=2):
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.fill, cell.font = EXAMPLE_FILL, EXAMPLE_FONT
    add_number(ws, "B", "whole", 0, "La cantidad debe ser un entero mayor o igual a 0")
    # Codes are text: as numbers, Excel would drop leading zeros (0750... -> 750...).
    for row in range(2, MAX_ROWS + 1):
        ws.cell(row=row, column=1).number_format = "@"

    wb.save(OUTPUT)
    print(f"Plantilla creada: {OUTPUT}")


if __name__ == "__main__":
    build()
