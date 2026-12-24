"""Business rules of dispatches (docs/09 "Despachos"; docs/03 rules 4, 7, 8, 11, 12, 17, 18).

Lock order (rule 11): balances -> order -> order lines (orders.lock_order takes
the three), then the dispatch, and the dispatch counter always last.
"""

from datetime import UTC, datetime
from uuid import UUID

from almacen_security import TokenClaims
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.audit import service as audit
from core.catalog import public as catalog
from core.db import retry_once_on_deadlock
from core.dispatch import repository as repo
from core.dispatch.models import Dispatch, DispatchLine
from core.dispatch.schemas import (
    DeliveryIn,
    DispatchCreate,
    DispatchLineOut,
    DispatchOut,
    DispatchUpdate,
    ReadyLineOut,
    ReadyOrderOut,
)
from core.errors import BusinessRuleError, ConflictError, DomainError, NotFoundError
from core.numbering import next_number
from core.orders import public as orders
from core.stock import public as stock

# ---------- the tray (UC-21) ----------


def list_ready(
    session: Session, location_id: int | None, limit: int, offset: int
) -> tuple[list[ReadyOrderOut], int]:
    """Orders with something reserved, most urgent first, for whoever prepares them."""
    infos, total = orders.ready_to_dispatch(session, location_id, limit, offset)
    return _ready_views(session, infos), total


def get_ready(session: Session, order_id: int) -> ReadyOrderOut:
    """One order as the tray shows it, to dispatch it. Its status may be closed already."""
    info = orders.describe(session, [order_id]).get(order_id)
    if info is None:
        raise NotFoundError("The order does not exist")
    return _ready_views(session, [info])[0]


def _ready_views(session: Session, infos: list[orders.OrderInfo]) -> list[ReadyOrderOut]:
    names = catalog.customer_names(session, (info.customer_id for info in infos))
    return [
        ReadyOrderOut(
            id=info.id,
            number=info.number,
            status=info.status,
            delivery_mode=info.delivery_mode,
            delivery_date=info.delivery_date,
            location_id=info.location_id,
            customer_name=names.get(info.customer_id, ""),
            seller_name=info.seller_name,
            notes=info.notes,
            lines=[
                ReadyLineOut(
                    order_line_id=line.id,
                    sku=line.sku,
                    product_name=line.product_name,
                    presentation_name=line.presentation_name,
                    factor=line.factor,
                    reserved=line.reserved,
                    shortage=line.shortage,
                    ready=line.ready,
                )
                for line in info.lines
                if line.reserved or line.shortage
            ],
        )
        for info in infos
    ]


@retry_once_on_deadlock
def prepare(session: Session, user: TokenClaims, order_id: int) -> ReadyOrderOut:
    """Mark that somebody is preparing the order, so two people do not do it twice."""
    with session.begin():
        orders.lock_order(session, order_id)
        orders.start_preparing(session, order_id)
        audit.record(session, user, "order.prepare", "order", order_id)
    return _ready_views(session, [orders.describe(session, [order_id])[order_id]])[0]


# ---------- dispatch (UC-22) ----------


def create_dispatch(
    session: Session, user: TokenClaims, order_id: int, data: DispatchCreate, key: UUID
) -> tuple[Dispatch, bool]:
    """Send reserved goods: the stock goes down now (rule 7).

    Idempotent: the same Idempotency-Key returns the dispatch already created
    (False = not new), so a double tap never sends the goods twice.
    """
    existing = repo.by_key(session, key)
    if existing is None:
        session.rollback()  # end the read, so the operation opens its own transaction
        try:
            return _create(session, user, order_id, data, key), True
        except (DomainError, IntegrityError):
            # The same request may have won the race: then nothing is left to send
            # and this one fails. The answer is the dispatch it created.
            existing = repo.by_key(session, key)
            if existing is None:
                raise
    if existing.order_id != order_id or existing.prepared_by_id != user.user_id:
        raise ConflictError("This Idempotency-Key was already used by another dispatch")
    return existing, False


