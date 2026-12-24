"""HTTP endpoints of the catalog (docs/09). Each one declares the permission it needs."""

from typing import Annotated, Any

from almacen_security import TokenClaims
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from core.catalog import import_service, service
from core.catalog import repository as repo
from core.catalog.importer import read_template
from core.catalog.models import Brand, Category, Location, Product
from core.catalog.schemas import (
    CustomerCreate,
    CustomerOut,
    CustomerPage,
    CustomerUpdate,
    ImportProblem,
    ImportReport,
    LocationCreate,
    LocationOut,
    LocationUpdate,
    MinimumStockIn,
    MinimumStockOut,
    NamedCreate,
    NamedOut,
    NamedUpdate,
    PresentationCreate,
    PresentationUpdate,
    PriceTiersReplace,
    ProductCreate,
    ProductOut,
    ProductPage,
    ProductUpdate,
    SupplierCreate,
    SupplierOut,
    SupplierPage,
    SupplierUpdate,
)
from core.db import get_session
from core.errors import NotFoundError
from core.excel import read_upload
from core.security import guard

router = APIRouter(prefix="/v1", tags=["catalog"])

DbSession = Annotated[Session, Depends(get_session)]
LoggedIn = Annotated[TokenClaims, Depends(guard.current_user())]
CatalogManager = Annotated[TokenClaims, Depends(guard.require("catalog.manage"))]
PriceEditor = Annotated[TokenClaims, Depends(guard.require("price.edit"))]
LocationManager = Annotated[TokenClaims, Depends(guard.require("location.manage"))]
StockReader = Annotated[TokenClaims, Depends(guard.require("stock.read"))]
CustomerManager = Annotated[TokenClaims, Depends(guard.require("customer.manage"))]
SupplierManager = Annotated[TokenClaims, Depends(guard.require("supplier.manage"))]

_ERRORS = {
    401: {"description": "Missing or invalid token"},
    403: {"description": "Missing permission"},
}
_PRODUCT = {200: {"model": ProductOut}, **_ERRORS}
_PRODUCT_CREATED = {201: {"model": ProductOut}, **_ERRORS}


def product_out(product: Product, user: TokenClaims) -> dict[str, Any]:
    """A product as JSON; the cost is left out unless the user has cost.view (RNF-14)."""
    data = ProductOut.model_validate(product).model_dump(mode="json")
    if not user.has("cost.view"):
        data.pop("cost")
    return data


