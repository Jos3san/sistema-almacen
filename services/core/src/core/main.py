"""Entry point of the core service: creates the FastAPI app and its routes."""

import logging
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from almacen_security import TokenClaims
from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from core.catalog.api import router as catalog_router
from core.catalog.hooks import register_stock_reader
from core.db import get_engine
from core.dispatch import repository as dispatch_repository
from core.dispatch.api import router as dispatch_router
from core.errors import BusinessRuleError, ConflictError, DomainError, NotFoundError
from core.logging_config import configure_logging, request_id_var
from core.orders import reservations
from core.orders.api import router as orders_router
from core.orders.hooks import register_dispatch_reader
from core.security import guard
from core.stock import repository as stock_repository
from core.stock.api import router as stock_router
from core.stock.public import register_reservation_hooks

configure_logging()
logger = logging.getLogger(__name__)
access_logger = logging.getLogger("core.access")

app = FastAPI(title="core")
app.include_router(catalog_router)
app.include_router(stock_router)
app.include_router(orders_router)
app.include_router(dispatch_router)

# The stock tells orders when stock comes in or falls below what is reserved,
# without importing them (dependency inversion, docs/09 "Límites entre módulos").
register_reservation_hooks(reservations)
# In the same way, orders ask about their dispatches without importing them.
register_dispatch_reader(dispatch_repository)
# And the catalog asks whether there is stock before deactivating something.
register_stock_reader(stock_repository)

_ERROR_STATUS = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    BusinessRuleError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, error: DomainError) -> JSONResponse:
    """Turn the services' domain errors into HTTP answers (docs/06 D1.11)."""
    return JSONResponse(
        status_code=_ERROR_STATUS.get(type(error), status.HTTP_400_BAD_REQUEST),
        content={"detail": str(error)},
    )


@app.middleware("http")
async def log_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Log every request as one JSON line, tagged with its request id.

    Takes the id from the gateway's X-Request-ID header, or creates one when
    there is no gateway. Only the path is logged: never the query string,
    headers or body, which can hold tokens or personal data (docs/06 D1.7).
    Successful health checks go to DEBUG so they do not bury the rest.
    """
    request_id_var.set(request.headers.get("x-request-id") or str(uuid4()))
    start = perf_counter()
    status_code = 500  # Stays 500 if the endpoint raises an exception.
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        path = request.url.path
        app_path = path.removeprefix(request.scope.get("root_path", ""))
        is_quiet = app_path.startswith("/health") and status_code < 400
        access_logger.log(
            logging.DEBUG if is_quiet else logging.INFO,
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": path,
                    "status": status_code,
                    "duration_ms": round((perf_counter() - start) * 1000, 1),
                    "client_ip": request.client.host if request.client else None,
                }
            },
        )


@app.get("/health")
def health() -> dict[str, str]:
    """Report that the service process is alive.

    Used by Docker health checks, the gateway and the external monitor.
    It does not check the database; that is `/health/ready` (docs/06 D1.2).
    """
    return {"status": "ok"}


@app.get(
    "/health/ready",
    responses={503: {"description": "The database is not reachable"}},
)
def health_ready(
    engine: Annotated[Engine, Depends(get_engine)], response: Response
) -> dict[str, str]:
    """Report that the service can serve requests: alive AND able to query its database.

    Used by the Compose health check and the external monitor (docs/06 D1.2).
    On failure it answers 503 with no internal details (docs/06 D1.10, A10);
    the cause is written to the log instead.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.exception("Readiness check failed: database not reachable")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}
    return {"status": "ok"}


@app.get(
    "/v1/me",
    responses={401: {"description": "Missing or invalid token"}},
)
def me(user: Annotated[TokenClaims, Depends(guard.current_user())]) -> dict[str, object]:
    """Return who is calling, according to their access token (T-11).

    Needs a valid token but no specific permission. The data comes only from
    the token: core does not ask auth (ADR-0007).
    """
    return {
        "user_id": user.user_id,
        "name": user.name,
        "permissions": sorted(user.permissions),
    }
