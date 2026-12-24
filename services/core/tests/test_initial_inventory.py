"""Tests for the initial inventory of a location (HU-14, UC-09, docs/03 rule 16).

They use the real template of the repository: if the template and the reader
stop matching, CI fails.
"""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from almacen_security import TokenClaims
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from core.errors import ConflictError
from core.stock import initial_inventory

TEMPLATE = (
    Path(__file__).resolve().parents[3]
    / "docs"
    / "plantillas"
    / "Plantilla_Inventario_Inicial.xlsx"
)
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
OWNER = [
    "catalog.manage",
    "location.manage",
    "supplier.manage",
    "stock.read",
    "stock.receive",
    "kardex.read",
    "adjustment.request",
    "inventory.initial_load",
]


@pytest.fixture
def owner(as_user):
    """The owner: the only profile that can load the initial inventory."""
    return as_user(OWNER)


@pytest.fixture
def world(client, owner):
    """A store, a pencil (with its own barcode and a box of 12) and a notebook."""

    def create(path: str, body: dict) -> dict:
        response = client.post(path, json=body, headers=owner)
        assert response.status_code == 201, response.text
        return response.json()

    category = create("/v1/categories", {"name": "Escritura"})["id"]
    ids = {}
    for sku, barcode in (("P-1", "0750000000017"), ("P-2", None)):
        ids[sku] = create(
            "/v1/products",
            {
                "sku": sku,
                "name": f"Producto {sku}",
                "category_id": category,
                "base_unit": "UNIDAD",
                "barcode": barcode,
            },
        )["id"]
    create(
        f"/v1/products/{ids['P-1']}/presentations",
        {"name": "CAJA", "factor": 12, "barcode": "0750000000024"},
    )
    ids["store"] = create("/v1/locations", {"name": "Tienda", "type": "STORE"})["id"]
    return ids


def count_file(*rows: tuple, keep_examples: bool = False) -> bytes:
    """The real template filled in with these (code, quantity) rows."""
    workbook = load_workbook(TEMPLATE)
    sheet = workbook["Conteo"]
    if not keep_examples:
        sheet.delete_rows(2, sheet.max_row)
    for row in rows:
        sheet.append(list(row))
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def upload(client, headers, location_id: int, content: bytes, dry_run: bool = False):
    """Send a count to the endpoint."""
    return client.post(
        f"/v1/locations/{location_id}/initial-inventory",
        params={"dry_run": str(dry_run).lower()},
        files={"file": ("conteo.xlsx", content, XLSX)},
        headers=headers,
    )


def units(client, headers, sku: str) -> int:
    """Physical stock of a product in the only location."""
    item = client.get("/v1/stock", params={"q": sku}, headers=headers).json()["items"][0]
    return item["locations"][0]["physical"]


def test_initial_inventory_needs_its_permission(client, as_user, world):
    """Without a token: 401. Someone who can only propose adjustments: 403."""
    content = count_file(("P-1", 5))

    assert upload(client, {}, world["store"], content).status_code == 401
    other = as_user(["adjustment.request", "stock.receive"])
    assert upload(client, other, world["store"], content).status_code == 403


def test_load_by_sku_or_barcode(client, owner, world):
    """A barcode with a leading zero and a lowercase SKU both work; the kardex starts here."""
    content = count_file(("0750000000017", 36), ("p-2", 10))

    response = upload(client, owner, world["store"], content)

    assert response.status_code == 200, response.text
    report = response.json()
    assert (report["products"], report["units"]) == (2, 46)
    assert (units(client, owner, "P-1"), units(client, owner, "P-2")) == (36, 10)
    kardex = client.get("/v1/kardex", params={"product_id": world["P-1"]}, headers=owner)
    movement = kardex.json()["items"][0]
    assert (movement["type"], movement["balance_after"]) == ("ADJUSTMENT", 36)
    assert movement["document_id"] == report["adjustment_id"]


def test_dry_run_is_the_default_and_saves_nothing(client, owner, world):
    """Without dry_run=false the file is only checked."""
    response = client.post(
        f"/v1/locations/{world['store']}/initial-inventory",
        files={"file": ("conteo.xlsx", count_file(("P-1", 5)), XLSX)},
        headers=owner,
    )

    assert response.status_code == 200
    assert (response.json()["dry_run"], response.json()["units"]) == (True, 5)
    assert response.json()["adjustment_id"] is None
    assert units(client, owner, "P-1") == 0


