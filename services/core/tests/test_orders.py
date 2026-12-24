"""Tests for orders: reservations, shortages filled in order, open boxes, payments and
gap-free numbers, also under concurrency (docs/09 "Pedidos y pagos"; docs/03 rules 2-6,
9-12, 17-19). All data is fictitious."""

import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import uuid4

import jwt
import pytest
from almacen_security import TokenClaims
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from core.catalog.public import PresentationInfo
from core.orders import repository as order_repo
from core.orders import service
from core.orders.schemas import OrderCreate, OrderLineIn

SELLER = [
    "customer.manage", "stock.read", "order.read", "order.create", "order.update",
    "order.close_shortage", "order.cancel", "payment.register",
]  # fmt: skip
OWNER = [
    *SELLER, "catalog.manage", "price.edit", "location.manage", "supplier.manage",
    "stock.receive", "stock.transfer", "adjustment.request", "adjustment.approve",
    "report.view", "payment.correct",
]  # fmt: skip


@pytest.fixture
def owner(as_user):
    """The owner: sets up the catalog and can do everything with orders."""
    return as_user(OWNER)


@pytest.fixture
def seller(as_user):
    """A seller with the default profile of docs/06 D2."""
    return as_user(SELLER)


def _prices(client, headers, presentation_id, tiers):
    client.put(
        f"/v1/presentations/{presentation_id}/price-tiers",
        json={"tiers": [{"min_quantity": q, "price": p} for q, p in tiers]},
        headers=headers,
    )


def _product(client, headers, category_id, sku, name, presentations):
    """A product with extra presentations [(name, factor)]; returns {name: presentation id}."""
    product = client.post(
        "/v1/products",
        json={"sku": sku, "name": name, "category_id": category_id, "base_unit": "UNIDAD"},
        headers=headers,
    ).json()
    for presentation, factor in presentations:
        product = client.post(
            f"/v1/products/{product['id']}/presentations",
            json={"name": presentation, "factor": factor},
            headers=headers,
        ).json()
    return product["id"], {p["name"]: p["id"] for p in product["presentations"]}


@pytest.fixture
def world(client, owner):
    """Fictitious catalog: a pencil (unit, dozen, box of 4 dozens) and a notebook that is
    not sold by the unit (pack of 10, box of 50); a store, a warehouse, a customer."""
    category = client.post("/v1/categories", json={"name": "Escritura"}, headers=owner).json()
    pencil, p = _product(
        client, owner, category["id"], "L-1", "Lápiz", [("DOCENA", 12), ("CAJON", 48)]
    )
    _prices(client, owner, p["UNIDAD"], [(1, "1.00"), (24, "0.80")])
    _prices(client, owner, p["DOCENA"], [(1, "30.00")])
    _prices(client, owner, p["CAJON"], [(1, "100.00")])
    notebook, n = _product(
        client, owner, category["id"], "C-1", "Cuaderno", [("PAQUETE", 10), ("CAJA", 50)]
    )
    _prices(client, owner, n["PAQUETE"], [(1, "25.00")])
    _prices(client, owner, n["CAJA"], [(1, "110.00")])
    store = client.post("/v1/locations", json={"name": "Tienda", "type": "STORE"}, headers=owner)
    warehouse = client.post(
        "/v1/locations", json={"name": "Almacén", "type": "WAREHOUSE"}, headers=owner
    )
    supplier = client.post(
        "/v1/suppliers", json={"ruc": "20123456789", "business_name": "Proveedor"}, headers=owner
    )
    customer = client.post("/v1/customers", json={"name": "Cliente Ejemplo"}, headers=owner)
    return {
        "pencil": pencil,
        "notebook": notebook,
        "unit": p["UNIDAD"],
        "dozen": p["DOCENA"],
        "box": p["CAJON"],
        "nb_unit": n["UNIDAD"],
        "pack": n["PAQUETE"],
        "nb_box": n["CAJA"],
        "store": store.json()["id"],
        "warehouse": warehouse.json()["id"],
        "supplier": supplier.json()["id"],
        "customer": customer.json()["id"],
    }


