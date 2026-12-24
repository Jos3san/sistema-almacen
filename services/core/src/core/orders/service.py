"""Business rules of orders (docs/09 "Pedidos y pagos"; docs/03 rules 2-6, 9-12, 17-19).

Lock order everywhere in core (rule 11): stock balances -> document counter ->
order -> order lines (oldest order first). Every operation that touches the
lines of a product in a location holds that product's balance first, so two
operations never wait for each other in a circle.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from almacen_security import TokenClaims
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core import clock
from core.audit import service as audit
from core.catalog import public as catalog
from core.config import BusinessSettings
from core.db import retry_once_on_deadlock
from core.errors import BusinessRuleError, ConflictError, NotFoundError
from core.numbering import next_number
from core.orders import repository as repo
from core.orders import sale_note as sale_note_pdf
from core.orders.hooks import dispatch_reader
from core.orders.models import Order, OrderLine, Payment
from core.orders.reservations import fill_shortages
from core.orders.schemas import (
    CloseShortagesIn,
    LineQuantityIn,
    OrderCreate,
    OrderLineIn,
    OrderLineOut,
    OrderOut,
    OrdersSummaryOut,
    OrderSummaryOut,
    OrderUpdate,
    PaymentIn,
    PaymentSummary,
    ShortageOut,
)
from core.stock import public as stock

ZERO = Decimal("0.00")
CLOSED = ("CANCELLED", "DELIVERED")


# ---------- helpers ----------


def _sellable(session: Session, presentation_id: int) -> catalog.PresentationInfo:
    """A presentation that can be sold now: active, of an active product, priced from 1."""
    info = catalog.get_presentation(session, presentation_id)
    if info is None:
        raise NotFoundError(f"The presentation {presentation_id} does not exist")
    if not info.sellable:
        raise BusinessRuleError(
            f"The presentation {presentation_id} cannot be sold: it is inactive or has no "
            "price from 1 unit"
        )
    return info


def _refill(session: Session, product_id: int, location_id: int) -> None:
    """Released units go to the lines still waiting, oldest order first (rule 4)."""
    units = stock.available(session, product_id, location_id)
    if units > 0:
        stock.reserve(
            session,
            product_id,
            location_id,
            fill_shortages(session, product_id, location_id, units),
        )


def _release(session: Session, line: OrderLine, units: int) -> None:
    """Take units out of the line's reservation and give them back to the stock."""
    if units:
        line.reserved_quantity -= units
        stock.release(session, line.product_id, line.location_id, units)


def _reserve_what_is_available(session: Session, line: OrderLine) -> None:
    """Reserve for the line's shortage as much as is available now (rule 3)."""
    units = min(line.shortage, stock.available(session, line.product_id, line.location_id))
    if units > 0:
        stock.reserve(session, line.product_id, line.location_id, units)
        line.reserved_quantity += units


def lock_for_change(
    session: Session, order_id: int, extra_products: set[int] | None = None
) -> Order:
    """Lock what a change of this order needs, in the order of rule 11.

    1) Read the order WITHOUT locking, to know its products. 2) Lock their
    balances. 3) Lock the order and its lines. If someone added a product in
    between, the balances locked are not enough: answer 409 and let them retry.
    """
    order = repo.get(session, order_id)
    if order is None:
        raise NotFoundError("The order does not exist")
    products = {line.product_id for line in order.lines} | (extra_products or set())
    stock.lock(session, ((p, order.location_id) for p in products))
    order = repo.lock(session, order_id)
    if {line.product_id for line in order.lines} - products:
        raise ConflictError("The order changed while saving: try again")
    if order.status in CLOSED:
        raise ConflictError(f"The order is {order.status.lower()}: it cannot change")
    return order


def order_status(order: Order, dispatches: list[str]) -> str:
    """The status an order deserves, from its lines and its dispatches (docs/03)."""
    if not dispatches:
        if all(line.cancelled_quantity == line.base_quantity for line in order.lines):
            return "CANCELLED"
        return "PREPARING" if order.status == "PREPARING" else "PENDING"
    if any(line.reserved_quantity or line.shortage for line in order.lines):
        return "PARTIALLY_DISPATCHED"
    if all(status == "DELIVERED" for status in dispatches):
        return "DELIVERED"
    return "ON_THE_WAY" if "ON_THE_WAY" in dispatches else "DISPATCHED"


