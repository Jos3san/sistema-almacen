"""Tests for dispatches: what leaves, who delivers it and what comes back (docs/09
"Despachos"; docs/03 rules 4, 7, 8, 11, 12, 17, 18). All data is fictitious."""

# ruff: noqa: F401, F811 - "world" is a fixture imported from test_orders
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_orders import (
    OWNER,
    SELLER,
    assert_reservations_match,
    line_of,
    pay,
    receive,
    stock_at,
    world,
)

WAREHOUSE = ["stock.read", "dispatch.prepare", "dispatch.create"]
COURIER = ["stock.read", "payment.register", "dispatch.deliver"]
JUAN = {"id": "courier-1", "name": "Repartidor Uno"}
ROSA = {"id": "courier-2", "name": "Repartidor Dos"}


@pytest.fixture
def owner(as_user):
    """The owner, with the dispatch permissions too."""
    return as_user([*OWNER, *WAREHOUSE, *COURIER, "kardex.read"], "owner-1")


@pytest.fixture
def seller(as_user):
    """A seller with the default profile."""
    return as_user(SELLER, "seller-1")


@pytest.fixture
def warehouse(as_user):
    """Whoever prepares and dispatches; cannot read orders or close shortages."""
    return as_user(WAREHOUSE, "warehouse-1")


@pytest.fixture
def juan(as_user):
    """A courier with the default profile."""
    return as_user(COURIER, JUAN["id"])


@pytest.fixture
def rosa(as_user):
    """Another courier."""
    return as_user(COURIER, ROSA["id"])


def new_order(client, headers, world, lines, mode="OWN_DELIVERY") -> dict:
    """An order to deliver; lines are (presentation key, quantity)."""
    response = client.post(
        "/v1/orders",
        json={
            "customer_id": world["customer"],
            "location_id": world["store"],
            "delivery_mode": mode,
            "lines": [{"presentation_id": world[k], "quantity": q} for k, q in lines],
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201, response.text
    return response.json()


def send(client, headers, order_id, key=None, **body):
    """Dispatch an order, with Juan as courier unless the test says otherwise."""
    return client.post(
        f"/v1/orders/{order_id}/dispatches",
        json={"courier": JUAN, **body},
        headers={**headers, "Idempotency-Key": str(key or uuid4())},
    )


def leave(client, headers, dispatch_id):
    """The courier leaves."""
    return client.post(f"/v1/dispatches/{dispatch_id}/on-the-way", headers=headers)


def hand_over(client, headers, dispatch, rejected=0):
    """Deliver a dispatch, with units rejected from its first line."""
    body = [{"line_id": dispatch["lines"][0]["id"], "units": rejected}] if rejected else []
    return client.post(
        f"/v1/dispatches/{dispatch['id']}/deliver", json={"rejected": body}, headers=headers
    )


def get_order(client, headers, order_id) -> dict:
    """The order as it is now."""
    return client.get(f"/v1/orders/{order_id}", headers=headers).json()


# ---------- permissions and scope ----------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/ready-orders"),
        ("POST", "/v1/orders/1/prepare"),
        ("POST", "/v1/orders/1/dispatches"),
        ("GET", "/v1/dispatches"),
        ("GET", "/v1/dispatches/1"),
        ("PATCH", "/v1/dispatches/1"),
        ("POST", "/v1/dispatches/1/on-the-way"),
        ("POST", "/v1/dispatches/1/deliver"),
    ],
)
def test_every_endpoint_needs_its_permission(client, seller, method, path):
    """No token: 401. A seller, who does not dispatch: 403."""
    headers = {**seller, "Idempotency-Key": str(uuid4())}

    assert client.request(method, path, json={}).status_code == 401
    assert client.request(method, path, json={}, headers=headers).status_code == 403


