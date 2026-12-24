"""HTTP endpoints of the stock (docs/09). Each one declares the permission it needs."""

from typing import Annotated

from almacen_security import TokenClaims
from fastapi import APIRouter, Depends, Query, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from core.db import get_session
from core.excel import read_upload
from core.security import guard
from core.stock import initial_inventory, service
from core.stock import repository as repo
from core.stock.models import Adjustment, Receipt, Transfer
from core.stock.schemas import (
    AdjustmentCreate,
    AdjustmentOut,
    AdjustmentStatus,
    InitialInventoryReport,
    LowStockOut,
    MovementOut,
    Page,
    ProductStockOut,
    ReceiptCreate,
    ReceiptOut,
    TransferCreate,
    TransferOut,
)

router = APIRouter(prefix="/v1", tags=["stock"])

DbSession = Annotated[Session, Depends(get_session)]
StockReader = Annotated[TokenClaims, Depends(guard.require("stock.read"))]
KardexReader = Annotated[TokenClaims, Depends(guard.require("kardex.read"))]
Receiver = Annotated[TokenClaims, Depends(guard.require("stock.receive"))]
Transferrer = Annotated[TokenClaims, Depends(guard.require("stock.transfer"))]
AdjustmentRequester = Annotated[TokenClaims, Depends(guard.require("adjustment.request"))]
AdjustmentApprover = Annotated[TokenClaims, Depends(guard.require("adjustment.approve"))]
ReportViewer = Annotated[TokenClaims, Depends(guard.require("report.view"))]
InitialLoader = Annotated[TokenClaims, Depends(guard.require("inventory.initial_load"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]

_ERRORS = {
    401: {"description": "Missing or invalid token"},
    403: {"description": "Missing permission"},
}


@router.get("/stock", responses=_ERRORS)
def get_stock(
    _: StockReader,
    session: DbSession,
    q: Annotated[str | None, Query(max_length=100, description="Name, SKU or barcode")] = None,
    location_id: int | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[ProductStockOut]:
    """Physical, reserved and available stock per location, in presentations, with low-stock
    marks (UC-10)."""
    items, total = service.stock_view(session, q, location_id, limit, offset)
    return Page[ProductStockOut](items=items, total=total)


@router.get("/low-stock", responses=_ERRORS)
def get_low_stock(_: ReportViewer, session: DbSession) -> list[LowStockOut]:
    """Products below their minimum in a location, the most urgent first (RF-24)."""
    return service.low_stock(session)


@router.get("/kardex", responses=_ERRORS)
def get_kardex(
    _: KardexReader,
    session: DbSession,
    product_id: int,
    location_id: int | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[MovementOut]:
    """Every movement of a product, newest first (UC-15). The kardex cannot be edited."""
    movements, total = repo.kardex(session, product_id, location_id, limit, offset)
    return Page[MovementOut](items=movements, total=total)


@router.post("/receipts", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_receipt(body: ReceiptCreate, user: Receiver, session: DbSession) -> ReceiptOut:
    """Register goods received; each line adds quantity x factor to the physical stock (UC-11)."""
    return service.create_receipt(session, user, body)


@router.get("/receipts", responses=_ERRORS)
def list_receipts(
    _: Receiver, session: DbSession, limit: Limit = 50, offset: Offset = 0
) -> Page[ReceiptOut]:
    """Receipts, newest first."""
    items, total = repo.list_documents(session, Receipt, limit, offset)
    return Page[ReceiptOut](items=items, total=total)


@router.post("/transfers", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_transfer(body: TransferCreate, user: Transferrer, session: DbSession) -> TransferOut:
    """Move available stock between two locations, at once (UC-12)."""
    return service.create_transfer(session, user, body)


@router.get("/transfers", responses=_ERRORS)
def list_transfers(
    _: Transferrer, session: DbSession, limit: Limit = 50, offset: Offset = 0
) -> Page[TransferOut]:
    """Transfers, newest first."""
    items, total = repo.list_documents(session, Transfer, limit, offset)
    return Page[TransferOut](items=items, total=total)


@router.post("/adjustments", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def request_adjustment(
    body: AdjustmentCreate, user: AdjustmentRequester, session: DbSession
) -> AdjustmentOut:
    """Propose an adjustment with a reason. Stock changes only when the owner approves it."""
    return service.request_adjustment(session, user, body)


@router.get("/adjustments", responses=_ERRORS)
def list_adjustments(
    _: AdjustmentRequester,
    session: DbSession,
    status_filter: Annotated[AdjustmentStatus | None, Query(alias="status")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Page[AdjustmentOut]:
    """Adjustments, newest first; status=PENDING lists the ones waiting for approval."""
    items, total = repo.list_documents(session, Adjustment, limit, offset, status_filter)
    return Page[AdjustmentOut](items=items, total=total)


@router.post("/adjustments/{adjustment_id}/approve", responses=_ERRORS)
def approve_adjustment(
    adjustment_id: int, user: AdjustmentApprover, session: DbSession
) -> AdjustmentOut:
    """Approve a pending adjustment: the stock changes now (UC-14)."""
    return service.decide_adjustment(session, user, adjustment_id, approve=True)


@router.post("/adjustments/{adjustment_id}/reject", responses=_ERRORS)
def reject_adjustment(
    adjustment_id: int, user: AdjustmentApprover, session: DbSession
) -> AdjustmentOut:
    """Reject a pending adjustment: the stock does not change (UC-14)."""
    return service.decide_adjustment(session, user, adjustment_id, approve=False)


@router.post(
    "/locations/{location_id}/initial-inventory",
    responses={
        200: {"model": InitialInventoryReport, "description": "Checked (dry run) or loaded"},
        409: {"description": "The location already has stock or an initial inventory"},
        413: {"description": "File larger than 10 MB"},
        422: {"model": InitialInventoryReport, "description": "Problems found: nothing was saved"},
        **_ERRORS,
    },
)
def load_initial_inventory(
    location_id: int,
    file: UploadFile,
    user: InitialLoader,
    session: DbSession,
    dry_run: bool = True,
) -> JSONResponse:
    """Load the physical count of a location from Excel, only once per location (UC-09).

    By default it only CHECKS the file (dry_run=true). With dry_run=false it
    loads everything, or nothing if any row has a problem.
    """
    report = initial_inventory.load(session, user, location_id, read_upload(file), dry_run)
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if report.errors else status.HTTP_200_OK
    return JSONResponse(report.model_dump(), status_code=code)