@retry_once_on_deadlock
def _create(
    session: Session, user: TokenClaims, order_id: int, data: DispatchCreate, key: UUID
) -> Dispatch:
    with session.begin():
        order = orders.lock_order(session, order_id)
        pickup = order.delivery_mode == "PICKUP"
        if pickup and data.courier is not None:
            raise BusinessRuleError("The customer picks this order up: it has no courier")
        if not pickup and data.courier is None:
            raise BusinessRuleError("Choose who takes the order to the customer or the agency")
        closed: dict[int, int] = {}
        if data.close_rest:
            order, closed = orders.close_rest(session, order_id)
        units = _units_to_send(order, data)
        now = datetime.now(UTC)
        products = {line.id: line.product_id for line in order.lines}
        dispatch = Dispatch(
            number=next_number(session, "DISPATCH"),
            idempotency_key=key,
            order_id=order_id,
            location_id=order.location_id,
            # A customer at the counter takes it now (UC-22 4a).
            status="DELIVERED" if pickup else "DISPATCHED",
            delivered_at=now if pickup else None,
            prepared_by_id=user.user_id,
            prepared_by_name=user.name,
            courier_id=data.courier.id if data.courier else None,
            courier_name=data.courier.name if data.courier else None,
            receipt_type=data.receipt.type if data.receipt else None,
            receipt_number=data.receipt.number if data.receipt else None,
            lines=[
                DispatchLine(order_line_id=line_id, product_id=products[line_id], quantity=n)
                for line_id, n in units.items()
            ],
        )
        session.add(dispatch)
        session.flush()
        orders.mark_dispatched(session, order_id, units)
        stock.take_out(
            session,
            user,
            dispatch.id,
            order.location_id,
            [(products[line_id], n) for line_id, n in units.items()],
        )
        orders.refresh_status(session, order_id)
        audit.record(
            session,
            user,
            "dispatch.create",
            "dispatch",
            dispatch.id,
            after={
                "number": dispatch.number,
                "order_id": order_id,
                "units": units,
                "closed": closed,
                "courier": dispatch.courier_name,
            },
        )
    return dispatch


def _units_to_send(order: orders.OrderInfo, data: DispatchCreate) -> dict[int, int]:
    """{order line id: base units}. Only whole presentations, never more than reserved."""
    if data.lines is None:
        units = {line.id: line.ready * line.factor for line in order.lines if line.ready}
        if not units:
            raise BusinessRuleError("Nothing is reserved in whole presentations to dispatch")
        return units
    lines = {line.id: line for line in order.lines}
    units = {}
    for item in data.lines:
        line = lines.get(item.order_line_id)
        if line is None:
            raise NotFoundError(f"The line {item.order_line_id} does not belong to this order")
        if item.quantity > line.ready:
            raise BusinessRuleError(
                f"{line.product_name}: only {line.ready} {line.presentation_name} can leave now"
            )
        units[line.id] = item.quantity * line.factor
    return units


# ---------- receipt and courier ----------


def update_dispatch(
    session: Session, user: TokenClaims, dispatch_id: int, data: DispatchUpdate
) -> Dispatch:
    """Complete the receipt at any time; change the courier only before it leaves."""
    with session.begin():
        dispatch = repo.lock(session, dispatch_id)
        if dispatch is None:
            raise NotFoundError("The dispatch does not exist")
        before = _editable(dispatch)
        if data.courier is not None:
            if dispatch.courier_id is None:
                raise BusinessRuleError("The customer picks this order up: it has no courier")
            if dispatch.status != "DISPATCHED":
                raise ConflictError("The dispatch already left: its courier cannot change")
            dispatch.courier_id, dispatch.courier_name = data.courier.id, data.courier.name
        if data.receipt is not None:
            dispatch.receipt_type = data.receipt.type
            dispatch.receipt_number = data.receipt.number
        audit.record(
            session,
            user,
            "dispatch.update",
            "dispatch",
            dispatch.id,
            before=before,
            after=_editable(dispatch),
        )
    return dispatch


def _editable(dispatch: Dispatch) -> dict[str, str | None]:
    return {
        "courier": dispatch.courier_name,
        "receipt_type": dispatch.receipt_type,
        "receipt_number": dispatch.receipt_number,
    }


# ---------- on the way and delivered (UC-24, UC-25) ----------


def _lock_mine(session: Session, user: TokenClaims, dispatch_id: int) -> Dispatch:
    """Lock the order and then the dispatch, if this user may deliver it."""
    found = repo.get(session, dispatch_id)
    if found is None or not _can_see(user, found):
        raise NotFoundError("The dispatch does not exist")
    if found.status == "DELIVERED":
        raise ConflictError("The dispatch was already delivered")
    orders.lock_order(session, found.order_id)
    return repo.lock(session, dispatch_id)


@retry_once_on_deadlock
def mark_on_the_way(session: Session, user: TokenClaims, dispatch_id: int) -> Dispatch:
    """The courier left with the goods. Repeating it changes nothing."""
    with session.begin():
        dispatch = _lock_mine(session, user, dispatch_id)
        if dispatch.status == "DELIVERED":
            raise ConflictError("The dispatch was already delivered")
        if dispatch.status == "DISPATCHED":
            dispatch.status = "ON_THE_WAY"
            dispatch.on_the_way_at = datetime.now(UTC)
            session.flush()
            orders.refresh_status(session, dispatch.order_id)
            audit.record(session, user, "dispatch.on_the_way", "dispatch", dispatch.id)
    return dispatch


