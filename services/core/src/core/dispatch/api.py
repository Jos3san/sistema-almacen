"""HTTP endpoints of dispatches (docs/09). Each one declares the permission it needs."""

from typing import Annotated
from uuid import UUID

from almacen_security import TokenClaims
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from core.db import get_session
from core.dispatch import service
from core.dispatch.schemas import (
    DeliveryIn,
    DispatchCreate,
    DispatchOut,
    DispatchStatus,
    DispatchUpdate,
    Page,
    ReadyOrderOut,
)
from core.security import guard

router = APIRouter(prefix="/v1", tags=["dispatch"])

DbSession = Annotated[Session, Depends(get_session)]
Preparer = Annotated[TokenClaims, Depends(guard.require("dispatch.prepare"))]
Dispatcher = Annotated[TokenClaims, Depends(guard.require("dispatch.create"))]
Courier = Annotated[TokenClaims, Depends(guard.require("dispatch.deliver"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]

_ERRORS = {
    401: {"description": "Missing or invalid token"},
    403: {"description": "Missing permission"},
}
_CHANGE_ERRORS = {
    **_ERRORS,
    404: {"description": "It does not exist, or it is assigned to another courier"},
    409: {"description": "Its status does not allow it, or it changed meanwhile"},
    422: {"description": "The change breaks a business rule"},
}


def _reader(user: Annotated[TokenClaims, Depends(guard.current_user())]) -> TokenClaims:
    """Whoever prepares sees every dispatch; whoever delivers, only their own."""
    if not (user.has("dispatch.prepare") or user.has("dispatch.deliver")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission")
    return user


Reader = Annotated[TokenClaims, Depends(_reader)]


@router.get("/ready-orders", responses=_ERRORS)
def list_ready_orders(
    _: Preparer,
    session: DbSession,
    location_id: int | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[ReadyOrderOut]:
    """The warehouse's tray: orders with something reserved, most urgent first (UC-21)."""
    items, total = service.list_ready(session, location_id, limit, offset)
    return Page(items=items, total=total)


@router.get("/ready-orders/{order_id}", responses={**_ERRORS, 404: {"description": "Not found"}})
def get_ready_order(order_id: int, _: Preparer, session: DbSession) -> ReadyOrderOut:
    """One order as the tray shows it: what can leave now and what is still to get."""
    return service.get_ready(session, order_id)


@router.post("/orders/{order_id}/prepare", responses=_CHANGE_ERRORS)
def prepare_order(order_id: int, user: Preparer, session: DbSession) -> ReadyOrderOut:
    """Mark an order as being prepared (UC-21)."""
    return service.prepare(session, user, order_id)


@router.post(
    "/orders/{order_id}/dispatches",
    status_code=status.HTTP_201_CREATED,
    responses={
        **_CHANGE_ERRORS,
        200: {"model": DispatchOut, "description": "Already created with this Idempotency-Key"},
    },
)
def create_dispatch(
    order_id: int,
    body: DispatchCreate,
    user: Dispatcher,
    session: DbSession,
    response: Response,
    idempotency_key: Annotated[
        UUID,
        Header(
            alias="Idempotency-Key",
            description="A new UUID per dispatch, created by the app; repeat it on retries",
        ),
    ],
) -> DispatchOut:
    """Send all or part of what is reserved; the stock goes down now (UC-22).

    close_rest also needs order.close_shortage (H-10).
    """
    if body.close_rest and not user.has("order.close_shortage"):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Closing the rest needs order.close_shortage"
        )
    dispatch, created = service.create_dispatch(session, user, order_id, body, idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return service.views(session, [dispatch])[0]


@router.get("/dispatches", responses=_ERRORS)
def list_dispatches(
    user: Reader,
    session: DbSession,
    status: DispatchStatus | None = None,
    order_id: int | None = None,
    pending: bool = False,
    mine: bool = False,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[DispatchOut]:
    """Dispatches, newest first. A courier gets only the ones assigned to them.

    pending: only the ones not delivered yet, oldest first. mine: only the ones that
    whoever asks has to deliver, also for who can see them all.
    """
    items, total = service.list_dispatches(
        session, user, status, order_id, pending, mine, limit, offset
    )
    return Page(items=items, total=total)


@router.get("/dispatches/{dispatch_id}", responses={**_ERRORS, 404: {"description": "Not found"}})
def get_dispatch(dispatch_id: int, user: Reader, session: DbSession) -> DispatchOut:
    """One dispatch, with the customer's data and what is left to collect."""
    return service.get_dispatch(session, user, dispatch_id)


@router.patch("/dispatches/{dispatch_id}", responses=_CHANGE_ERRORS)
def update_dispatch(
    dispatch_id: int, body: DispatchUpdate, user: Dispatcher, session: DbSession
) -> DispatchOut:
    """Complete the boleta or factura, or change the courier before leaving."""
    return service.views(session, [service.update_dispatch(session, user, dispatch_id, body)])[0]


@router.post("/dispatches/{dispatch_id}/on-the-way", responses=_CHANGE_ERRORS)
def mark_on_the_way(dispatch_id: int, user: Courier, session: DbSession) -> DispatchOut:
    """The courier left with the goods (UC-24)."""
    return service.views(session, [service.mark_on_the_way(session, user, dispatch_id)])[0]


@router.post("/dispatches/{dispatch_id}/deliver", responses=_CHANGE_ERRORS)
def deliver(dispatch_id: int, body: DeliveryIn, user: Courier, session: DbSession) -> DispatchOut:
    """The customer received it; what they rejected goes back to the stock (UC-25)."""
    return service.views(session, [service.deliver(session, user, dispatch_id, body)])[0]
