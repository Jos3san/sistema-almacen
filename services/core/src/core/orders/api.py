"""HTTP endpoints of orders and payments (docs/09). Each one declares the permission it needs."""

from typing import Annotated
from uuid import UUID

from almacen_security import TokenClaims
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from core.config import BusinessSettings, get_business_settings
from core.db import get_session
from core.orders import service
from core.orders.schemas import (
    CloseShortagesIn,
    LineQuantityIn,
    OrderCreate,
    OrderLineIn,
    OrderOut,
    OrdersSummaryOut,
    OrderStatus,
    OrderSummaryOut,
    OrderUpdate,
    Page,
    PaymentIn,
    PaymentOut,
    ShortageOut,
)
from core.security import guard

router = APIRouter(prefix="/v1", tags=["orders"])

DbSession = Annotated[Session, Depends(get_session)]
Reader = Annotated[TokenClaims, Depends(guard.require("order.read"))]
Creator = Annotated[TokenClaims, Depends(guard.require("order.create"))]
Updater = Annotated[TokenClaims, Depends(guard.require("order.update"))]
ShortageCloser = Annotated[TokenClaims, Depends(guard.require("order.close_shortage"))]
Canceller = Annotated[TokenClaims, Depends(guard.require("order.cancel"))]
Cashier = Annotated[TokenClaims, Depends(guard.require("payment.register"))]
ReportViewer = Annotated[TokenClaims, Depends(guard.require("report.view"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]

_ERRORS = {
    401: {"description": "Missing or invalid token"},
    403: {"description": "Missing permission"},
}
_CHANGE_ERRORS = {
    **_ERRORS,
    404: {"description": "The order or line does not exist"},
    409: {"description": "The order is closed, or changed meanwhile (retry)"},
    422: {"description": "The change breaks a business rule"},
}


@router.post(
    "/orders",
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": OrderOut, "description": "Already created with this Idempotency-Key"},
        409: {"description": "The Idempotency-Key belongs to another user"},
        422: {"description": "Inactive customer, location or presentation, or no price"},
        **_ERRORS,
    },
)
def create_order(
    body: OrderCreate,
    user: Creator,
    session: DbSession,
    response: Response,
    idempotency_key: Annotated[
        UUID,
        Header(
            alias="Idempotency-Key",
            description="A new UUID per order, created by the app; repeat it on retries",
        ),
    ],
) -> OrderOut:
    """Create an order: it reserves what is available and the rest stays to get (UC-16).

    Retrying with the same Idempotency-Key returns the same order (200), never a copy.
    """
    order, created = service.create_order(session, user, body, idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return service.order_view(session, order)


@router.get("/orders", responses=_ERRORS)
def list_orders(
    _: Reader,
    session: DbSession,
    status_filter: Annotated[OrderStatus | None, Query(alias="status")] = None,
    seller_id: Annotated[str | None, Query(max_length=64)] = None,
    customer_id: int | None = None,
    number: int | None = None,
    late: Annotated[bool, Query(description="Only open ones, due before today")] = False,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[OrderSummaryOut]:
    """Orders, newest first, with total and payment status (UC-27)."""
    items, total = service.list_orders(
        session, status_filter, seller_id, customer_id, number, late, limit, offset
    )
    return Page[OrderSummaryOut](items=items, total=total)


@router.get("/orders-summary", responses=_ERRORS)
def get_orders_summary(user: Reader, session: DbSession, mine: bool = False) -> OrdersSummaryOut:
    """Orders of today, open and late, for the home screen (RF-47).

    mine counts only the orders of whoever asks. Money comes only with report.view.
    """
    return service.orders_summary(session, user, mine)


@router.get("/orders/{order_id}", responses={**_ERRORS, 404: {"description": "Not found"}})
def get_order(order_id: int, _: Reader, session: DbSession) -> OrderOut:
    """An order with its lines: reserved, to get and closed of each one."""
    return service.get_order(session, order_id)


@router.get(
    "/orders/{order_id}/sale-note.pdf",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {}}, "description": "The sale note (A4)"},
        404: {"description": "Not found"},
        **_ERRORS,
    },
)
def get_sale_note(
    order_id: int,
    _: Reader,
    session: DbSession,
    business: Annotated[BusinessSettings, Depends(get_business_settings)],
) -> Response:
    """The order's sale note in PDF, with the current quantities, to print or share (UC-19)."""
    number, pdf = service.sale_note(session, order_id, business)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="nota-de-venta-{number:06d}.pdf"',
            # It holds the customer's personal data: no cache in browsers or proxies.
            "Cache-Control": "no-store",
        },
    )