@retry_once_on_deadlock
def deliver(session: Session, user: TokenClaims, dispatch_id: int, data: DeliveryIn) -> Dispatch:
    """Register the delivery; what was rejected goes back to the stock (rule 8).

    The rejected units leave the bill at the agreed price and fill the oldest
    shortages of that location (rule 4).
    """
    with session.begin():
        dispatch = _lock_mine(session, user, dispatch_id)
        if dispatch.status != "ON_THE_WAY":
            raise ConflictError("Only a dispatch on the way can be delivered")
        lines = {line.id: line for line in dispatch.lines}
        for item in data.rejected:
            line = lines.get(item.line_id)
            if line is None:
                raise NotFoundError(f"The line {item.line_id} does not belong to this dispatch")
            if item.units > line.quantity:
                raise BusinessRuleError(
                    f"Only {line.quantity} units were sent in the line {line.id}"
                )
            line.rejected_quantity = item.units
        dispatch.status = "DELIVERED"
        dispatch.delivered_at = datetime.now(UTC)
        session.flush()
        rejected = {li.order_line_id: li.rejected_quantity for li in lines.values()}
        orders.mark_rejected(session, dispatch.order_id, rejected)
        back = [(li.product_id, li.rejected_quantity) for li in lines.values()]
        stock.take_back(session, user, dispatch.id, dispatch.location_id, [b for b in back if b[1]])
        orders.refresh_status(session, dispatch.order_id)
        audit.record(
            session,
            user,
            "dispatch.deliver",
            "dispatch",
            dispatch.id,
            after={"rejected": {k: v for k, v in rejected.items() if v}},
        )
    return dispatch


# ---------- reading ----------


def _can_see(user: TokenClaims, dispatch: Dispatch) -> bool:
    """A courier only sees what is assigned to them (docs/06 D2)."""
    return _sees_all(user) or dispatch.courier_id == user.user_id


def _sees_all(user: TokenClaims) -> bool:
    return user.has("dispatch.prepare")


def list_dispatches(
    session: Session,
    user: TokenClaims,
    status: str | None,
    order_id: int | None,
    pending: bool,
    mine: bool,
    limit: int,
    offset: int,
) -> tuple[list[DispatchOut], int]:
    """Dispatches; a courier gets only their own, whatever they ask for."""
    courier_id = user.user_id if mine or not _sees_all(user) else None
    found, total = repo.list_dispatches(
        session, status, order_id, courier_id, pending, limit, offset
    )
    return views(session, found), total


def get_dispatch(session: Session, user: TokenClaims, dispatch_id: int) -> DispatchOut:
    """One dispatch, if this user may see it."""
    dispatch = repo.get(session, dispatch_id)
    if dispatch is None or not _can_see(user, dispatch):
        raise NotFoundError("The dispatch does not exist")
    return views(session, [dispatch])[0]


def views(session: Session, dispatches: list[Dispatch]) -> list[DispatchOut]:
    """Dispatches as the API shows them: customer, products and money to collect."""
    infos = orders.describe(session, (d.order_id for d in dispatches))
    result = []
    for d in dispatches:
        order = infos[d.order_id]
        customer = catalog.get_customer(session, order.customer_id)
        lines = {line.id: line for line in order.lines}
        result.append(
            DispatchOut(
                id=d.id,
                number=d.number,
                order_id=d.order_id,
                order_number=order.number,
                status=d.status,
                delivery_mode=order.delivery_mode,
                delivery_date=order.delivery_date,
                location_id=d.location_id,
                customer_name=customer.name,
                customer_address=customer.address,
                customer_phone=customer.phone,
                order_notes=order.notes,
                balance_due=order.balance_due,
                prepared_by_name=d.prepared_by_name,
                courier_id=d.courier_id,
                courier_name=d.courier_name,
                receipt_type=d.receipt_type,
                receipt_number=d.receipt_number,
                created_at=d.created_at,
                on_the_way_at=d.on_the_way_at,
                delivered_at=d.delivered_at,
                lines=[
                    DispatchLineOut(
                        id=li.id,
                        order_line_id=li.order_line_id,
                        sku=lines[li.order_line_id].sku,
                        product_name=lines[li.order_line_id].product_name,
                        presentation_name=lines[li.order_line_id].presentation_name,
                        factor=lines[li.order_line_id].factor,
                        quantity=li.quantity,
                        rejected_quantity=li.rejected_quantity,
                    )
                    for li in d.lines
                ],
            )
        )
    return result