def test_all_problems_are_reported_and_nothing_is_saved(client, owner, world):
    """One good row and six bad ones: each bad row is explained and the good one is not saved."""
    content = count_file(
        ("P-1", 5),
        ("NO-EXISTE", 1),
        ("0750000000024", 3),  # the box of 12: "3" would load 3 units instead of 36
        ("0750000000017", 2),  # P-1 again, by its barcode
        ("P-2", -1),
        ("P-2", 1.5),
        ("P-2", "Infinity"),
    )

    response = upload(client, owner, world["store"], content)

    assert response.status_code == 422
    errors = response.json()["errors"]
    assert [error["row"] for error in errors] == [3, 4, 5, 6, 7, 8]
    assert "12 unidades" in errors[1]["message"]
    assert "fila 2" in errors[2]["message"]
    assert units(client, owner, "P-1") == 0


def test_example_rows_and_empty_counts_are_rejected(client, owner, world):
    """The grey rows must be deleted, and a file without quantities loads nothing."""
    examples = upload(client, owner, world["store"], count_file(keep_examples=True))
    empty = upload(client, owner, world["store"], count_file(("P-1", 0)))

    assert examples.status_code == empty.status_code == 422
    assert "ejemplo" in examples.json()["errors"][0]["message"]


def test_a_code_of_two_products_is_not_guessed(client, owner, world):
    """If the SKU of one product is the barcode of another, the row is an error."""
    category = client.get("/v1/categories", headers=owner).json()[0]["id"]
    body = {
        "sku": "0750000000017",
        "name": "Otro",
        "category_id": category,
        "base_unit": "UNIDAD",
    }
    assert client.post("/v1/products", json=body, headers=owner).status_code == 201

    response = upload(client, owner, world["store"], count_file(("0750000000017", 5)))

    assert "más de un producto" in response.json()["errors"][0]["message"]


def test_only_once_per_location(client, owner, world):
    """The second load is rejected (409) and the stock stays as it was (rule 16)."""
    upload(client, owner, world["store"], count_file(("P-1", 5)))

    again = upload(client, owner, world["store"], count_file(("P-2", 7)))

    assert again.status_code == 409
    assert units(client, owner, "P-2") == 0


def test_a_location_with_stock_is_rejected(client, owner, world):
    """Goods already received would be counted twice: 409."""
    supplier = client.post(
        "/v1/suppliers", json={"ruc": "20123456789", "business_name": "Proveedor"}, headers=owner
    ).json()
    product = client.get(f"/v1/products/{world['P-1']}", headers=owner).json()
    base = next(p["id"] for p in product["presentations"] if p["factor"] == 1)
    receipt = {
        "location_id": world["store"],
        "supplier_id": supplier["id"],
        "document_number": "F001-1",
        "lines": [{"presentation_id": base, "quantity": 5}],
    }
    assert (
        client.post(
            "/v1/receipts", json=receipt, headers={**owner, "Idempotency-Key": str(uuid4())}
        ).status_code
        == 201
    )

    response = upload(client, owner, world["store"], count_file(("P-1", 5)))

    assert response.status_code == 409
    assert units(client, owner, "P-1") == 5


def test_unknown_location(client, owner, world):
    """A location that does not exist: 404."""
    assert upload(client, owner, 9999, count_file(("P-1", 5))).status_code == 404


def test_two_loads_at_once_only_one_wins(client, owner, world, app_engine):
    """Double click on "load": exactly one file is saved, even with different products."""
    user = TokenClaims(user_id="user-1", name="Usuario Ejemplo", permissions=frozenset(OWNER))

    def load(content: bytes) -> bool:
        with Session(app_engine) as session:
            try:
                initial_inventory.load(session, user, world["store"], content, dry_run=False)
                return True
            except ConflictError:
                return False

    files = [count_file(("P-1", 5)), count_file(("P-2", 5))] * 3
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(load, files))

    assert results.count(True) == 1
    assert units(client, owner, "P-1") + units(client, owner, "P-2") == 5