def after_change(session: Session, order: Order) -> None:
    """Recalculate the status and mark the change time."""
    order.status = order_status(order, dispatch_reader().statuses(session, order.id))
    order.updated_at = datetime.now(UTC)


def _reprice(line: OrderLine) -> None:
    """Charge for what the customer actually takes (decision 2 of orders, H-9).

    The price is the tier of the presentations kept (asked for minus closed),
    looked up in the tiers the line FROZE when it was priced (docs/03 rule 6):
    a later price change in the catalog does not reach this order. Lines older
    than the frozen tiers keep their price. What was rejected at the delivery does
    not count: the agreed price stays (decided on 23/12). H-9 is not confirmed by
    the owner yet: if the answer is "keep the agreed price", only this changes.
    """
    presentations = line.priced_quantity // line.factor
    if presentations >= 1 and line.frozen_tiers:
        line.unit_price = catalog.price_in(line.frozen_tiers, presentations)


def _price(line: OrderLine, info: catalog.PresentationInfo, quantity: int) -> None:
    """Price a line with the current tiers of its presentation, and freeze them."""
    line.unit_price = info.price_for(quantity)
    line.freeze_tiers(info.tiers)


def split_in_presentations(
    units: int, presentations: list[catalog.PresentationInfo]
) -> tuple[list[tuple[catalog.PresentationInfo, int]], int]:
    """Express units in presentations, largest first ("open box", decision 2 of orders).

    24 units with DOCENA (12) and UNIDAD (1) -> [(DOCENA, 2)], 0 left.
    Only sellable presentations are used; what fits in none of them is returned
    as the remainder (products that are not sold by the unit).
    """
    pieces = []
    for info in sorted(presentations, key=lambda p: -p.factor):
        if info.sellable and units >= info.factor:
            count, units = divmod(units, info.factor)
            pieces.append((info, count))
    return pieces, units


# ---------- create (UC-16) ----------


@retry_once_on_deadlock
def create_order(
    session: Session, user: TokenClaims, data: OrderCreate, key: UUID
) -> tuple[Order, bool]:
    """Create an order that reserves what is available; the rest stays "to get" (rules 3, 12).

    Idempotent: the same Idempotency-Key returns the order already created
    (False = not new), so a retry with a bad signal never duplicates it.
    """
    try:
        with session.begin():
            existing = repo.by_key(session, key)
            if existing is not None:
                return _same_seller(existing, user), False
            customer = catalog.get_customer(session, data.customer_id)
            if customer is None or not customer.active:
                raise BusinessRuleError("The customer does not exist or is inactive")
            location = catalog.get_location(session, data.location_id)
            if location is None or not location.active:
                raise BusinessRuleError("The location does not exist or is inactive")
            _require_not_past(data.delivery_date)
            infos = [(_sellable(session, line.presentation_id), line) for line in data.lines]
            stock.lock(session, ((info.product_id, data.location_id) for info, _ in infos))
            order = Order(
                number=next_number(session, "ORDER"),
                idempotency_key=key,
                customer_id=data.customer_id,
                location_id=data.location_id,
                delivery_mode=data.delivery_mode,
                delivery_date=data.delivery_date,
                notes=data.notes,
                seller_id=user.user_id,
                seller_name=user.name,
            )
            for info, line_in in infos:
                order.lines.append(_new_line(session, info, line_in, data.location_id))
            session.add(order)
            session.flush()
            audit.record(
                session,
                user,
                "order.create",
                "order",
                order.id,
                after={
                    "number": order.number,
                    "lines": len(order.lines),
                    "total": str(order.total),
                },
            )
    except IntegrityError:
        # Two retries arrived at once: the UNIQUE key let one through. Return that one.
        existing = repo.by_key(session, key)
        if existing is None:
            raise
        return _same_seller(existing, user), False
    return order, True


def _require_not_past(day: date | None) -> None:
    """A delivery cannot be promised for a day that is over (in Lima)."""
    if day is not None and day < clock.today():
        raise BusinessRuleError("The delivery date is in the past")


