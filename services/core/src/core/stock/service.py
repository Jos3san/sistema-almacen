"""Business rules of the stock (docs/09, docs/03 rules 1, 2, 11, 13).

There is ONE way to change stock: apply_movements(). Receipts, transfers and
approved adjustments, dispatches and returns all go through it.
The stock is never edited directly (rule 1).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime

from almacen_security import TokenClaims
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import service as audit
from core.catalog import public as catalog
from core.db import retry_once_on_deadlock
from core.errors import BusinessRuleError, ConflictError, NotFoundError
from core.stock import repository as repo
from core.stock.hooks import reservation_hooks
from core.stock.models import (
    Adjustment,
    AdjustmentLine,
    Receipt,
    ReceiptLine,
    StockMovement,
    Transfer,
    TransferLine,
)
from core.stock.schemas import (
    AdjustmentCreate,
    LocationStockOut,
    LowStockOut,
    ProductStockOut,
    ReceiptCreate,
    TransferCreate,
)


@dataclass(frozen=True)
class Change:
    """One stock change of one product in one location, in base units (+ in, - out)."""

    product_id: int
    location_id: int
    quantity: int
    type: str
    only_available: bool = False  # True when it may not take reserved units (transfers)


def apply_movements(
    session: Session,
    user: TokenClaims,
    changes: list[Change],
    document_type: str,
    document_id: int,
) -> None:
    """THE way to change stock. Must run inside the caller's transaction.

    1. Lock the balances involved, always in the same order (rule 11).
    2. Check the rules: never below zero, never below what is reserved, and a
       transfer only moves what is available (rule 2).
    3. Update the balance and write the movement in the kardex with the new balance.
    The database CHECKs reject any negative balance even if this code were wrong.
    """
    balances = repo.lock_balances(session, ((c.product_id, c.location_id) for c in changes))
    for change in sorted(changes, key=lambda c: (c.product_id, c.location_id)):
        balance = balances[(change.product_id, change.location_id)]
        if change.only_available and -change.quantity > balance.available:
            raise BusinessRuleError(
                f"Product {change.product_id}: only {balance.available} units available "
                f"in location {change.location_id}"
            )
        new_physical = balance.physical + change.quantity
        if new_physical < 0:
            raise BusinessRuleError(
                f"Product {change.product_id}: the stock in location {change.location_id} "
                f"would be negative ({balance.physical} + {change.quantity})"
            )
        hooks = reservation_hooks()
        if new_physical < balance.reserved and hooks is not None:
            # Decision 2 (02/12): the orders keep what is left; the newest order
            # loses its reservation first, and that part goes back to "to get".
            balance.reserved -= hooks.release_newest(
                session, change.product_id, change.location_id, balance.reserved - new_physical
            )
        if new_physical < balance.reserved:
            raise BusinessRuleError(
                f"Product {change.product_id}: the physical stock would fall below what is "
                "reserved for orders"
            )
        balance.physical = new_physical
        if change.quantity > 0 and hooks is not None and balance.available > 0:
            # RF-42 (rule 4): stock came in, so waiting orders get it, oldest first.
            balance.reserved += hooks.fill_shortages(
                session, change.product_id, change.location_id, balance.available
            )
        session.add(
            StockMovement(
                product_id=change.product_id,
                location_id=change.location_id,
                type=change.type,
                quantity=change.quantity,
                balance_after=new_physical,
                document_type=document_type,
                document_id=document_id,
                user_id=user.user_id,
                user_name=user.name,
            )
        )
    session.flush()


def _require_location(session: Session, location_id: int) -> None:
    location = catalog.get_location(session, location_id)
    if location is None or not location.active:
        raise BusinessRuleError(f"Location {location_id} does not exist or is inactive")


def _require_product(session: Session, product_id: int) -> None:
    product = catalog.get_product(session, product_id)
    if product is None or not product.active:
        raise BusinessRuleError(f"Product {product_id} does not exist or is inactive")


# ---------- receipts (UC-11) ----------


@retry_once_on_deadlock
def create_receipt(session: Session, user: TokenClaims, data: ReceiptCreate) -> Receipt:
    """Register goods received: + quantity × factor per line, in one transaction."""
    with session.begin():
        _require_location(session, data.location_id)
        if not catalog.supplier_is_active(session, data.supplier_id):
            raise BusinessRuleError("The supplier does not exist or is inactive")
        receipt = Receipt(
            location_id=data.location_id,
            supplier_id=data.supplier_id,
            document_number=data.document_number,
            notes=data.notes,
            user_id=user.user_id,
            user_name=user.name,
        )
        per_product: dict[int, int] = defaultdict(int)
        for line in data.lines:
            presentation = catalog.get_presentation(session, line.presentation_id)
            if presentation is None or not presentation.active or not presentation.product_active:
                raise BusinessRuleError(
                    f"Presentation {line.presentation_id} does not exist or is inactive"
                )
            base = catalog.base_units(line.quantity, presentation.factor)
            receipt.lines.append(
                ReceiptLine(
                    product_id=presentation.product_id,
                    presentation_id=presentation.id,
                    quantity=line.quantity,
                    factor=presentation.factor,
                    base_quantity=base,
                )
            )
            per_product[presentation.product_id] += base
        session.add(receipt)
        session.flush()
        apply_movements(
            session,
            user,
            [Change(p, data.location_id, q, "RECEIPT") for p, q in per_product.items()],
            "receipt",
            receipt.id,
        )
        audit.record(
            session,
            user,
            "receipt.create",
            "receipt",
            receipt.id,
            after={"lines": len(data.lines), "document": data.document_number},
        )
    return receipt


# ---------- transfers (UC-12) ----------


@retry_once_on_deadlock
def create_transfer(session: Session, user: TokenClaims, data: TransferCreate) -> Transfer:
    """Move AVAILABLE stock between two locations at once (MVP: no "in transit")."""
    with session.begin():
        _require_location(session, data.from_location_id)
        _require_location(session, data.to_location_id)
        transfer = Transfer(
            from_location_id=data.from_location_id,
            to_location_id=data.to_location_id,
            notes=data.notes,
            user_id=user.user_id,
            user_name=user.name,
        )
        changes: list[Change] = []
        for line in data.lines:
            _require_product(session, line.product_id)
            transfer.lines.append(
                TransferLine(product_id=line.product_id, base_quantity=line.quantity)
            )
            changes.append(
                Change(
                    line.product_id,
                    data.from_location_id,
                    -line.quantity,
                    "TRANSFER_OUT",
                    only_available=True,
                )
            )
            changes.append(
                Change(line.product_id, data.to_location_id, line.quantity, "TRANSFER_IN")
            )
        session.add(transfer)
        session.flush()
        apply_movements(session, user, changes, "transfer", transfer.id)
        audit.record(
            session,
            user,
            "transfer.create",
            "transfer",
            transfer.id,
            after={"lines": len(data.lines)},
        )
    return transfer


# ---------- adjustments (UC-13, UC-14) ----------


def request_adjustment(session: Session, user: TokenClaims, data: AdjustmentCreate) -> Adjustment:
    """Propose an adjustment with a reason. It does NOT move stock until approved (rule 13)."""
    with session.begin():
        _require_location(session, data.location_id)
        adjustment = Adjustment(
            location_id=data.location_id,
            reason=data.reason,
            notes=data.notes,
            requested_by_id=user.user_id,
            requested_by_name=user.name,
        )
        for line in data.lines:
            _require_product(session, line.product_id)
            adjustment.lines.append(
                AdjustmentLine(product_id=line.product_id, quantity=line.quantity)
            )
        session.add(adjustment)
        session.flush()
        audit.record(
            session,
            user,
            "adjustment.request",
            "adjustment",
            adjustment.id,
            after={"reason": data.reason, "lines": len(data.lines)},
        )
    return adjustment


@retry_once_on_deadlock
def decide_adjustment(
    session: Session, user: TokenClaims, adjustment_id: int, approve: bool
) -> Adjustment:
    """Approve (moves stock) or reject a pending adjustment. Only once."""
    with session.begin():
        adjustment = repo.get_adjustment_for_update(session, adjustment_id)
        if adjustment is None:
            raise NotFoundError("The adjustment does not exist")
        if adjustment.status != "PENDING":
            raise ConflictError(f"The adjustment was already {adjustment.status.lower()}")
        adjustment.status = "APPROVED" if approve else "REJECTED"
        adjustment.decided_by_id = user.user_id
        adjustment.decided_by_name = user.name
        adjustment.decided_at = datetime.now(UTC)
        if approve:
            per_product: dict[int, int] = defaultdict(int)
            for line in adjustment.lines:
                per_product[line.product_id] += line.quantity
            apply_movements(
                session,
                user,
                [
                    Change(p, adjustment.location_id, q, "ADJUSTMENT")
                    for p, q in per_product.items()
                    if q
                ],
                "adjustment",
                adjustment.id,
            )
        try:
            session.flush()
        except IntegrityError as error:
            raise ConflictError("This location already has an initial count") from error
        audit.record(
            session,
            user,
            f"adjustment.{adjustment.status.lower()}",
            "adjustment",
            adjustment.id,
            after={"status": adjustment.status},
        )
    return adjustment


# ---------- reading stock (UC-10) ----------


def equivalence(available: int, presentations: tuple[tuple[str, int], ...]) -> str:
    """Express a quantity in presentations, largest first (41 with CAJA=12: 3 CAJA + 5 UNIDAD)."""
    if available <= 0 or not presentations:
        return "0"
    parts = []
    rest = available
    for name, factor in presentations:
        count, rest = divmod(rest, factor)
        if count:
            parts.append(f"{count} {name}")
    return " + ".join(parts) if parts else "0"


def stock_view(
    session: Session, text: str | None, location_id: int | None, limit: int, offset: int
) -> tuple[list[ProductStockOut], int]:
    """Products with physical, reserved and available stock per active location, plus alerts."""
    products, total = catalog.search_products(session, text, limit, offset)
    locations = [
        loc
        for loc in catalog.active_locations(session)
        if location_id is None or loc.id == location_id
    ]
    ids = [p.id for p in products]
    balances = repo.balances_of(session, ids)
    minimums = catalog.minimum_stock(session, ids)
    items = []
    for product in products:
        rows = []
        for location in locations:
            balance = balances.get((product.id, location.id))
            physical = balance.physical if balance else 0
            reserved = balance.reserved if balance else 0
            minimum = minimums.get((product.id, location.id))
            rows.append(
                LocationStockOut(
                    location_id=location.id,
                    location_name=location.name,
                    physical=physical,
                    reserved=reserved,
                    available=physical - reserved,
                    minimum=minimum,
                    below_minimum=bool(minimum) and physical - reserved < minimum,
                    equivalence=equivalence(physical - reserved, product.presentations),
                )
            )
        items.append(
            ProductStockOut(
                product_id=product.id,
                sku=product.sku,
                name=product.name,
                base_unit=product.base_unit,
                locations=rows,
            )
        )
    return items, total


def low_stock(session: Session) -> list[LowStockOut]:
    """What is below its minimum in each location, the most urgent first (RF-24).

    Compared with what is AVAILABLE, like the mark of stock_view: what is reserved for
    an order is no longer there to sell.
    """
    minimums = catalog.every_minimum(session)
    balances = repo.balances_of(session, [m.product_id for m in minimums])
    rows = []
    for m in minimums:
        balance = balances.get((m.product_id, m.location_id))
        available = balance.available if balance else 0
        if available < m.quantity:
            rows.append(
                LowStockOut(
                    product_id=m.product_id,
                    sku=m.sku,
                    product_name=m.product_name,
                    location_id=m.location_id,
                    location_name=m.location_name,
                    available=available,
                    minimum=m.quantity,
                )
            )
    return sorted(rows, key=lambda row: row.available / row.minimum)
