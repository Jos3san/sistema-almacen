"""Tests for the stock: one way to change it, a kardex nobody can edit, and no negatives
even under concurrency (docs/09, docs/03 rules 1, 2, 11, 13)."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from almacen_security import TokenClaims
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session

from core.errors import BusinessRuleError
from core.stock import service
from core.stock.schemas import ProductQuantityIn, ReceiptCreate, TransferCreate

SETUP = ["catalog.manage", "price.edit", "location.manage", "supplier.manage", "stock.read"]
WAREHOUSE = [
    "stock.read", "stock.receive", "stock.transfer", "adjustment.request", "kardex.read",
]  # fmt: skip
OWNER = [*SETUP, *WAREHOUSE, "adjustment.approve"]


@pytest.fixture
def owner(as_user):
    """The owner: can set up the catalog and do every stock operation."""
    return as_user(OWNER)


@pytest.fixture
def world(client, owner):
    """A pencil sold by unit and by box of 12, a supplier and two locations."""
    category = client.post("/v1/categories", json={"name": "Escritura"}, headers=owner).json()
    product = client.post(
        "/v1/products",
        json={
            "sku": "P-1",
            "name": "Lapicero",
            "category_id": category["id"],
            "base_unit": "UNIDAD",
        },
        headers=owner,
    ).json()
    product = client.post(
        f"/v1/products/{product['id']}/presentations",
        json={"name": "CAJA", "factor": 12},
        headers=owner,
    ).json()
    store = client.post("/v1/locations", json={"name": "Tienda", "type": "STORE"}, headers=owner)
    warehouse = client.post(
        "/v1/locations", json={"name": "Almacén", "type": "WAREHOUSE"}, headers=owner
    )
    supplier = client.post(
        "/v1/suppliers", json={"ruc": "20123456789", "business_name": "Proveedor"}, headers=owner
    )
    by_name = {p["name"]: p["id"] for p in product["presentations"]}
    return {
        "product": product["id"],
        "unit": by_name["UNIDAD"],
        "box": by_name["CAJA"],
        "store": store.json()["id"],
        "warehouse": warehouse.json()["id"],
        "supplier": supplier.json()["id"],
    }


def receive(client, headers, world, location, lines):
    """Register a receipt; lines are (presentation key, quantity)."""
    return client.post(
        "/v1/receipts",
        json={
            "location_id": world[location],
            "supplier_id": world["supplier"],
            "document_number": "F001-123",
            "lines": [{"presentation_id": world[key], "quantity": q} for key, q in lines],
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )


def stock_at(client, headers, world, location) -> dict:
    """The stock row of the pencil in one location."""
    item = client.get("/v1/stock", params={"q": "P-1"}, headers=headers).json()["items"][0]
    return next(row for row in item["locations"] if row["location_id"] == world[location])


def kardex(client, headers, world, location=None) -> list[dict]:
    """The kardex of the pencil, newest first."""
    params = {"product_id": world["product"]}
    if location:
        params["location_id"] = world[location]
    return client.get("/v1/kardex", params=params, headers=headers).json()["items"]


# ---------- permissions ----------


def test_stock_endpoints_need_their_permissions(client, as_user, world):
    """No token: 401. A courier cannot receive; the warehouse cannot approve adjustments (403)."""
    assert client.get("/v1/stock").status_code == 401
    assert (
        receive(client, as_user(["stock.read"]), world, "store", [("unit", 1)]).status_code == 403
    )
    assert client.post("/v1/adjustments/1/approve", headers=as_user(WAREHOUSE)).status_code == 403


# ---------- deactivating something that has stock ----------


def test_a_product_or_location_with_stock_cannot_be_deactivated(client, owner, world):
    """Its units would become invisible: 422 until they are gone, then it works."""
    receive(client, owner, world, "store", [("unit", 5)])
    product = f"/v1/products/{world['product']}"
    store = f"/v1/locations/{world['store']}"
    off = {"active": False}

    assert client.patch(product, json=off, headers=owner).status_code == 422
    assert client.patch(store, json=off, headers=owner).status_code == 422
    # Everything else can still change, and an empty location can be closed.
    assert client.patch(store, json={"address": "Av. 1"}, headers=owner).status_code == 200
    warehouse = f"/v1/locations/{world['warehouse']}"
    assert client.patch(warehouse, json=off, headers=owner).status_code == 200
    client.patch(warehouse, json={"active": True}, headers=owner)

    transfer = client.post(
        "/v1/transfers",
        json={
            "from_location_id": world["store"],
            "to_location_id": world["warehouse"],
            "lines": [{"product_id": world["product"], "quantity": 5}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    )
    assert transfer.status_code == 201, transfer.text
    assert client.patch(store, json=off, headers=owner).status_code == 200
    assert client.patch(product, json=off, headers=owner).status_code == 422


# ---------- receipts ----------


def test_receipt_adds_quantity_times_factor(client, owner, world):
    """3 boxes of 12 + 5 units = 41 units in the base unit (rule 5), one kardex line."""
    response = receive(client, owner, world, "store", [("box", 3), ("unit", 5)])

    assert response.status_code == 201
    row = stock_at(client, owner, world, "store")
    assert (row["physical"], row["reserved"], row["available"]) == (41, 0, 41)
    # What the app needs to show it as "3 cajas + 5 unidades".
    item = client.get("/v1/stock", params={"q": "P-1"}, headers=owner).json()["items"][0]
    assert [(p["name"], p["factor"]) for p in item["presentations"]] == [
        ("CAJA", 12),
        ("UNIDAD", 1),
    ]
    movement = kardex(client, owner, world, "store")[0]
    assert (movement["type"], movement["quantity"], movement["balance_after"]) == (
        "RECEIPT",
        41,
        41,
    )


# ---------- transfers ----------


def test_transfer_moves_available_stock_between_locations(client, owner, world):
    """The origin goes down, the destination goes up, and both appear in the kardex."""
    receive(client, owner, world, "warehouse", [("unit", 10)])

    response = client.post(
        "/v1/transfers",
        json={
            "from_location_id": world["warehouse"],
            "to_location_id": world["store"],
            "lines": [{"product_id": world["product"], "quantity": 4}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 201
    assert stock_at(client, owner, world, "warehouse")["physical"] == 6
    assert stock_at(client, owner, world, "store")["physical"] == 4
    assert {m["type"] for m in kardex(client, owner, world)} == {
        "RECEIPT",
        "TRANSFER_OUT",
        "TRANSFER_IN",
    }


def test_transfer_cannot_move_more_than_available(client, owner, world):
    """Moving 11 when there are 10 is rejected (422) and nothing changes."""
    receive(client, owner, world, "warehouse", [("unit", 10)])

    response = client.post(
        "/v1/transfers",
        json={
            "from_location_id": world["warehouse"],
            "to_location_id": world["store"],
            "lines": [{"product_id": world["product"], "quantity": 11}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    )

    assert response.status_code == 422
    assert stock_at(client, owner, world, "warehouse")["physical"] == 10
    assert stock_at(client, owner, world, "store")["physical"] == 0


# ---------- adjustments ----------


def request_adjustment(client, headers, world, quantity, reason="LOSS"):
    """Propose an adjustment of the pencil in the store."""
    return client.post(
        "/v1/adjustments",
        json={
            "location_id": world["store"],
            "reason": reason,
            "lines": [{"product_id": world["product"], "quantity": quantity}],
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )


def test_adjustment_moves_stock_only_when_approved(client, owner, world):
    """A proposal changes nothing; the approval does (rule 13). It cannot be decided twice."""
    receive(client, owner, world, "store", [("unit", 10)])
    adjustment = request_adjustment(client, owner, world, -3).json()

    assert adjustment["status"] == "PENDING"
    assert stock_at(client, owner, world, "store")["physical"] == 10

    approved = client.post(f"/v1/adjustments/{adjustment['id']}/approve", headers=owner)
    again = client.post(f"/v1/adjustments/{adjustment['id']}/approve", headers=owner)

    assert approved.json()["status"] == "APPROVED"
    assert stock_at(client, owner, world, "store")["physical"] == 7
    assert again.status_code == 409


def test_rejected_adjustment_does_not_move_stock(client, owner, world):
    """Rejecting leaves the stock as it was."""
    receive(client, owner, world, "store", [("unit", 10)])
    adjustment = request_adjustment(client, owner, world, 5, reason="COUNT").json()

    response = client.post(f"/v1/adjustments/{adjustment['id']}/reject", headers=owner)

    assert response.json()["status"] == "REJECTED"
    assert stock_at(client, owner, world, "store")["physical"] == 10


def test_adjustment_cannot_leave_negative_stock(client, owner, world):
    """Removing 11 of 10 is rejected (422) and the adjustment stays pending."""
    receive(client, owner, world, "store", [("unit", 10)])
    adjustment = request_adjustment(client, owner, world, -11).json()

    response = client.post(f"/v1/adjustments/{adjustment['id']}/approve", headers=owner)

    assert response.status_code == 422
    pending = client.get("/v1/adjustments", params={"status": "PENDING"}, headers=owner).json()
    assert [a["id"] for a in pending["items"]] == [adjustment["id"]]
    assert stock_at(client, owner, world, "store")["physical"] == 10


# ---------- a retry never moves stock twice ----------


def documents(world):
    """The path and a valid body of each document that can move stock."""
    line = {"product_id": world["product"], "quantity": 4}
    return {
        "/v1/receipts": {
            "location_id": world["store"],
            "supplier_id": world["supplier"],
            "document_number": "F001-7",
            "lines": [{"presentation_id": world["box"], "quantity": 1}],
        },
        "/v1/transfers": {
            "from_location_id": world["warehouse"],
            "to_location_id": world["store"],
            "lines": [line],
        },
        "/v1/adjustments": {"location_id": world["store"], "reason": "COUNT", "lines": [line]},
    }


@pytest.mark.parametrize("path", ["/v1/receipts", "/v1/transfers", "/v1/adjustments"])
def test_the_same_key_returns_the_same_document(client, owner, as_user, world, path):
    """Without a key: 422. A retry answers 200 with the same document and no new movement;
    the key of someone else is refused (409)."""
    receive(client, owner, world, "warehouse", [("unit", 4)])
    body = documents(world)[path]
    keyed = {**owner, "Idempotency-Key": str(uuid4())}
    assert client.post(path, json=body, headers=owner).status_code == 422

    first = client.post(path, json=body, headers=keyed)
    movements = len(kardex(client, owner, world))
    # The transfer left nothing to move: only the key makes the retry succeed.
    again = client.post(path, json=body, headers=keyed)

    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert len(kardex(client, owner, world)) == movements
    other = {**as_user(OWNER, "user-2"), "Idempotency-Key": keyed["Idempotency-Key"]}
    assert client.post(path, json=body, headers=other).status_code == 409


def test_the_same_receipt_sent_at_once_enters_only_once(client, owner, world, app_engine):
    """A double tap: 5 identical requests at the same time add the goods a single time."""
    user = TokenClaims(user_id="user-1", name="Usuario Ejemplo", permissions=frozenset(OWNER))
    receipt = ReceiptCreate(**documents(world)["/v1/receipts"])
    key = uuid4()

    def send(_: int) -> tuple[int, bool]:
        with Session(app_engine, expire_on_commit=False) as session:
            saved, created = service.create_receipt(session, user, receipt, key)
            return saved.id, created

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(send, range(5)))

    assert len({receipt_id for receipt_id, _ in results}) == 1
    assert [created for _, created in results].count(True) == 1
    assert stock_at(client, owner, world, "store")["physical"] == 12


def test_lists_show_names_even_of_what_is_inactive_now(client, owner, world):
    """People read names, not ids; a supplier deactivated later keeps its name in history."""
    receive(client, owner, world, "warehouse", [("box", 1)])
    for path, body in documents(world).items():
        client.post(path, json=body, headers={**owner, "Idempotency-Key": str(uuid4())})
    client.patch(f"/v1/suppliers/{world['supplier']}", json={"active": False}, headers=owner)

    receipt, transfer, adjustment = (
        client.get(path, headers=owner).json()["items"][0] for path in documents(world)
    )

    assert (receipt["supplier_name"], receipt["location_name"]) == ("Proveedor", "Tienda")
    line = receipt["lines"][0]
    assert (line["product_name"], line["presentation_name"]) == ("Lapicero", "CAJA")
    assert (transfer["from_location_name"], transfer["to_location_name"]) == ("Almacén", "Tienda")
    assert transfer["lines"][0]["sku"] == "P-1"
    assert (adjustment["location_name"], adjustment["lines"][0]["base_unit"]) == (
        "Tienda",
        "UNIDAD",
    )


# ---------- opened boxes ----------


def open_box(client, headers, world, key=None, **change):
    """Tell that a box of the pencil was opened in the store."""
    body = {"presentation_id": world["box"], "location_id": world["store"], **change}
    headers = {**headers, "Idempotency-Key": key or str(uuid4())}
    return client.post("/v1/box-openings", json=body, headers=headers)


def test_opening_a_box_tells_the_owner_and_does_not_move_stock(client, owner, as_user, world):
    """Whoever checks the stock can tell it; who reads the kardex sees who did it."""
    receive(client, owner, world, "store", [("box", 2)])
    before = kardex(client, owner, world), stock_at(client, owner, world, "store")
    seller = as_user(["stock.read"], "user-2")

    assert open_box(client, seller, world, quantity=2).status_code == 201

    assert (kardex(client, owner, world), stock_at(client, owner, world, "store")) == before
    page = client.get("/v1/box-openings", params={"today": True}, headers=owner).json()
    assert page["total"] == 1
    opening = page["items"][0]
    assert (opening["product_name"], opening["presentation_name"]) == ("Lapicero", "CAJA")
    assert (opening["quantity"], opening["location_name"]) == (2, "Tienda")
    assert client.get("/v1/box-openings", headers=seller).status_code == 403
    assert client.post("/v1/box-openings").status_code == 401
    assert open_box(client, as_user(["order.read"]), world).status_code == 403


def test_an_opening_is_recorded_once_and_only_for_a_real_box(client, owner, as_user, world):
    """A retry is the same notice; the base unit, 0 boxes or an unknown place are refused."""
    key = str(uuid4())
    first, again = open_box(client, owner, world, key), open_box(client, owner, world, key)

    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json() == again.json()
    assert open_box(client, as_user(OWNER, "user-2"), world, key).status_code == 409
    for wrong in ({"presentation_id": world["unit"]}, {"quantity": 0}, {"location_id": 999}):
        assert open_box(client, owner, world, **wrong).status_code == 422
    assert client.get("/v1/box-openings", headers=owner).json()["total"] == 1


def test_openings_of_today_use_the_lima_day(client, owner, world, app_engine):
    """An old notice stays in the history but not in the figure of today; nobody edits it."""
    open_box(client, owner, world)
    with app_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO box_openings (presentation_id, location_id, quantity, "
                "idempotency_key, opened_at, user_id, user_name) VALUES "
                "(:box, :store, 1, gen_random_uuid(), now() - interval '2 days', 'u', 'U')"
            ),
            {"box": world["box"], "store": world["store"]},
        )
    totals = [
        client.get("/v1/box-openings", params={"today": day}, headers=owner).json()["total"]
        for day in (True, False)
    ]

    assert totals == [1, 2]
    with app_engine.begin() as connection, pytest.raises(ProgrammingError, match="denied"):
        connection.execute(text("DELETE FROM box_openings"))


# ---------- reading stock ----------


def test_low_stock_is_marked(client, owner, world):
    """Below the minimum of that location, the stock is marked (RF-11)."""
    receive(client, owner, world, "store", [("unit", 10)])
    client.put(
        f"/v1/products/{world['product']}/minimum-stock/{world['store']}",
        json={"quantity": 24},
        headers=owner,
    )

    row = stock_at(client, owner, world, "store")

    assert (row["minimum"], row["below_minimum"]) == (24, True)
    assert stock_at(client, owner, world, "warehouse")["below_minimum"] is False


# ---------- the kardex and the database guarantees ----------


def test_balance_equals_the_sum_of_the_kardex(client, owner, world, app_engine):
    """The balance is a cache of the kardex: summing the movements gives the same number."""
    from core.stock import repository as repo

    receive(client, owner, world, "store", [("box", 2), ("unit", 3)])
    adjustment = request_adjustment(client, owner, world, -4).json()
    client.post(f"/v1/adjustments/{adjustment['id']}/approve", headers=owner)

    with Session(app_engine) as session:
        total = repo.movement_sum(session, world["product"], world["store"])

    assert total == stock_at(client, owner, world, "store")["physical"] == 23


def test_the_kardex_cannot_be_edited_or_deleted(client, owner, world, app_engine):
    """core_app can add movements but never change the history (rule 1, ADR-0009)."""
    receive(client, owner, world, "store", [("unit", 1)])

    for sql in ("UPDATE stock_movements SET quantity = 99", "DELETE FROM stock_movements"):
        with app_engine.begin() as connection, pytest.raises(ProgrammingError, match="denied"):
            connection.execute(text(sql))


def test_the_database_rejects_negative_stock_even_without_the_code(
    app_engine, client, owner, world
):
    """Last line of defence: the CHECK constraints reject a negative balance (rule 11)."""
    receive(client, owner, world, "store", [("unit", 1)])

    with app_engine.begin() as connection, pytest.raises(IntegrityError, match="not_negative"):
        connection.execute(text("UPDATE stock_balances SET physical = -1"))


def test_concurrent_transfers_never_oversell(client, owner, world, app_engine):
    """10 people move 1 unit each at the same time with only 5 available: exactly 5 succeed.

    SELECT ... FOR UPDATE makes them wait for each other (rule 11): no unit is
    moved twice and the stock never goes negative.
    """
    receive(client, owner, world, "warehouse", [("unit", 5)])
    user = TokenClaims(user_id="user-1", name="Usuario Ejemplo", permissions=frozenset(OWNER))
    transfer = TransferCreate(
        from_location_id=world["warehouse"],
        to_location_id=world["store"],
        lines=[ProductQuantityIn(product_id=world["product"], quantity=1)],
    )

    def move_one(_: int) -> bool:
        with Session(app_engine, expire_on_commit=False) as session:
            try:
                service.create_transfer(session, user, transfer, uuid4())
                return True
            except BusinessRuleError:
                return False

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(move_one, range(10)))

    assert results.count(True) == 5
    assert stock_at(client, owner, world, "warehouse")["physical"] == 0
    assert stock_at(client, owner, world, "store")["physical"] == 5