def reschedule(session: Session, user: TokenClaims, order_id: int, data: OrderUpdate) -> Order:
    """Change or remove the delivery date of an open order (RF-44).

    Only the order's row is locked: neither its lines nor the stock change (rule 11).
    """
    with session.begin():
        order = repo.lock_order_only(session, order_id)
        if order is None:
            raise NotFoundError("The order does not exist")
        if order.status in CLOSED:
            raise ConflictError(f"The order is {order.status.lower()}: it cannot change")
        before = order.delivery_date
        if data.delivery_date != before:
            _require_not_past(data.delivery_date)
            order.delivery_date = data.delivery_date
            order.updated_at = datetime.now(UTC)
            audit.record(
                session,
                user,
                "order.reschedule",
                "order",
                order.id,
                before={"delivery_date": str(before) if before else None},
                after={"delivery_date": str(data.delivery_date) if data.delivery_date else None},
            )
    return order


def _same_seller(order: Order, user: TokenClaims) -> Order:
    """An Idempotency-Key belongs to whoever created the order (decision 4)."""
    if order.seller_id != user.user_id:
        raise ConflictError("This Idempotency-Key was already used by another user")
    return order


def _new_line(
    session: Session, info: catalog.PresentationInfo, line_in: OrderLineIn, location_id: int
) -> OrderLine:
    """A line with frozen price and factor that reserves what is available now."""
    line = OrderLine(
        product_id=info.product_id,
        location_id=location_id,
        presentation_id=info.id,
        quantity=line_in.quantity,
        factor=info.factor,
        base_quantity=catalog.base_units(line_in.quantity, info.factor),
        reserved_quantity=0,
        dispatched_quantity=0,
        cancelled_quantity=0,
    )
    _price(line, info, line_in.quantity)
    _reserve_what_is_available(session, line)
    return line


# ---------- modify (UC-17) ----------


@retry_once_on_deadlock
def add_line(session: Session, user: TokenClaims, order_id: int, data: OrderLineIn) -> Order:
    """Add a presentation to an open order; it reserves what is available (rule 3)."""
    with session.begin():
        info = _sellable(session, data.presentation_id)
        order = lock_for_change(session, order_id, {info.product_id})
        if any(line.presentation_id == info.id for line in order.lines):
            raise ConflictError("The presentation is already in the order: change its quantity")
        line = _new_line(session, info, data, order.location_id)
        order.lines.append(line)
        after_change(session, order)
        session.flush()
        audit.record(
            session,
            user,
            "order.line_add",
            "order",
            order.id,
            after={"presentation_id": info.id, "quantity": data.quantity},
        )
    return order


@retry_once_on_deadlock
def change_line(
    session: Session, user: TokenClaims, order_id: int, line_id: int, data: LineQuantityIn
) -> Order:
    """Set the TOTAL quantity the customer wants of a line (UC-17).

    Up: reserves what is available, the rest stays to get. Down: first less to
    get, then reserved units go back to the stock. 0: closes everything not
    dispatched. The price follows the new quantity (decision 2 of orders); once
    part of the line went out, with the tiers agreed, never with today's.
    """
    with session.begin():
        order = lock_for_change(session, order_id)
        line = next((li for li in order.lines if li.id == line_id), None)
        if line is None:
            raise NotFoundError("The line does not belong to this order")
        before = {"quantity": line.quantity, "cancelled": line.cancelled_quantity}
        if data.quantity == 0:
            _release(session, line, line.reserved_quantity)
            line.cancelled_quantity = line.base_quantity - line.dispatched_quantity
        else:
            info = catalog.get_presentation(session, line.presentation_id)
            can_sell = info is not None and info.sellable
            # A presentation that is no longer sold can still go DOWN (the customer
            # takes less), never up; its price then comes from the frozen tiers.
            if not can_sell and data.quantity > line.quantity:
                raise BusinessRuleError(
                    f"The presentation {line.presentation_id} is no longer sold: its "
                    "quantity can only go down"
                )
            new_base = catalog.base_units(data.quantity, line.factor)
            gone = line.dispatched_quantity + line.rejected_quantity
            if new_base < gone:
                raise BusinessRuleError(
                    "The quantity cannot be less than what was dispatched (with what was rejected)"
                )
            _release(
                session,
                line,
                max(0, line.reserved_quantity - (new_base - gone)),
            )
            # What was closed is asked for again; what was rejected never comes back (rule 8).
            line.cancelled_quantity = line.rejected_quantity
            line.quantity, line.base_quantity = data.quantity, new_base
            if can_sell and not gone:
                _price(line, info, data.quantity)  # decision 2: today's tiers
            elif line.frozen_tiers:
                line.unit_price = catalog.price_in(line.frozen_tiers, data.quantity)
            _reserve_what_is_available(session, line)
        _refill(session, line.product_id, line.location_id)
        after_change(session, order)
        session.flush()
        audit.record(
            session,
            user,
            "order.line_change",
            "order",
            order.id,
            before={"line_id": line.id, **before},
            after={"quantity": line.quantity, "cancelled": line.cancelled_quantity},
        )
    return order