def test_a_courier_only_reaches_what_they_deliver(
    client,
    owner,
    seller,
    warehouse,
    juan,
    rosa,
    world,
):
    """Rosa does not see or touch Juan's dispatch, nor the payments of that order (404).
    Juan sees the customer and what is left to collect, and registers the payment."""
    receive(client, owner, world, [("unit", 10)])
    order = new_order(client, seller, world, [("unit", 10)])
    dispatch = send(client, warehouse, order["id"]).json()
    url = f"/v1/dispatches/{dispatch['id']}"

    assert client.get("/v1/dispatches", headers=rosa).json()["total"] == 0
    assert client.get(url, headers=rosa).status_code == 404
    assert leave(client, rosa, dispatch["id"]).status_code == 404
    assert hand_over(client, rosa, dispatch).status_code == 404
    assert pay(client, rosa, order["id"], "1").status_code == 404
    assert client.get(f"/v1/orders/{order['id']}/payments", headers=rosa).status_code == 404

    mine = client.get("/v1/dispatches", headers=juan).json()["items"]
    assert [(d["customer_name"], d["balance_due"]) for d in mine] == [("Cliente Ejemplo", "10.00")]
    assert pay(client, juan, order["id"], "10.00").status_code == 201
    assert client.get(url, headers=juan).json()["balance_due"] == "0.00"


# ---------- tray (UC-21) ----------


def test_the_tray_shows_what_can_leave_oldest_first(
    client,
    owner,
    seller,
    warehouse,
    world,
):
    """Orders with something reserved, without prices; what waits for stock is not there."""
    receive(client, owner, world, [("unit", 30)])
    first = new_order(client, seller, world, [("dozen", 2)])
    second = new_order(client, seller, world, [("dozen", 1)])  # 6 of 12 reserved
    new_order(client, seller, world, [("unit", 5)])  # nothing reserved

    tray = client.get("/v1/ready-orders", headers=warehouse).json()

    assert [o["id"] for o in tray["items"]] == [first["id"], second["id"]]
    assert [o["lines"][0]["ready"] for o in tray["items"]] == [2, 0]
    assert "unit_price" not in tray["items"][0]["lines"][0]


def test_preparing_marks_the_order_and_survives_a_change(
    client,
    owner,
    seller,
    warehouse,
    world,
):
    """PENDING -> PREPARING; changing a line does not undo it."""
    receive(client, owner, world, [("unit", 10)])
    order = new_order(client, seller, world, [("unit", 10)])

    prepared = client.post(f"/v1/orders/{order['id']}/prepare", headers=warehouse)
    changed = client.patch(
        f"/v1/orders/{order['id']}/lines/{order['lines'][0]['id']}",
        json={"quantity": 8},
        headers=seller,
    )

    assert prepared.json()["status"] == "PREPARING"
    assert changed.json()["status"] == "PREPARING"


# ---------- dispatch (UC-22) ----------


def test_dispatching_takes_physical_and_reserved_and_writes_the_kardex(
    client,
    owner,
    seller,
    warehouse,
    world,
    app_engine,
):
    """10 of 15 leave for one order; the other order keeps its reservation (rule 7)."""
    receive(client, owner, world, [("unit", 15)])
    order = new_order(client, seller, world, [("unit", 10)])
    other = new_order(client, seller, world, [("unit", 5)])

    response = send(client, warehouse, order["id"])

    assert response.status_code == 201, response.text
    assert (response.json()["number"], response.json()["status"]) == (1, "DISPATCHED")
    row = stock_at(client, owner, world)
    assert (row["physical"], row["reserved"], row["available"]) == (5, 5, 0)
    now = get_order(client, seller, order["id"])
    assert (now["status"], now["lines"][0]["dispatched_quantity"]) == ("DISPATCHED", 10)
    assert get_order(client, seller, other["id"])["lines"][0]["reserved_quantity"] == 5
    kardex = client.get(
        "/v1/kardex",
        params={"product_id": world["pencil"], "location_id": world["store"]},
        headers=owner,
    ).json()["items"][0]
    assert (kardex["type"], kardex["quantity"], kardex["balance_after"]) == ("DISPATCH", -10, 5)
    assert_reservations_match(app_engine, client, owner, world)


