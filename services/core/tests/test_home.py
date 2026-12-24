"""Tests for the home screen and the delivery date: urgency, figures and low stock
(docs/02 RF-24, RF-44, RF-47). All data is fictitious."""

# ruff: noqa: F401, F811 - fixtures imported from the other test files
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from test_dispatch import (
    COURIER,
    JUAN,
    WAREHOUSE,
    hand_over,
    leave,
    new_order,
    owner,
    send,
    warehouse,
)
from test_orders import OWNER, SELLER, pay, receive, world

from core import clock


@pytest.fixture
def seller(as_user):
    """A seller with the default profile."""
    return as_user(SELLER, "seller-1")


def day(offset: int) -> str:
    """A date relative to today in Lima."""
    return (clock.today() + timedelta(days=offset)).isoformat()


def dated_order(client, headers, world, date=None, quantity=1):
    """Create an order with a delivery date. Returns the response."""
    return client.post(
        "/v1/orders",
        json={
            "customer_id": world["customer"],
            "location_id": world["store"],
            "delivery_mode": "OWN_DELIVERY",
            "delivery_date": date,
            "lines": [{"presentation_id": world["unit"], "quantity": quantity}],
        },
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )


def reschedule(client, headers, order_id, date):
    """Change the delivery date of an order. Returns the response."""
    return client.patch(f"/v1/orders/{order_id}", json={"delivery_date": date}, headers=headers)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/orders-summary"),
        ("PATCH", "/v1/orders/1"),
        ("GET", "/v1/low-stock"),
        ("GET", "/v1/ready-orders/1"),
    ],
)
def test_every_endpoint_needs_its_permission(client, as_user, method, path):
    """No token: 401. A courier, who has none of these permissions: 403."""
    assert client.request(method, path, json={}).status_code == 401
    headers = as_user(COURIER, "courier-1")
    assert client.request(method, path, json={}, headers=headers).status_code == 403


def test_today_is_the_day_in_lima():
    """A Lima day starts at 5:00 UTC."""
    start = clock.day_start(clock.today())
    assert (start.hour, start.utcoffset()) == (5, timedelta(0))
    assert start <= datetime.now(UTC) < start + timedelta(days=1)


def test_the_delivery_date_is_optional_and_never_in_the_past(client, seller, world):
    """Today and later are accepted, no date too; yesterday is refused."""
    assert dated_order(client, seller, world).json()["delivery_date"] is None
    assert dated_order(client, seller, world, day(0)).json()["delivery_date"] == day(0)
    assert dated_order(client, seller, world, day(-1)).status_code == 422


def test_an_order_is_rescheduled_only_while_it_is_open(client, owner, seller, world):
    """The date changes and can be removed; the past is refused, and a closed order too."""
    order_id = dated_order(client, seller, world, day(1)).json()["id"]

    assert reschedule(client, seller, order_id, day(3)).json()["delivery_date"] == day(3)
    assert reschedule(client, seller, order_id, day(-1)).status_code == 422
    assert reschedule(client, seller, order_id, None).json()["delivery_date"] is None
    assert reschedule(client, seller, 999_999, day(1)).status_code == 404
    client.post(f"/v1/orders/{order_id}/cancel", headers=seller)
    assert reschedule(client, seller, order_id, day(1)).status_code == 409


def test_the_tray_shows_the_most_urgent_first(client, owner, seller, warehouse, world):
    """An order without a date is due today: it goes before the ones promised for later."""
    receive(client, owner, world, [("unit", 10)])
    later = dated_order(client, seller, world, day(5)).json()["id"]
    tomorrow = dated_order(client, seller, world, day(1)).json()["id"]
    undated = dated_order(client, seller, world).json()["id"]

    tray = client.get("/v1/ready-orders", headers=warehouse).json()["items"]

    assert [item["id"] for item in tray] == [undated, tomorrow, later]
    assert tray[1]["delivery_date"] == day(1)
    one = client.get(f"/v1/ready-orders/{later}", headers=warehouse)
    assert one.json() == tray[2]
    assert client.get("/v1/ready-orders/999999", headers=warehouse).status_code == 404