# ---------- close shortages (UC-17, RF-43, rule 17) ----------


@retry_once_on_deadlock
def close_shortages(
    session: Session, user: TokenClaims, order_id: int, data: CloseShortagesIn
) -> Order:
    """The customer does not wait: what is still to get is closed (rule 17).

    "Open box" (decision 2 of orders): if what the customer takes does not fill
    the presentation of the line, the whole presentations keep their line and
    the rest moves to the smaller presentations that are sold, with their price.
    """
    with session.begin():
        order = lock_for_change(session, order_id)
        lines = [li for li in order.lines if data.line_id in (None, li.id)]
        if data.line_id is not None and not lines:
            raise NotFoundError("The line does not belong to this order")
        closed = close_lines(session, order, lines)
        after_change(session, order)
        session.flush()
        audit.record(
            session, user, "order.close_shortages", "order", order.id, after={"closed": closed}
        )
    return order


def close_lines(session: Session, order: Order, lines: list[OrderLine]) -> dict[int, int]:
    """Close the shortage of these lines of a locked order. Returns {line id: units closed}."""
    closed = {line.id: line.shortage for line in lines if line.shortage > 0}
    for line in [li for li in lines if li.shortage > 0]:
        line.cancelled_quantity += line.shortage
        _open_box(session, order, line, catalog.presentations_of(session, line.product_id))
        _reprice(line)
    for product_id in {line.product_id for line in lines}:
        _refill(session, product_id, order.location_id)
    return closed


def _open_box(
    session: Session,
    order: Order,
    line: OrderLine,
    presentations: list[catalog.PresentationInfo],
) -> None:
    """Move the part that does not fill a whole presentation to smaller ones.

    Only whole presentations are dispatched, so that part is always still reserved.
    """
    rest = line.priced_quantity % line.factor
    if rest == 0:
        return
    if rest > line.reserved_quantity:
        raise RuntimeError("Part of an open box was dispatched: the order lines are wrong")
    line.reserved_quantity -= rest
    line.cancelled_quantity += rest
    smaller = [p for p in presentations if p.factor < line.factor]
    pieces, left = split_in_presentations(rest, smaller)
    for info, count in pieces:
        target = next((li for li in order.lines if li.presentation_id == info.id), None)
        units = count * info.factor
        if target is None:
            # A smaller presentation that was not in the order: today's price (H-9).
            target = OrderLine(
                product_id=line.product_id,
                location_id=line.location_id,
                presentation_id=info.id,
                quantity=count,
                factor=info.factor,
                base_quantity=units,
                reserved_quantity=units,
                dispatched_quantity=0,
                cancelled_quantity=0,
            )
            _price(target, info, count)
            order.lines.append(target)
        else:
            target.quantity += count
            target.base_quantity += units
            target.reserved_quantity += units
            _reprice(target)
    # Units that fit no sellable presentation are not sold loose: back to the stock.
    stock.release(session, line.product_id, line.location_id, left)


# ---------- cancel (UC-18, rule 9) ----------