def test_a_partial_dispatch_leaves_the_rest_reserved(
    client,
    owner,
    seller,
    warehouse,
    world,
):
    """4 of 10 leave, then the other 6: the order is PARTIALLY_DISPATCHED in between."""
    receive(client, owner, world, [("unit", 10)])
    order = new_order(client, seller, world, [("unit", 10)])
    line = {"order_line_id": order["lines"][0]["id"]}

    too_many = send(client, warehouse, order["id"], lines=[{**line, "quantity": 11}])
    assert too_many.status_code == 422
    assert send(client, warehouse, order["id"], lines=[{**line, "quantity": 4}]).status_code == 201
    assert get_order(client, seller, order["id"])["status"] == "PARTIALLY_DISPATCHED"
    second = send(client, warehouse, order["id"])

    # The refused dispatch did not use a number (rule 12).
    assert (second.json()["number"], second.json()["lines"][0]["quantity"]) == (2, 6)
    assert get_order(client, seller, order["id"])["status"] == "DISPATCHED"


def test_only_whole_presentations_leave(client, owner, seller, warehouse, world):
    """A box of 48 with 24 reserved cannot leave as half a box at the price of the box."""
    receive(client, owner, world, [("unit", 24)])
    order = new_order(client, seller, world, [("box", 1)])

    assert send(client, warehouse, order["id"]).status_code == 422
    assert stock_at(client, owner, world)["physical"] == 24


def test_closing_the_rest_opens_the_box_and_sends_it(
    client,
    owner,
    seller,
    warehouse,
    world,
    app_engine,
):
    """The customer does not wait: the 24 units leave as 2 dozens at 30.00 (rule 17). It
    needs order.close_shortage, which the warehouse does not have (H-10)."""
    receive(client, owner, world, [("unit", 24)])
    order = new_order(client, seller, world, [("box", 1)])

    assert send(client, warehouse, order["id"], close_rest=True).status_code == 403
    response = send(client, owner, order["id"], close_rest=True)

    assert response.status_code == 201, response.text
    sent = [(li["presentation_name"], li["quantity"]) for li in response.json()["lines"]]
    assert sent == [("DOCENA", 24)]
    now = get_order(client, seller, order["id"])
    assert (now["status"], now["total"]) == ("DISPATCHED", "60.00")
    assert_reservations_match(app_engine, client, owner, world)


def test_a_pickup_is_delivered_at_once_and_has_no_courier(
    client,
    owner,
    seller,
    warehouse,
    world,
):
    """At the counter the customer takes it now (UC-22 4a)."""
    receive(client, owner, world, [("unit", 5)])
    order = new_order(client, seller, world, [("unit", 5)], mode="PICKUP")

    assert send(client, warehouse, order["id"]).status_code == 422  # with a courier
    response = send(client, warehouse, order["id"], courier=None)

    assert (response.status_code, response.json()["status"]) == (201, "DELIVERED")
    assert get_order(client, seller, order["id"])["status"] == "DELIVERED"


@pytest.mark.parametrize("mode", ["OWN_DELIVERY", "AGENCY"])
def test_a_delivery_needs_a_courier(client, owner, seller, warehouse, world, mode):
    """Also to the agency: somebody takes the order there (decided on 23/12)."""
    receive(client, owner, world, [("unit", 5)])
    order = new_order(client, seller, world, [("unit", 5)], mode=mode)

    assert send(client, warehouse, order["id"], courier=None).status_code == 422
    assert send(client, warehouse, order["id"]).status_code == 201


def test_a_double_tap_dispatches_once(client, owner, seller, warehouse, world):
    """The same Idempotency-Key returns the same dispatch (200), also for a pickup, whose
    order is already closed; for another order it is refused (409)."""
    receive(client, owner, world, [("unit", 20)])
    order = new_order(client, seller, world, [("unit", 5)], mode="PICKUP")
    other = new_order(client, seller, world, [("unit", 5)], mode="PICKUP")
    key = uuid4()

    first = send(client, warehouse, order["id"], key=key, courier=None)
    retry = send(client, warehouse, order["id"], key=key, courier=None)
    wrong = send(client, warehouse, other["id"], key=key, courier=None)

    assert (first.status_code, retry.status_code, wrong.status_code) == (201, 200, 409)
    assert retry.json()["id"] == first.json()["id"]
    assert stock_at(client, owner, world)["physical"] == 15


