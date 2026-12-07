"""Initial inventory of a location: the physical count, from Excel, only once (UC-09, rule 16).

All or nothing: if any row has a problem, nothing is saved and every problem is
reported. It ends as an approved INITIAL_COUNT adjustment, so the stock changes
through apply_movements() like any other operation.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from almacen_security import TokenClaims
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import service as audit
from core.catalog import public as catalog
from core.db import retry_once_on_deadlock
from core.errors import BusinessRuleError, ConflictError, NotFoundError
from core.excel import RowError, SheetFormat, integer_cell, read_sheets, reject_example, text_cell
from core.stock import repository as repo
from core.stock.models import Adjustment, AdjustmentLine
from core.stock.schemas import InitialInventoryReport
from core.stock.service import Change, apply_movements

SHEET = "Conteo"
HEADERS = ["SKU o código de barras", "Cantidad contada (unidades base)"]


@dataclass(frozen=True)
class CountRow:
    """A row of the count: a SKU or barcode and the base units found."""

    row: int
    code: str
    quantity: int


def _count_row(row: int, cells: tuple) -> CountRow:
    """Read a row of "Conteo". 0 is valid: the product was looked for and there is none."""
    code = text_cell(cells[0], HEADERS[0], max_length=40)
    reject_example(code)
    return CountRow(row, code, integer_cell(cells[1], HEADERS[1], minimum=0))


def _match_products(
    session: Session, rows: list[CountRow], errors: list[RowError]
) -> dict[int, int]:
    """Counted units per product. Rows that cannot be trusted become errors."""
    matches = catalog.find_by_codes(session, (row.code for row in rows))
    counted: dict[int, int] = {}
    first_row: dict[int, int] = {}
    for row in rows:
        found = matches[row.code.lower()]
        match = next(iter(found), None)
        if match is None:
            problem = f"No existe un producto con el código {row.code}"
        elif len(found) > 1:
            problem = f"El código {row.code} corresponde a más de un producto"
        elif match.factor != 1:
            # 3 boxes written as "3" would load 3 units instead of 36.
            problem = (
                f"El código {row.code} es de una presentación de {match.factor} unidades: "
                "use el SKU del producto y cuente en unidades base"
            )
        elif not match.active:
            problem = f"El producto {row.code} está inactivo"
        elif match.product_id in first_row:
            problem = f"El producto ya está en la fila {first_row[match.product_id]}"
        else:
            first_row[match.product_id] = row.row
            counted[match.product_id] = row.quantity
            continue
        errors.append(RowError(SHEET, row.row, problem))
    return counted


def _require_empty_location(session: Session, location_id: int) -> None:
    """The count is the starting point: loading it over existing stock would count it twice."""
    if repo.has_initial_count(session, location_id):
        raise ConflictError("This location already has an initial inventory: use adjustments")
    if repo.location_has_stock(session, location_id):
        raise ConflictError("This location already has stock: use adjustments")


@retry_once_on_deadlock
def load(
    session: Session, user: TokenClaims, location_id: int, content: bytes, dry_run: bool
) -> InitialInventoryReport:
    """Check the file and, unless dry_run, load it in one transaction."""
    rows, errors = read_sheets(content, {SHEET: SheetFormat(HEADERS, _count_row)})
    with session.begin():
        location = catalog.get_location(session, location_id)
        if location is None:
            raise NotFoundError("The location does not exist")
        if not location.active:
            raise BusinessRuleError("The location is inactive")
        _require_empty_location(session, location_id)
        counted = _match_products(session, rows[SHEET], errors)
        stock = {product: quantity for product, quantity in counted.items() if quantity}
        if not stock and not errors:
            errors.append(RowError(SHEET, 0, "El archivo no tiene ninguna cantidad mayor que 0"))
        report = InitialInventoryReport(
            dry_run=dry_run,
            products=len(stock),
            units=sum(stock.values()),
            errors=sorted(errors, key=lambda error: error.row),
        )
        if not errors and not dry_run:
            report.adjustment_id = _save(session, user, location_id, stock)
    return report


def _save(session: Session, user: TokenClaims, location_id: int, stock: dict[int, int]) -> int:
    """Create the approved adjustment and its movements. Returns the adjustment id."""
    # Lock first, then look again: a receipt may have arrived since the first check.
    repo.lock_balances(session, ((product, location_id) for product in stock))
    _require_empty_location(session, location_id)
    adjustment = Adjustment(
        location_id=location_id,
        reason="INITIAL_COUNT",
        status="APPROVED",
        requested_by_id=user.user_id,
        requested_by_name=user.name,
        decided_by_id=user.user_id,
        decided_by_name=user.name,
        decided_at=datetime.now(UTC),
        lines=[AdjustmentLine(product_id=p, quantity=q) for p, q in stock.items()],
    )
    session.add(adjustment)
    try:
        session.flush()
    except IntegrityError as error:  # Two files at once: the unique index lets only one in.
        raise ConflictError("This location already has an initial inventory") from error
    changes = [Change(p, location_id, q, "ADJUSTMENT") for p, q in stock.items()]
    apply_movements(session, user, changes, "adjustment", adjustment.id)
    audit.record(
        session,
        user,
        "inventory.initial_load",
        "adjustment",
        adjustment.id,
        after={"location_id": location_id, "products": len(stock), "units": sum(stock.values())},
    )
    return adjustment.id