@retry_once_on_deadlock
def cancel_order(session: Session, user: TokenClaims, order_id: int) -> Order:
    """Cancel an order with nothing dispatched: reservations go back, nothing is left to get."""
    with session.begin():
        order = lock_for_change(session, order_id)
        if dispatch_reader().statuses(session, order.id):
            raise BusinessRuleError(
                "Part of the order was dispatched: close what is left instead of cancelling"
            )
        for line in order.lines:
            _release(session, line, line.reserved_quantity)
            line.cancelled_quantity = line.base_quantity
        for product_id in {line.product_id for line in order.lines}:
            _refill(session, product_id, order.location_id)
        after_change(session, order)
        session.flush()
        audit.record(
            session, user, "order.cancel", "order", order.id, after={"number": order.number}
        )
    return order


# ---------- payments (UC-20, rule 10) ----------


def add_payment(
    session: Session, user: TokenClaims, order_id: int, data: PaymentIn, key: UUID
) -> tuple[Payment, bool]:
    """Register money received (or returned, if negative). Payments are never edited.

    Idempotent (DT-9): the same Idempotency-Key returns the payment already saved
    (False = not new), so a retry with a bad signal never charges twice.
    """
    try:
        with session.begin():
            # Lock the order's row (not its lines: no stock is touched, rule 11): a payment
            # and a cancellation at the same moment wait for each other, so a payment
            # never lands on an order that was cancelled while it was being saved.
            order = repo.lock_order_only(session, order_id)
            if order is None:
                raise NotFoundError("The order does not exist")
            _require_payment_scope(session, user, order_id)
            existing = repo.payment_by_key(session, key)
            if existing is not None:
                return _same_payment(existing, user, order_id, data), False
            if data.amount > 0 and order.status == "CANCELLED":
                raise ConflictError("The order is cancelled: it does not take payments")
            payment = Payment(
                order_id=order.id,
                idempotency_key=key,
                amount=data.amount,
                method=data.method,
                notes=data.notes,
                user_id=user.user_id,
                user_name=user.name,
            )
            session.add(payment)
            session.flush()
            audit.record(
                session,
                user,
                "payment.create",
                "order",
                order.id,
                after={"payment_id": payment.id, "amount": str(data.amount), "method": data.method},
            )
    except IntegrityError:
        # The same key arrived at once for another order: the UNIQUE let one through.
        existing = repo.payment_by_key(session, key)
        if existing is None:
            raise
        return _same_payment(existing, user, order_id, data), False
    return payment, True


def _same_payment(payment: Payment, user: TokenClaims, order_id: int, data: PaymentIn) -> Payment:
    """A repeated key must be the same payment; otherwise the change would be lost silently."""
    same = (payment.order_id, payment.user_id, payment.amount, payment.method) == (
        order_id,
        user.user_id,
        data.amount,
        data.method,
    )
    if not same:
        raise ConflictError("This Idempotency-Key was already used by another payment")
    return payment


def _require_payment_scope(session: Session, user: TokenClaims, order_id: int) -> None:
    """Who cannot read orders (a courier) only sees the payments of what they deliver (D2).

    404 and not 403: it does not reveal which orders exist.
    """
    if user.has("order.read") or dispatch_reader().is_courier(session, order_id, user.user_id):
        return
    raise NotFoundError("The order does not exist")


def list_payments(session: Session, user: TokenClaims, order_id: int) -> list[Payment]:
    """Payments of an order, oldest first, within the user's scope."""
    _require_payment_scope(session, user, order_id)
    return repo.payments_of(session, order_id)


def payment_summary(total: Decimal, paid: Decimal) -> PaymentSummary:
    """PENDING (nothing paid), PARTIAL (advance) or PAID; and any balance in favor."""
    if paid <= 0:
        status = "PENDING"
    elif paid < total:
        status = "PARTIAL"
    else:
        status = "PAID"
    return PaymentSummary(
        total=total,
        paid=paid,
        payment_status=status,
        balance_due=max(total - paid, ZERO),
        balance_in_favor=max(paid - total, ZERO),
    )


# ---------- reading ----------