def _require_cost_permission(user: TokenClaims, sends_cost: bool) -> None:
    """Sending a cost needs cost.view, even with catalog.manage (docs/06 D2)."""
    if sends_cost and not user.has("cost.view"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission")


# ---------- categories and brands (support lists: any logged-in user can read them) ----------


@router.get("/categories", responses=_ERRORS)
def list_categories(_: LoggedIn, session: DbSession, all: bool = False) -> list[NamedOut]:
    """Product categories, sorted by name. Only active ones unless all=true."""
    return repo.list_all(session, Category, only_active=not all)


@router.post("/categories", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_category(body: NamedCreate, user: CatalogManager, session: DbSession) -> NamedOut:
    """Create a category (the name cannot repeat, regardless of case)."""
    return service.create_named(session, user, "category", body)


@router.patch("/categories/{category_id}", responses=_ERRORS)
def update_category(
    category_id: int, body: NamedUpdate, user: CatalogManager, session: DbSession
) -> NamedOut:
    """Rename or (de)activate a category."""
    return service.update_named(session, user, "category", category_id, body)


@router.get("/brands", responses=_ERRORS)
def list_brands(_: LoggedIn, session: DbSession, all: bool = False) -> list[NamedOut]:
    """Brands, sorted by name. Only active ones unless all=true."""
    return repo.list_all(session, Brand, only_active=not all)


@router.post("/brands", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_brand(body: NamedCreate, user: CatalogManager, session: DbSession) -> NamedOut:
    """Create a brand (the name cannot repeat, regardless of case)."""
    return service.create_named(session, user, "brand", body)


@router.patch("/brands/{brand_id}", responses=_ERRORS)
def update_brand(
    brand_id: int, body: NamedUpdate, user: CatalogManager, session: DbSession
) -> NamedOut:
    """Rename or (de)activate a brand."""
    return service.update_named(session, user, "brand", brand_id, body)


# ---------- locations ----------


@router.get("/locations", responses=_ERRORS)
def list_locations(_: LoggedIn, session: DbSession, all: bool = False) -> list[LocationOut]:
    """Stores and warehouses, sorted by name. Only active ones unless all=true."""
    return repo.list_all(session, Location, only_active=not all)


@router.post("/locations", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_location(body: LocationCreate, user: LocationManager, session: DbSession) -> LocationOut:
    """Create a store (STORE) or warehouse (WAREHOUSE)."""
    return service.create_location(session, user, body)


@router.patch("/locations/{location_id}", responses=_ERRORS)
def update_location(
    location_id: int, body: LocationUpdate, user: LocationManager, session: DbSession
) -> LocationOut:
    """Rename, change the address or (de)activate a location."""
    return service.update_location(session, user, location_id, body)


# ---------- products ----------


@router.get("/products", responses={200: {"model": ProductPage}, **_ERRORS})
def search_products(
    user: StockReader,
    session: DbSession,
    q: Annotated[str | None, Query(max_length=100, description="Name, SKU or barcode")] = None,
    category_id: int | None = None,
    all: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    """Search products by name (contains), SKU or barcode (exact). Paginated."""
    products, total = repo.search_products(session, q, category_id, not all, limit, offset)
    return {"items": [product_out(p, user) for p in products], "total": total}


@router.get("/products/{product_id}", responses={**_PRODUCT, 404: {"description": "Not found"}})
def get_product(product_id: int, user: StockReader, session: DbSession) -> dict[str, Any]:
    """A product with its presentations and price tiers."""
    product = repo.get_product(session, product_id)
    if product is None:
        raise NotFoundError("The product does not exist")
    return product_out(product, user)


@router.post("/products", status_code=status.HTTP_201_CREATED, responses=_PRODUCT_CREATED)
def create_product(body: ProductCreate, user: CatalogManager, session: DbSession) -> dict[str, Any]:
    """Create a product; its base presentation (factor 1) is created with it.

    Sending a cost also needs cost.view.
    """
    _require_cost_permission(user, body.cost is not None)
    return product_out(service.create_product(session, user, body), user)


@router.patch("/products/{product_id}", responses=_PRODUCT)
def update_product(
    product_id: int, body: ProductUpdate, user: CatalogManager, session: DbSession
) -> dict[str, Any]:
    """Change a product. SKU and base unit cannot change. Changing the cost needs cost.view."""
    _require_cost_permission(user, "cost" in body.model_fields_set)
    return product_out(service.update_product(session, user, product_id, body), user)


@router.post(
    "/products/{product_id}/presentations",
    status_code=status.HTTP_201_CREATED,
    responses=_PRODUCT_CREATED,
)
def add_presentation(
    product_id: int, body: PresentationCreate, user: CatalogManager, session: DbSession
) -> dict[str, Any]:
    """Add a presentation (CAJA, DOCENA...) with its factor, which cannot change later."""
    return product_out(service.add_presentation(session, user, product_id, body), user)


@router.patch("/presentations/{presentation_id}", responses=_PRODUCT)
def update_presentation(
    presentation_id: int, body: PresentationUpdate, user: CatalogManager, session: DbSession
) -> dict[str, Any]:
    """Rename, change the barcode or (de)activate a presentation (never its factor)."""
    return product_out(service.update_presentation(session, user, presentation_id, body), user)


@router.put("/presentations/{presentation_id}/price-tiers", responses=_PRODUCT)
def replace_price_tiers(
    presentation_id: int, body: PriceTiersReplace, user: PriceEditor, session: DbSession
) -> dict[str, Any]:
    """Replace all the price tiers of a presentation (there must be one from quantity 1)."""
    return product_out(
        service.replace_price_tiers(session, user, presentation_id, body.tiers), user
    )


@router.get("/products/{product_id}/minimum-stock", responses=_ERRORS)
def list_minimum_stock(
    product_id: int, _: StockReader, session: DbSession
) -> list[MinimumStockOut]:
    """The alert thresholds of a product. A location without one is not in the list."""
    return repo.minimums_of(session, product_id)


@router.put(
    "/products/{product_id}/minimum-stock/{location_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
)
def set_minimum_stock(
    product_id: int,
    location_id: int,
    body: MinimumStockIn,
    user: CatalogManager,
    session: DbSession,
) -> Response:
    """Set the alert threshold of a product in a location, in base units (0 = no alert)."""
    service.set_minimum_stock(session, user, product_id, location_id, body.quantity)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- customers ----------


@router.get("/customers", responses=_ERRORS)
def search_customers(
    _: CustomerManager,
    session: DbSession,
    q: Annotated[str | None, Query(max_length=100, description="Name or document number")] = None,
    all: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CustomerPage:
    """Search customers by name (contains) or document number (exact). Paginated."""
    customers, total = repo.search_customers(session, q, not all, limit, offset)
    return CustomerPage(items=customers, total=total)


@router.post("/customers", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_customer(body: CustomerCreate, user: CustomerManager, session: DbSession) -> CustomerOut:
    """Create a customer. The document is optional (generic customers)."""
    return service.create_customer(session, user, body)


@router.get("/customers/{customer_id}", responses=_ERRORS)
def get_customer(customer_id: int, _: CustomerManager, session: DbSession) -> CustomerOut:
    """One customer, active or not."""
    return service.get_customer(session, customer_id)


@router.patch("/customers/{customer_id}", responses=_ERRORS)
def update_customer(
    customer_id: int, body: CustomerUpdate, user: CustomerManager, session: DbSession
) -> CustomerOut:
    """Change a customer. To change the document, send both document fields."""
    return service.update_customer(session, user, customer_id, body)


# ---------- suppliers ----------


def _can_list_suppliers(user: LoggedIn) -> TokenClaims:
    """Suppliers can be read with supplier.manage, or with stock.receive to register an
    incoming delivery (support read, docs/06 D2)."""
    if not (user.has("supplier.manage") or user.has("stock.receive")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission")
    return user


@router.get("/suppliers", responses=_ERRORS)
def search_suppliers(
    _: Annotated[TokenClaims, Depends(_can_list_suppliers)],
    session: DbSession,
    q: Annotated[str | None, Query(max_length=100, description="Business name or RUC")] = None,
    all: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SupplierPage:
    """Search suppliers by business name (contains) or RUC (exact). Paginated."""
    suppliers, total = repo.search_suppliers(session, q, not all, limit, offset)
    return SupplierPage(items=suppliers, total=total)


@router.post("/suppliers", status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_supplier(body: SupplierCreate, user: SupplierManager, session: DbSession) -> SupplierOut:
    """Create a supplier. The RUC (11 digits) cannot repeat or change later."""
    return service.create_supplier(session, user, body)


@router.get("/suppliers/{supplier_id}", responses=_ERRORS)
def get_supplier(supplier_id: int, _: SupplierManager, session: DbSession) -> SupplierOut:
    """One supplier, active or not."""
    return service.get_supplier(session, supplier_id)


@router.patch("/suppliers/{supplier_id}", responses=_ERRORS)
def update_supplier(
    supplier_id: int, body: SupplierUpdate, user: SupplierManager, session: DbSession
) -> SupplierOut:
    """Change a supplier's name, contact, phone or status (never its RUC)."""
    return service.update_supplier(session, user, supplier_id, body)


# ---------- import from the Excel template (HU-10) ----------

CatalogImporter = Annotated[TokenClaims, Depends(guard.require("catalog.import"))]


@router.post(
    "/catalog/import",
    responses={
        200: {"model": ImportReport, "description": "Checked (dry run) or imported"},
        413: {"description": "File larger than 10 MB"},
        422: {"model": ImportReport, "description": "Problems found: nothing was saved"},
        **_ERRORS,
    },
)
def import_catalog(
    file: UploadFile, user: CatalogImporter, session: DbSession, dry_run: bool = True
) -> JSONResponse:
    """Import the product template (.xlsx): locations, products, presentations, prices, minimums.

    By default it only CHECKS the file (dry_run=true) and saves nothing. With
    dry_run=false it saves everything, or nothing if any row has a problem. An
    existing SKU is updated; base units and presentation factors never change.
    """
    result = import_service.import_catalog(session, user, read_template(read_upload(file)), dry_run)
    report = ImportReport(
        dry_run=result.dry_run,
        created=dict(result.created),
        updated=dict(result.updated),
        errors=[ImportProblem(sheet=e.sheet, row=e.row, message=e.message) for e in result.errors],
    )
    code = status.HTTP_422_UNPROCESSABLE_CONTENT if report.errors else status.HTTP_200_OK
    return JSONResponse(report.model_dump(), status_code=code)