def test_pending_and_mine_choose_the_dispatches_to_deliver(client, owner, seller, world, as_user):
    """pending leaves out the delivered ones and puts the oldest first; mine, those of others."""
    receive(client, owner, world, [("unit", 10)])
    sent = [
        send(client, owner, new_order(client, seller, world, [("unit", 1)])["id"]).json()
        for _ in range(3)
    ]
    juan = as_user(COURIER, JUAN["id"])
    leave(client, juan, sent[0]["id"])
    hand_over(client, juan, sent[0])

    def ids(headers, **params):
        listed = client.get("/v1/dispatches", params=params, headers=headers).json()
        return [item["id"] for item in listed["items"]]

    assert ids(juan, pending=True) == [sent[1]["id"], sent[2]["id"]]
    assert ids(owner, pending=True) == [sent[1]["id"], sent[2]["id"]]
    assert ids(owner, mine=True) == []
    assert len(ids(owner)) == 3


def test_the_summary_counts_orders_and_shows_money_only_to_the_owner(client, owner, seller, world):
    """Open orders, what was collected today and what is owed. An order paid in
    excess does not hide what others owe, and a cancelled one owes nothing."""
    first = dated_order(client, seller, world, day(2), quantity=10).json()  # S/ 10
    second = dated_order(client, seller, world, quantity=5).json()  # S/ 5
    dated_order(client, owner, world, quantity=3)  # S/ 3, of the owner
    cancelled = dated_order(client, seller, world, quantity=7).json()
    client.post(f"/v1/orders/{cancelled['id']}/cancel", headers=seller)
    pay(client, seller, first["id"], "4.00")
    pay(client, seller, second["id"], "8.00")

    everything = client.get("/v1/orders-summary", headers=owner).json()
    own = client.get("/v1/orders-summary", params={"mine": True}, headers=seller).json()

    assert everything == {
        "orders_today": 3,
        "open_orders": 3,
        "late_orders": 0,
        "collected_today": "12.00",
        "balance_due": "9.00",  # 6 + 0 + 3
    }
    assert own == {
        "orders_today": 2,
        "open_orders": 2,
        "late_orders": 0,
        "collected_today": None,
        "balance_due": None,
    }


def test_late_orders_are_counted_listed_and_go_first(
    client, owner, seller, warehouse, world, app_engine
):
    """An open order due yesterday is late; once cancelled it is not."""
    receive(client, owner, world, [("unit", 10)])
    dated_order(client, seller, world)
    late = dated_order(client, seller, world, day(1)).json()["id"]
    with app_engine.begin() as connection:
        connection.execute(
            text("UPDATE orders SET delivery_date = :day WHERE id = :id"),
            {"day": clock.today() - timedelta(days=1), "id": late},
        )

    def listed():
        found = client.get("/v1/orders", params={"late": True}, headers=seller).json()
        return [item["id"] for item in found["items"]]

    assert client.get("/v1/orders-summary", headers=seller).json()["late_orders"] == 1
    assert listed() == [late]
    assert client.get("/v1/ready-orders", headers=warehouse).json()["items"][0]["id"] == late
    client.post(f"/v1/orders/{late}/cancel", headers=seller)
    assert client.get("/v1/orders-summary", headers=seller).json()["late_orders"] == 0
    assert listed() == []


def test_the_balance_due_matches_the_orders_also_with_open_boxes(client, owner, world):
    """The sum made by the database equals the one of each order, with prices that do not
    divide exactly: 7 units of a dozen at S/ 30 rejected leaves 5/12 of 30."""
    receive(client, owner, world, [("unit", 30)])
    order_id = new_order(client, owner, world, [("dozen", 1), ("unit", 3)])["id"]
    dispatch = send(client, owner, order_id, courier={"id": "user-9", "name": "Uno"}).json()
    leave(client, owner, dispatch["id"])
    assert hand_over(client, owner, dispatch, rejected=7).status_code == 200

    orders = client.get("/v1/orders", headers=owner).json()["items"]
    due = client.get("/v1/orders-summary", headers=owner).json()["balance_due"]

    assert due == orders[0]["balance_due"] == "15.50"


def test_low_stock_lists_what_is_below_its_minimum(client, owner, seller, world):
    """What is reserved does not count as available; the most urgent goes first."""
    receive(client, owner, world, [("unit", 10), ("nb_unit", 1)])
    for product, minimum in (("pencil", 8), ("notebook", 20)):
        client.put(
            f"/v1/products/{world[product]}/minimum-stock/{world['store']}",
            json={"quantity": minimum},
            headers=owner,
        )

    def low():
        listed = client.get("/v1/low-stock", headers=owner)
        return [(r["sku"], r["available"], r["minimum"]) for r in listed.json()]

    assert low() == [("C-1", 1, 20)]
    new_order(client, seller, world, [("unit", 5)])
    assert low() == [("C-1", 1, 20), ("L-1", 5, 8)]
    assert client.get("/v1/low-stock", headers=seller).status_code == 403