def _summary_fields(order: Order, customer_name: str, paid: Decimal) -> dict:
    return {
        **payment_summary(order.total, paid).model_dump(),
        "id": order.id,
        "number": order.number,
        "customer_id": order.customer_id,
        "customer_name": customer_name,
        "location_id": order.location_id,
        "delivery_mode": order.delivery_mode,
        "delivery_date": order.delivery_date,
        "status": order.status,
        "seller_name": order.seller_name,
        "created_at": order.created_at,
        "has_shortage": any(line.shortage > 0 for line in order.lines),
    }


def order_view(session: Session, order: Order) -> OrderOut:
    """The order as the API shows it: lines with names, totals and payment status."""
    names = catalog.describe_presentations(session, (li.presentation_id for li in order.lines))
    customer = catalog.get_customer(session, order.customer_id)
    paid = repo.paid(session, [order.id]).get(order.id, ZERO)
    lines = [
        OrderLineOut(
            id=li.id,
            product_id=li.product_id,
            sku=names[li.presentation_id][0],
            product_name=names[li.presentation_id][1],
            presentation_id=li.presentation_id,
            presentation_name=names[li.presentation_id][2],
            quantity=li.quantity,
            factor=li.factor,
            unit_price=li.unit_price,
            base_quantity=li.base_quantity,
            reserved_quantity=li.reserved_quantity,
            dispatched_quantity=li.dispatched_quantity,
            cancelled_quantity=li.cancelled_quantity,
            rejected_quantity=li.rejected_quantity,
            shortage=li.shortage,
            amount=li.amount,
        )
        for li in order.lines
    ]
    return OrderOut(
        **_summary_fields(order, customer.name if customer else "", paid),
        notes=order.notes,
        seller_id=order.seller_id,
        updated_at=order.updated_at,
        lines=lines,
    )


def get_order(session: Session, order_id: int) -> OrderOut:
    """One order with its lines (UC-19, UC-27)."""
    order = repo.get(session, order_id)
    if order is None:
        raise NotFoundError("The order does not exist")
    return order_view(session, order)


def sale_note(session: Session, order_id: int, business: BusinessSettings) -> tuple[int, bytes]:
    """The order's number and its sale note in PDF, with the current quantities (UC-19)."""
    order = get_order(session, order_id)
    customer = catalog.get_customer(session, order.customer_id)
    return order.number, sale_note_pdf.render(order, customer, business)


def list_orders(
    session: Session,
    status: str | None,
    seller_id: str | None,
    customer_id: int | None,
    number: int | None,
    late: bool,
    limit: int,
    offset: int,
) -> tuple[list[OrderSummaryOut], int]:
    """Orders, newest first, with totals and payment status."""
    late_before = clock.today() if late else None
    orders, total = repo.list_orders(
        session, status, seller_id, customer_id, number, late_before, limit, offset
    )
    names = catalog.customer_names(session, (o.customer_id for o in orders))
    paid = repo.paid(session, [o.id for o in orders])
    items = [
        OrderSummaryOut(**_summary_fields(o, names.get(o.customer_id, ""), paid.get(o.id, ZERO)))
        for o in orders
    ]
    return items, total


def orders_summary(session: Session, user: TokenClaims, mine: bool) -> OrdersSummaryOut:
    """The figures of the home screen (RF-47). Money of the whole business: only with
    report.view, because a seller must not see how much the store collects."""
    today = clock.today()
    starts = clock.day_start(today)
    created, still_open, late = repo.count_orders(
        session, today, starts, user.user_id if mine else None
    )
    sees_money = user.has("report.view")
    return OrdersSummaryOut(
        orders_today=created,
        open_orders=still_open,
        late_orders=late,
        collected_today=repo.collected_since(session, starts) if sees_money else None,
        balance_due=repo.total_balance_due(session) if sees_money else None,
    )


def list_shortages(session: Session, location_id: int | None) -> list[ShortageOut]:
    """What orders are waiting for, per product and location, to decide purchases (UC-30)."""
    rows = repo.shortages(session, location_id)
    products = {p: catalog.get_product(session, p) for p in {row[0] for row in rows}}
    return [
        ShortageOut(
            product_id=product_id,
            sku=products[product_id].sku,
            product_name=products[product_id].name,
            location_id=loc,
            units=units,
            orders=orders,
            oldest_order_at=oldest,
        )
        for product_id, loc, units, orders, oldest in rows
    ]