def receive(client, headers, world, lines, location="store"):
    """Register a receipt; lines are (presentation key, quantity)."""
    response = client.post(
        "/v1/receipts",
        json={
            "location_id": world[location],
            "supplier_id": world["supplier"],
            "document_number": "F001-1",
            "lines": [{"presentation_id": world[key], "quantity": q} for key, q in lines],
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201, response.text


def order(client, headers, world, lines, key=None, location="store"):
    """Create an order; lines are (presentation key, quantity). Returns the response."""
    return client.post(
        "/v1/orders",
        json={
            "customer_id": world["customer"],
            "location_id": world[location],
            "delivery_mode": "PICKUP",
            "lines": [{"presentation_id": world[k], "quantity": q} for k, q in lines],
        },
        headers={**headers, "Idempotency-Key": str(key or uuid4())},
    )


def pay(client, headers, order_id, amount, method="CASH", notes=None, key=None):
    """Register a payment. Returns the response."""
    return client.post(
        f"/v1/orders/{order_id}/payments",
        json={"amount": amount, "method": method, "notes": notes},
        headers={**headers, "Idempotency-Key": str(key or uuid4())},
    )


def stock_at(client, headers, world, product="pencil", location="store") -> dict:
    """The stock row of a product in one location."""
    sku = "L-1" if product == "pencil" else "C-1"
    item = client.get("/v1/stock", params={"q": sku}, headers=headers).json()["items"][0]
    return next(row for row in item["locations"] if row["location_id"] == world[location])


def line_of(body: dict, presentation_id: int) -> dict:
    """The line of an order for one presentation."""
    return next(li for li in body["lines"] if li["presentation_id"] == presentation_id)


def assert_reservations_match(app_engine, client, headers, world, product="pencil"):
    """The balance's reserved equals the sum reserved by the order lines (docs/09)."""
    with Session(app_engine) as session:
        by_lines = order_repo.reserved_sum(session, world[product], world["store"])
    assert stock_at(client, headers, world, product)["reserved"] == by_lines


# ---------- permissions ----------


def test_order_endpoints_need_their_permissions(client, as_user, seller, world):
    """No token: 401. A courier cannot create orders, a seller cannot see the shortages
    report, and only the owner can register a negative payment (403)."""
    assert client.get("/v1/orders").status_code == 401
    assert order(client, as_user(["stock.read"]), world, [("unit", 1)]).status_code == 403
    assert client.get("/v1/shortages", headers=seller).status_code == 403
    created = order(client, seller, world, [("unit", 1)]).json()

    refund = pay(client, seller, created["id"], "-1.00", notes="Devolución")

    assert refund.status_code == 403


def test_an_order_needs_the_idempotency_key(client, seller, world):
    """Without the header the request is rejected (422): retries could duplicate it."""
    response = client.post(
        "/v1/orders",
        json={
            "customer_id": world["customer"],
            "location_id": world["store"],
            "delivery_mode": "PICKUP",
            "lines": [{"presentation_id": world["unit"], "quantity": 1}],
        },
        headers=seller,
    )

    assert response.status_code == 422


# ---------- create (UC-16) ----------


def test_order_reserves_what_is_available_and_the_rest_is_to_get(
    client, owner, seller, world, app_engine
):
    """30 units in stock, 3 dozens asked (36): 30 reserved, 6 to get (rule 3)."""
    receive(client, owner, world, [("unit", 30)])

    response = order(client, seller, world, [("dozen", 3)])

    assert response.status_code == 201
    body = response.json()
    line = line_of(body, world["dozen"])
    assert (line["base_quantity"], line["reserved_quantity"], line["shortage"]) == (36, 30, 6)
    assert (body["number"], body["status"], body["total"]) == (1, "PENDING", "90.00")
    assert body["has_shortage"] is True
    row = stock_at(client, owner, world)
    assert (row["physical"], row["reserved"], row["available"]) == (30, 30, 0)
    assert_reservations_match(app_engine, client, owner, world)


def test_price_follows_the_tier_of_the_quantity(client, seller, world):
    """24 units take the tier from 24 (0.80); 10 units, the tier from 1 (rule 6)."""
    big = order(client, seller, world, [("unit", 24)]).json()
    small = order(client, seller, world, [("unit", 10)]).json()

    assert line_of(big, world["unit"])["unit_price"] == "0.80"
    assert big["total"] == "19.20"
    assert small["total"] == "10.00"


def test_a_presentation_without_price_from_one_cannot_be_sold(client, seller, world):
    """The notebook's unit has no price: the order is rejected (422) and nothing is saved."""
    response = order(client, seller, world, [("nb_unit", 5)])

    assert response.status_code == 422
    assert client.get("/v1/orders", headers=seller).json()["total"] == 0


def test_the_same_idempotency_key_returns_the_same_order(client, seller, private_key, world):
    """A retry after a lost answer gets the same order (200), never a copy (UC-16 4b).
    Another user with that key gets 409 (decision 4)."""
    key = uuid4()
    now = int(time.time())
    claims = {
        "sub": "user-2", "name": "Otro Vendedor", "perms": SELLER, "iss": "auth",
        "aud": "almacen", "iat": now, "exp": now + 900,
    }  # fmt: skip
    stranger = {"Authorization": f"Bearer {jwt.encode(claims, private_key, algorithm='RS256')}"}

    first = order(client, seller, world, [("unit", 2)], key=key)
    retry = order(client, seller, world, [("unit", 2)], key=key)
    other = order(client, stranger, world, [("unit", 2)], key=key)

    assert (first.status_code, retry.status_code) == (201, 200)
    assert retry.json()["id"] == first.json()["id"]
    assert client.get("/v1/orders", headers=seller).json()["total"] == 1
    assert other.status_code == 409


def test_numbers_have_no_gaps_when_an_order_fails(client, owner, seller, world):
    """A failed order does not use a number (rule 12): 1, (fails), 2."""
    first = order(client, seller, world, [("unit", 1)])
    client.patch(f"/v1/customers/{world['customer']}", json={"active": False}, headers=owner)
    failed = order(client, seller, world, [("unit", 1)])
    client.patch(f"/v1/customers/{world['customer']}", json={"active": True}, headers=owner)
    second = order(client, seller, world, [("unit", 1)])

    assert failed.status_code == 422
    assert (first.json()["number"], second.json()["number"]) == (1, 2)


# ---------- stock comes in or goes down (RF-42, decision 2 of the stock) ----------


def test_incoming_stock_goes_to_the_oldest_order_first(client, owner, seller, world, app_engine):
    """Two orders of 10 with no stock; 15 arrive: the first gets 10, the second 5 (rule 4)."""
    first = order(client, seller, world, [("unit", 10)]).json()
    second = order(client, seller, world, [("unit", 10)]).json()

    receive(client, owner, world, [("unit", 15)])

    first = client.get(f"/v1/orders/{first['id']}", headers=seller).json()
    second = client.get(f"/v1/orders/{second['id']}", headers=seller).json()
    assert line_of(first, world["unit"])["reserved_quantity"] == 10
    assert line_of(second, world["unit"])["reserved_quantity"] == 5
    assert stock_at(client, owner, world)["available"] == 0
    assert_reservations_match(app_engine, client, owner, world)


def test_a_transfer_in_also_fills_shortages(client, owner, seller, world):
    """Stock that arrives from another location is reserved for the waiting order."""
    created = order(client, seller, world, [("unit", 4)]).json()
    receive(client, owner, world, [("unit", 10)], location="warehouse")

    client.post(
        "/v1/transfers",
        json={
            "from_location_id": world["warehouse"],
            "to_location_id": world["store"],
            "lines": [{"product_id": world["pencil"], "quantity": 6}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    )

    body = client.get(f"/v1/orders/{created['id']}", headers=seller).json()
    assert line_of(body, world["unit"])["reserved_quantity"] == 4
    assert stock_at(client, owner, world)["available"] == 2


def test_a_loss_below_reserved_takes_from_the_newest_order(
    client, owner, seller, world, app_engine
):
    """20 units reserved by two orders of 10; a loss of 5 is approved: the NEWEST order
    loses 5 and they go back to "to get" (decision 2 of the stock)."""
    receive(client, owner, world, [("unit", 20)])
    first = order(client, seller, world, [("unit", 10)]).json()
    second = order(client, seller, world, [("unit", 10)]).json()
    adjustment = client.post(
        "/v1/adjustments",
        json={
            "location_id": world["store"],
            "reason": "LOSS",
            "lines": [{"product_id": world["pencil"], "quantity": -5}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    ).json()

    approved = client.post(f"/v1/adjustments/{adjustment['id']}/approve", headers=owner)

    assert approved.status_code == 200
    first = client.get(f"/v1/orders/{first['id']}", headers=seller).json()
    second = client.get(f"/v1/orders/{second['id']}", headers=seller).json()
    assert line_of(first, world["unit"])["reserved_quantity"] == 10
    assert (line_of(second, world["unit"])["reserved_quantity"], second["has_shortage"]) == (
        5,
        True,
    )
    assert_reservations_match(app_engine, client, owner, world)


# ---------- modify, close shortages, cancel (UC-17, UC-18) ----------


def test_lowering_a_line_gives_its_units_to_the_waiting_order(client, owner, seller, world):
    """Order A holds 10 and B waits for 5; A goes down to 4: B gets 5, 1 stays available."""
    receive(client, owner, world, [("unit", 10)])
    first = order(client, seller, world, [("unit", 10)]).json()
    second = order(client, seller, world, [("unit", 5)]).json()
    line_id = line_of(first, world["unit"])["id"]

    changed = client.patch(
        f"/v1/orders/{first['id']}/lines/{line_id}", json={"quantity": 4}, headers=seller
    )

    assert changed.status_code == 200
    assert line_of(changed.json(), world["unit"])["reserved_quantity"] == 4
    second = client.get(f"/v1/orders/{second['id']}", headers=seller).json()
    assert line_of(second, world["unit"])["reserved_quantity"] == 5
    assert stock_at(client, owner, world)["available"] == 1


def test_adding_a_line_reserves_and_reprices(client, owner, seller, world):
    """A new line reserves what is available; raising its quantity takes the new tier."""
    receive(client, owner, world, [("unit", 30)])
    created = order(client, seller, world, [("dozen", 1)]).json()

    added = client.post(
        f"/v1/orders/{created['id']}/lines",
        json={"presentation_id": world["unit"], "quantity": 10},
        headers=seller,
    ).json()
    line_id = line_of(added, world["unit"])["id"]
    raised = client.patch(
        f"/v1/orders/{created['id']}/lines/{line_id}", json={"quantity": 24}, headers=seller
    ).json()

    unit_line = line_of(raised, world["unit"])
    assert (unit_line["unit_price"], unit_line["reserved_quantity"]) == ("0.80", 18)
    assert unit_line["shortage"] == 6


def test_open_box_charges_the_smaller_presentation(client, owner, seller, world, app_engine):
    """1 box (4 dozens) asked, only 2 dozens in stock; the customer does not wait:
    the box is closed and 2 dozens are charged at the dozen price (decision 2 of orders)."""
    receive(client, owner, world, [("dozen", 2)])
    created = order(client, seller, world, [("box", 1)]).json()
    assert line_of(created, world["box"])["reserved_quantity"] == 24

    closed = client.post(
        f"/v1/orders/{created['id']}/close-shortages", json={}, headers=seller
    ).json()

    box, dozens = line_of(closed, world["box"]), line_of(closed, world["dozen"])
    assert (box["cancelled_quantity"], box["reserved_quantity"]) == (48, 0)
    assert (dozens["quantity"], dozens["reserved_quantity"], dozens["unit_price"]) == (
        2,
        24,
        "30.00",
    )
    assert (closed["total"], closed["has_shortage"]) == ("60.00", False)
    assert stock_at(client, owner, world)["reserved"] == 24
    assert_reservations_match(app_engine, client, owner, world)


def test_closing_shortages_uses_the_prices_agreed_in_the_order(client, owner, seller, world):
    """30 units at the tier of 24 (0.80); only 10 arrive and the owner raised the prices
    meanwhile. Closing charges the 10 with the order's own tiers (1.00), not today's
    (docs/03 rule 6: prices are frozen in the order)."""
    receive(client, owner, world, [("unit", 10)])
    created = order(client, seller, world, [("unit", 30)]).json()
    assert line_of(created, world["unit"])["unit_price"] == "0.80"
    _prices(client, owner, world["unit"], [(1, "2.00"), (24, "1.50")])

    closed = client.post(
        f"/v1/orders/{created['id']}/close-shortages", json={}, headers=seller
    ).json()

    line = line_of(closed, world["unit"])
    assert (line["unit_price"], line["amount"], closed["total"]) == ("1.00", "10.00", "10.00")


def test_a_presentation_no_longer_sold_can_only_go_down(client, owner, seller, world):
    """The dozen is deactivated after the order: its line can go down (frozen price),
    never up (422)."""
    receive(client, owner, world, [("dozen", 3)])
    created = order(client, seller, world, [("dozen", 3)]).json()
    line_id = line_of(created, world["dozen"])["id"]
    client.patch(f"/v1/presentations/{world['dozen']}", json={"active": False}, headers=owner)
    url = f"/v1/orders/{created['id']}/lines/{line_id}"

    lower = client.patch(url, json={"quantity": 2}, headers=seller)
    higher = client.patch(url, json={"quantity": 3}, headers=seller)

    assert lower.status_code == 200
    line = line_of(lower.json(), world["dozen"])
    assert (line["quantity"], line["unit_price"], line["reserved_quantity"]) == (2, "30.00", 24)
    assert higher.status_code == 422


def test_absurd_quantities_are_refused_not_a_server_error(client, owner, seller, world):
    """quantity x factor beyond 10 million units in one line is a typo: 422, never 500
    (the database column would overflow)."""
    pallet = client.post(
        f"/v1/products/{world['pencil']}/presentations",
        json={"name": "CONTENEDOR", "factor": 100_000},
        headers=owner,
    ).json()
    pallet_id = next(p["id"] for p in pallet["presentations"] if p["factor"] == 100_000)
    _prices(client, owner, pallet_id, [(1, "50000.00")])
    world = {**world, "pallet": pallet_id}

    too_many = order(client, seller, world, [("pallet", 101)])
    received = client.post(
        "/v1/receipts",
        json={
            "location_id": world["store"],
            "supplier_id": world["supplier"],
            "document_number": "F001-9",
            "lines": [{"presentation_id": pallet_id, "quantity": 101}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    )

    assert too_many.status_code == 422
    assert received.status_code == 422


def test_open_box_does_not_sell_loose_what_fits_no_presentation(client, owner, seller, world):
    """23 notebooks for a box of 50; the notebook is not sold by the unit: 2 packs are
    charged and the 3 loose ones go back to the stock."""
    receive(client, owner, world, [("pack", 2)])
    receive(client, owner, world, [("pack", 1)])
    client.post(
        "/v1/adjustments",
        json={
            "location_id": world["store"],
            "reason": "COUNT",
            "lines": [{"product_id": world["notebook"], "quantity": -7}],
        },
        headers={**owner, "Idempotency-Key": str(uuid4())},
    )
    adjustments = client.get("/v1/adjustments", headers=owner).json()["items"]
    client.post(f"/v1/adjustments/{adjustments[0]['id']}/approve", headers=owner)
    created = order(client, seller, world, [("nb_box", 1)]).json()
    assert line_of(created, world["nb_box"])["reserved_quantity"] == 23

    closed = client.post(
        f"/v1/orders/{created['id']}/close-shortages", json={}, headers=seller
    ).json()

    packs = line_of(closed, world["pack"])
    assert (packs["quantity"], packs["reserved_quantity"], closed["total"]) == (2, 20, "50.00")
    row = stock_at(client, owner, world, product="notebook")
    assert (row["reserved"], row["available"]) == (20, 3)


def test_cancelling_releases_the_reservation_to_the_waiting_order(client, owner, seller, world):
    """A cancels its 10; B was waiting for 6 and gets them. A cancelled order cannot change
    or take payments (409)."""
    receive(client, owner, world, [("unit", 10)])
    first = order(client, seller, world, [("unit", 10)]).json()
    second = order(client, seller, world, [("unit", 6)]).json()

    cancelled = client.post(f"/v1/orders/{first['id']}/cancel", headers=seller)

    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["total"] == "0.00"
    second = client.get(f"/v1/orders/{second['id']}", headers=seller).json()
    assert line_of(second, world["unit"])["reserved_quantity"] == 6
    again = client.post(f"/v1/orders/{first['id']}/cancel", headers=seller)
    payment = pay(client, seller, first["id"], "5")
    assert (again.status_code, payment.status_code) == (409, 409)


# ---------- payments (UC-20) ----------


def test_payment_status_and_balance_in_favor(client, owner, seller, world):
    """An advance makes it PARTIAL, the rest PAID; after closing a shortage the customer has
    money in favor, which the owner returns with a negative payment (decision 5)."""
    receive(client, owner, world, [("unit", 6)])
    created = order(client, seller, world, [("unit", 10)]).json()
    url = f"/v1/orders/{created['id']}"

    pay(client, seller, created["id"], "4.00", method="YAPE")
    assert client.get(url, headers=seller).json()["payment_status"] == "PARTIAL"
    pay(client, seller, created["id"], "6.00")
    assert client.get(url, headers=seller).json()["payment_status"] == "PAID"

    closed = client.post(f"{url}/close-shortages", json={}, headers=seller).json()
    assert (closed["total"], closed["balance_in_favor"]) == ("6.00", "4.00")
    no_note = pay(client, owner, created["id"], "-4.00")
    refund = pay(client, owner, created["id"], "-4.00", notes="Devolución del faltante")

    assert (no_note.status_code, refund.status_code) == (422, 201)
    final = client.get(url, headers=seller).json()
    assert (final["paid"], final["balance_in_favor"], final["payment_status"]) == (
        "6.00",
        "0.00",
        "PAID",
    )


def test_payments_cannot_be_edited_or_deleted(client, seller, world, app_engine):
    """core_app can add payments but never change them (decision 5)."""
    created = order(client, seller, world, [("unit", 1)]).json()
    pay(client, seller, created["id"], "1")

    for sql in ("UPDATE payments SET amount = 99", "DELETE FROM payments"):
        with app_engine.begin() as connection, pytest.raises(ProgrammingError, match="denied"):
            connection.execute(text(sql))


def test_a_repeated_payment_is_saved_once(client, seller, world):
    """The retry of a payment returns the same one (200); the same key with another amount
    is refused (409) instead of being lost. Without the key: 422 (DT-9)."""
    created = order(client, seller, world, [("unit", 10)]).json()
    key = uuid4()

    first = pay(client, seller, created["id"], "4.00", key=key)
    retry = pay(client, seller, created["id"], "4.00", key=key)
    other = pay(client, seller, created["id"], "5.00", key=key)
    without = client.post(
        f"/v1/orders/{created['id']}/payments",
        json={"amount": "1", "method": "CASH"},
        headers=seller,
    )

    assert (first.status_code, retry.status_code, other.status_code) == (201, 200, 409)
    assert retry.json()["id"] == first.json()["id"]
    assert without.status_code == 422
    assert client.get(f"/v1/orders/{created['id']}", headers=seller).json()["paid"] == "4.00"


# ---------- shortages (UC-30) ----------


def test_shortages_list_what_orders_wait_for(client, owner, seller, world):
    """Two orders wait for 7 pencils in total; the report adds them up."""
    receive(client, owner, world, [("unit", 3)])
    order(client, seller, world, [("unit", 5)])
    order(client, seller, world, [("unit", 5)])

    rows = client.get("/v1/shortages", params={"location_id": world["store"]}, headers=owner)

    assert [(r["sku"], r["units"], r["orders"]) for r in rows.json()] == [("L-1", 7, 2)]


# ---------- concurrency and pure rules ----------


def test_concurrent_orders_never_reserve_twice(client, owner, world, app_engine):
    """10 orders of 1 unit at the same time with 5 available: exactly 5 units reserved, the
    other 5 orders wait, and the numbers are 1 to 10 without gaps (rules 11, 12)."""
    receive(client, owner, world, [("unit", 5)])
    user = TokenClaims(user_id="user-1", name="Usuario Ejemplo", permissions=frozenset(SELLER))
    data = OrderCreate(
        customer_id=world["customer"],
        location_id=world["store"],
        delivery_mode="PICKUP",
        lines=[OrderLineIn(presentation_id=world["unit"], quantity=1)],
    )

    def create(_: int) -> tuple[int, int]:
        with Session(app_engine, expire_on_commit=False) as session:
            created, _ = service.create_order(session, user, data, uuid4())
            return created.number, created.lines[0].reserved_quantity

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(create, range(10)))

    assert sorted(number for number, _ in results) == list(range(1, 11))
    assert sum(reserved for _, reserved in results) == 5
    row = stock_at(client, owner, world)
    assert (row["reserved"], row["available"]) == (5, 0)
    assert_reservations_match(app_engine, client, owner, world)


def test_split_in_presentations_uses_the_largest_first():
    """30 units with DOCENA (12) and UNIDAD (1) = 2 DOCENA + 6 UNIDAD; without a unit price,
    the 6 are left over (they are not sold loose)."""
    dozen = PresentationInfo(2, 1, "DOCENA", 12, True, True, ((1, Decimal("30")),))
    unit = PresentationInfo(1, 1, "UNIDAD", 1, True, True, ((1, Decimal("1")),))
    unpriced = PresentationInfo(1, 1, "UNIDAD", 1, True, True, ())

    pieces, left = service.split_in_presentations(30, [unit, dozen])
    assert ([(p.name, n) for p, n in pieces], left) == ([("DOCENA", 2), ("UNIDAD", 6)], 0)

    pieces, left = service.split_in_presentations(30, [unpriced, dozen])
    assert ([(p.name, n) for p, n in pieces], left) == ([("DOCENA", 2)], 6)


# ---------- sale note (UC-19) ----------


@pytest.fixture
def business(tmp_path):
    """Fictitious business data, with a small logo file, instead of the BUSINESS_* variables."""
    from PIL import Image

    from core.config import BusinessSettings, get_business_settings
    from core.main import app

    logo = tmp_path / "logo.png"
    Image.new("RGB", (40, 20), "navy").save(logo)
    settings = BusinessSettings(
        name="Librería Ejemplo", ruc="20000000001", address="Av. Ejemplo 123", logo_path=logo
    )
    app.dependency_overrides[get_business_settings] = lambda: settings
    return settings


def pdf_text(content: bytes) -> str:
    """All the text of a PDF, to check what it says."""
    from io import BytesIO

    from pypdf import PdfReader

    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)


def test_sale_note_shows_the_current_quantities(client, owner, seller, world, business):
    """After an open box, the note charges 2 dozens and no longer lists the box (rule 19).
    It is a PDF with the order's number, never cached (it holds personal data)."""
    receive(client, owner, world, [("dozen", 2)])
    created = order(client, seller, world, [("box", 1)]).json()
    client.post(f"/v1/orders/{created['id']}/close-shortages", json={}, headers=seller)

    response = client.get(f"/v1/orders/{created['id']}/sale-note.pdf", headers=seller)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"
    assert 'filename="nota-de-venta-000001.pdf"' in response.headers["content-disposition"]
    text = pdf_text(response.content)
    for expected in (
        "Librería Ejemplo",
        "RUC 20000000001",
        "NOTA DE VENTA N.º 000001",
        "Cliente Ejemplo",
        "Lápiz (DOCENA)",
        "S/ 60.00",
        "no es un comprobante de pago",
    ):
        assert expected in text
    assert "CAJON" not in text


def test_sale_note_needs_order_read(client, as_user, seller, world, business):
    """No token: 401; without order.read (a courier): 403; an order that does not exist: 404."""
    created = order(client, seller, world, [("unit", 1)]).json()
    url = f"/v1/orders/{created['id']}/sale-note.pdf"

    assert client.get(url).status_code == 401
    assert client.get(url, headers=as_user(["payment.register"])).status_code == 403
    assert client.get("/v1/orders/999/sale-note.pdf", headers=seller).status_code == 404


def test_sale_note_survives_characters_the_font_cannot_print(
    client, owner, seller, world, business
):
    """A customer name with an emoji does not break the PDF: the character becomes "?".
    The order also has notes and units still to get, which add text at the end."""
    customer = client.post("/v1/customers", json={"name": "Ana 😀 Pérez"}, headers=owner).json()
    response = client.post(
        "/v1/orders",
        json={
            "customer_id": customer["id"],
            "location_id": world["store"],
            "delivery_mode": "OWN_DELIVERY",
            "notes": "Entregar por la tarde",
            "lines": [{"presentation_id": world["unit"], "quantity": 3}],
        },
        headers={**seller, "Idempotency-Key": str(uuid4())},
    ).json()

    note = client.get(f"/v1/orders/{response['id']}/sale-note.pdf", headers=seller)

    assert note.status_code == 200
    text = pdf_text(note.content)
    assert "Ana ? Pérez" in text
    assert "productos por conseguir" in text
    assert "Observaciones: Entregar por la tarde" in text