def test_simultaneous_retries_dispatch_once(client, owner, seller, warehouse, world):
    """Four identical requests at the same time: one dispatch, the stock goes down once."""
    receive(client, owner, world, [("unit", 20)])
    order = new_order(client, seller, world, [("unit", 5)])
    key = uuid4()

    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda _: send(client, warehouse, order["id"], key=key), range(4)))

    assert sorted(a.status_code for a in answers) == [200, 200, 200, 201]
    assert len({a.json()["id"] for a in answers}) == 1
    assert stock_at(client, owner, world)["physical"] == 15


def test_dispatches_and_orders_at_once_keep_the_stock_exact(
    client,
    owner,
    seller,
    warehouse,
    world,
    app_engine,
):
    """Dispatching while new orders and receipts arrive: no deadlock, exact balance."""
    receive(client, owner, world, [("unit", 40)])
    orders = [new_order(client, seller, world, [("unit", 5)]) for _ in range(8)]

    def work(i):
        if i % 2:
            return send(client, warehouse, orders[i // 2]["id"]).status_code
        new_order(client, seller, world, [("unit", 1)])
        receive(client, owner, world, [("unit", 1)])
        return 201

    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(work, range(16))) == {201}

    row = stock_at(client, owner, world)
    assert (row["physical"], row["reserved"], row["available"]) == (8, 8, 0)
    assert_reservations_match(app_engine, client, owner, world)


# ---------- receipt and courier ----------


def test_the_receipt_is_completed_later_and_the_courier_changes_before_leaving(
    client,
    owner,
    seller,
    warehouse,
    juan,
    rosa,
    world,
):
    """UC-22 2b. Once it left, the courier is fixed (409) but the receipt is not."""
    receive(client, owner, world, [("unit", 5)])
    order = new_order(client, seller, world, [("unit", 5)])
    dispatch = send(client, warehouse, order["id"]).json()
    url = f"/v1/dispatches/{dispatch['id']}"

    moved = client.patch(url, json={"courier": ROSA}, headers=warehouse).json()
    assert moved["courier_name"] == ROSA["name"]
    assert leave(client, juan, dispatch["id"]).status_code == 404
    assert leave(client, rosa, dispatch["id"]).status_code == 200
    assert client.patch(url, json={"courier": JUAN}, headers=warehouse).status_code == 409
    receipt = {"type": "BOLETA", "number": "B001-15"}
    done = client.patch(url, json={"receipt": receipt}, headers=warehouse).json()

    assert (done["receipt_type"], done["receipt_number"]) == ("BOLETA", "B001-15")


# ---------- on the way, delivery and rejection (UC-24, UC-25) ----------


def test_the_order_follows_its_dispatch_until_delivered(
    client,
    owner,
    seller,
    warehouse,
    juan,
    world,
):
    """DISPATCHED -> ON_THE_WAY -> DELIVERED. It cannot skip a step or be repeated (409),
    and a delivered order does not change."""
    receive(client, owner, world, [("unit", 5)])
    order = new_order(client, seller, world, [("unit", 5)])
    dispatch = send(client, warehouse, order["id"]).json()

    assert hand_over(client, juan, dispatch).status_code == 409
    assert leave(client, juan, dispatch["id"]).json()["status"] == "ON_THE_WAY"
    assert leave(client, juan, dispatch["id"]).status_code == 200  # a retry changes nothing
    assert get_order(client, seller, order["id"])["status"] == "ON_THE_WAY"
    assert hand_over(client, juan, dispatch).json()["status"] == "DELIVERED"
    assert hand_over(client, juan, dispatch).status_code == 409

    assert get_order(client, seller, order["id"])["status"] == "DELIVERED"
    assert client.post(f"/v1/orders/{order['id']}/cancel", headers=seller).status_code == 409


def test_a_rejection_returns_to_the_stock_and_keeps_the_agreed_price(
    client,
    owner,
    seller,
    warehouse,
    juan,
    world,
    app_engine,
):
    """2 dozens, the customer keeps 1: 30.00 is charged and 12 units come back (rule 8)."""
    receive(client, owner, world, [("dozen", 2)])
    order = new_order(client, seller, world, [("dozen", 2)])
    dispatch = send(client, warehouse, order["id"]).json()
    leave(client, juan, dispatch["id"])

    assert hand_over(client, juan, dispatch, rejected=25).status_code == 422
    delivered = hand_over(client, juan, dispatch, rejected=12)

    assert delivered.json()["lines"][0]["rejected_quantity"] == 12
    assert delivered.json()["balance_due"] == "30.00"
    now = get_order(client, seller, order["id"])
    line = now["lines"][0]
    assert (now["status"], now["total"], line["unit_price"]) == ("DELIVERED", "30.00", "30.00")
    assert (line["dispatched_quantity"], line["cancelled_quantity"]) == (12, 12)
    assert stock_at(client, owner, world)["available"] == 12
    assert_reservations_match(app_engine, client, owner, world)


def test_a_rejection_does_not_move_the_price_to_another_tier(
    client,
    owner,
    seller,
    warehouse,
    juan,
    world,
):
    """30 units at 0.80 (tier of 24); keeping 10 still costs 0.80 each (decided on 23/12)."""
    receive(client, owner, world, [("unit", 30)])
    order = new_order(client, seller, world, [("unit", 30)])
    dispatch = send(client, warehouse, order["id"]).json()
    leave(client, juan, dispatch["id"])

    hand_over(client, juan, dispatch, rejected=20)

    assert get_order(client, seller, order["id"])["total"] == "8.00"


def test_rejected_units_fill_the_oldest_shortage(
    client,
    owner,
    seller,
    warehouse,
    juan,
    world,
    app_engine,
):
    """What comes back is reserved for the order that was waiting (rule 4)."""
    receive(client, owner, world, [("unit", 10)])
    order = new_order(client, seller, world, [("unit", 10)])
    waiting = new_order(client, seller, world, [("unit", 4)])
    dispatch = send(client, warehouse, order["id"]).json()
    leave(client, juan, dispatch["id"])

    hand_over(client, juan, dispatch, rejected=6)

    line = get_order(client, seller, waiting["id"])["lines"][0]
    assert (line["reserved_quantity"], line["shortage"]) == (4, 0)
    row = stock_at(client, owner, world)
    assert (row["physical"], row["reserved"]) == (6, 4)
    assert_reservations_match(app_engine, client, owner, world)


def test_everything_rejected_closes_the_order_at_zero(
    client,
    owner,
    seller,
    warehouse,
    juan,
    world,
):
    """The order ends DELIVERED with total 0 and what was paid is in the customer's favor."""
    receive(client, owner, world, [("unit", 5)])
    order = new_order(client, seller, world, [("unit", 5)])
    pay(client, seller, order["id"], "5.00")
    dispatch = send(client, warehouse, order["id"]).json()
    leave(client, juan, dispatch["id"])

    hand_over(client, juan, dispatch, rejected=5)

    now = get_order(client, seller, order["id"])
    assert (now["status"], now["total"], now["balance_in_favor"]) == ("DELIVERED", "0.00", "5.00")


def test_changing_an_order_never_brings_back_what_was_rejected(
    client,
    owner,
    seller,
    warehouse,
    juan,
    world,
):
    """4 of 10 leave and 3 are rejected. Asking for 12 in total leaves 8 pending: the 3
    rejected are not charged or sent again, and the agreed price stays."""
    receive(client, owner, world, [("unit", 20)])
    order = new_order(client, seller, world, [("unit", 10)])
    line_id = order["lines"][0]["id"]
    dispatch = send(
        client, warehouse, order["id"], lines=[{"order_line_id": line_id, "quantity": 4}]
    ).json()
    leave(client, juan, dispatch["id"])
    hand_over(client, juan, dispatch, rejected=3)
    url = f"/v1/orders/{order['id']}"

    too_low = client.patch(f"{url}/lines/{line_id}", json={"quantity": 3}, headers=seller)
    assert too_low.status_code == 422
    changed = client.patch(f"{url}/lines/{line_id}", json={"quantity": 12}, headers=seller).json()

    line = line_of(changed, world["unit"])
    assert (line["dispatched_quantity"], line["cancelled_quantity"]) == (1, 3)
    assert (line["reserved_quantity"], changed["total"]) == (8, "9.00")
    assert client.post(f"{url}/cancel", headers=seller).status_code == 422