@router.patch("/orders/{order_id}", responses=_CHANGE_ERRORS)
def reschedule_order(
    order_id: int, body: OrderUpdate, user: Updater, session: DbSession
) -> OrderOut:
    """Change or remove the delivery date of an open order (RF-44)."""
    return service.order_view(session, service.reschedule(session, user, order_id, body))


@router.post("/orders/{order_id}/lines", responses=_CHANGE_ERRORS)
def add_line(order_id: int, body: OrderLineIn, user: Updater, session: DbSession) -> OrderOut:
    """Add a presentation to an open order (UC-17)."""
    return service.order_view(session, service.add_line(session, user, order_id, body))


@router.patch("/orders/{order_id}/lines/{line_id}", responses=_CHANGE_ERRORS)
def change_line(
    order_id: int, line_id: int, body: LineQuantityIn, user: Updater, session: DbSession
) -> OrderOut:
    """Set the total quantity of a line; 0 removes what was not dispatched (UC-17)."""
    order = service.change_line(session, user, order_id, line_id, body)
    return service.order_view(session, order)


@router.post("/orders/{order_id}/close-shortages", responses=_CHANGE_ERRORS)
def close_shortages(
    order_id: int, body: CloseShortagesIn, user: ShortageCloser, session: DbSession
) -> OrderOut:
    """The customer does not wait: close what is still to get, of one line or all (RF-43)."""
    return service.order_view(session, service.close_shortages(session, user, order_id, body))


@router.post("/orders/{order_id}/cancel", responses=_CHANGE_ERRORS)
def cancel_order(order_id: int, user: Canceller, session: DbSession) -> OrderOut:
    """Cancel an order with nothing dispatched: its reservations go back (UC-18)."""
    return service.order_view(session, service.cancel_order(session, user, order_id))


@router.post(
    "/orders/{order_id}/payments",
    status_code=status.HTTP_201_CREATED,
    responses={
        **_ERRORS,
        403: {"description": "Missing permission (a negative payment needs payment.correct)"},
        404: {"description": "The order does not exist"},
        200: {"model": PaymentOut, "description": "Already saved with this Idempotency-Key"},
        409: {"description": "The order is cancelled, or the key belongs to another payment"},
    },
)
def add_payment(
    order_id: int,
    body: PaymentIn,
    user: Cashier,
    session: DbSession,
    response: Response,
    idempotency_key: Annotated[
        UUID,
        Header(
            alias="Idempotency-Key",
            description="A new UUID per payment, created by the app; repeat it on retries",
        ),
    ],
) -> PaymentOut:
    """Register money received (UC-20). A negative amount returns money: owner only.

    A courier only reaches the orders they deliver. Retrying with the same
    Idempotency-Key returns the same payment (200), never a second one.
    """
    if body.amount < 0 and not user.has("payment.correct"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "A negative payment needs payment.correct")
    payment, created = service.add_payment(session, user, order_id, body, idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return payment


@router.get("/orders/{order_id}/payments", responses={**_ERRORS, 404: {"description": "Not found"}})
def list_payments(order_id: int, user: Cashier, session: DbSession) -> list[PaymentOut]:
    """Payments of an order, oldest first. A courier: only of the orders they deliver."""
    return service.list_payments(session, user, order_id)


@router.get("/shortages", responses=_ERRORS)
def list_shortages(
    _: ReportViewer, session: DbSession, location_id: int | None = None
) -> list[ShortageOut]:
    """Products that orders are waiting for, per location, oldest first (UC-30, RF-41)."""
    return service.list_shortages(session, location_id)
