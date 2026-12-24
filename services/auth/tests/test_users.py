"""Tests for user management (HU-04, UC-02): only the owner, audited, never without an admin."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import PASSWORD
from sqlalchemy import create_engine, text
from sqlalchemy.exc import ProgrammingError

NEW_PASSWORD = "otra-contrasena-456"
NEW_USER = {
    "email": " Nuevo@Example.com ",
    "name": "Persona Nueva",
    "password": PASSWORD,
    "profiles": ["seller"],
    "permissions": ["kardex.read"],
}


def login(client, email, password=PASSWORD):
    """Sign in and return the response."""
    return client.post("/v1/login", json={"email": email, "password": password})


def headers_of(client, email) -> dict[str, str]:
    """Authorization header of a user who signs in."""
    return {"Authorization": f"Bearer {login(client, email).json()['access_token']}"}


@pytest.fixture
def owner_id(create_user) -> str:
    """The only administrator."""
    return create_user(email="duena@example.com", name="Dueño Ejemplo", profiles=("owner",))


@pytest.fixture
def owner(client, owner_id) -> dict[str, str]:
    """Authorization header of the owner."""
    return headers_of(client, "duena@example.com")


def audit_entries(database_urls, user_id: str) -> list:
    """Audit entries about a user, oldest first."""
    engine = create_engine(database_urls["app"])
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT * FROM audit_log WHERE entity_id = :id ORDER BY id"), {"id": user_id}
        ).all()
    engine.dispose()
    return rows


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/v1/users", None),
        ("POST", "/v1/users", NEW_USER),
        ("PATCH", f"/v1/users/{uuid4()}", {"name": "X"}),
        ("PUT", f"/v1/users/{uuid4()}/password", {"password": NEW_PASSWORD}),
        ("POST", f"/v1/users/{uuid4()}/unlock", None),
        ("GET", "/v1/profiles", None),
        ("GET", "/v1/permissions", None),
    ],
)
def test_every_endpoint_needs_user_manage(client, create_user, method, path, body):
    """Without a token: 401. A seller: 403."""
    create_user()
    seller = headers_of(client, "vendedor@example.com")

    assert client.request(method, path, json=body).status_code == 401
    assert client.request(method, path, json=body, headers=seller).status_code == 403


def test_create_user_who_can_sign_in(client, owner, database_urls):
    """The new user signs in; the answer and the audit log never include the password."""
    response = client.post("/v1/users", json=NEW_USER, headers=owner)

    assert response.status_code == 201, response.text
    user = response.json()
    assert user["email"] == "nuevo@example.com"
    assert (user["profiles"], user["permissions"]) == (["seller"], ["kardex.read"])
    assert login(client, "nuevo@example.com").status_code == 200
    entry = audit_entries(database_urls, user["id"])[0]
    assert (entry.action, entry.user_name) == ("user.create", "Dueño Ejemplo")
    assert "password" not in response.text + str(entry.after)


def test_invalid_new_users_are_rejected(client, owner):
    """Repeated email: 409. Short password, bad email, unknown code or field: 422."""
    client.post("/v1/users", json=NEW_USER, headers=owner)

    def status_with(**changes) -> int:
        body = NEW_USER | {"email": "otro@example.com"} | changes
        return client.post("/v1/users", json=body, headers=owner).status_code

    assert status_with(email="NUEVO@example.com") == 409
    assert status_with(password="corta") == 422
    assert status_with(email="sin-arroba") == 422
    assert status_with(profiles=["jefe"]) == 422
    assert status_with(permissions=["todo"]) == 422
    assert status_with(failed_logins=0) == 422


def test_update_changes_only_what_is_sent_and_is_audited(client, owner, create_user, database_urls):
    """Changing the profiles keeps the name; the audit log has the data before and after."""
    user_id = create_user()

    response = client.patch(
        f"/v1/users/{user_id}", json={"profiles": ["warehouse", "courier"]}, headers=owner
    )

    assert response.json()["profiles"] == ["courier", "warehouse"]
    assert response.json()["name"] == "Vendedor Ejemplo"
    entry = audit_entries(database_urls, user_id)[0]
    assert entry.before["profiles"] == ["seller"]
    assert entry.after["profiles"] == ["courier", "warehouse"]


def test_deactivating_closes_the_sessions(client, owner, create_user):
    """A deactivated user cannot renew the session nor sign in again."""
    user_id = create_user()
    login(client, "vendedor@example.com")  # Leaves the seller's refresh cookie in the client.

    client.patch(f"/v1/users/{user_id}", json={"active": False}, headers=owner)

    assert client.post("/v1/refresh").status_code == 401
    assert login(client, "vendedor@example.com").status_code == 401


def test_the_last_administrator_stays(client, owner, owner_id, create_user):
    """The only administrator cannot be deactivated or demoted; with another one, yes."""
    url = f"/v1/users/{owner_id}"

    assert client.patch(url, json={"active": False}, headers=owner).status_code == 422
    assert client.patch(url, json={"profiles": []}, headers=owner).status_code == 422
    create_user(email="inactiva@example.com", profiles=("owner",), active=False)
    assert client.patch(url, json={"active": False}, headers=owner).status_code == 422

    create_user(email="socia@example.com", profiles=("owner",))
    assert client.patch(url, json={"profiles": ["seller"]}, headers=owner).status_code == 200


def test_a_dismissed_administrator_cannot_use_the_old_token(client, owner, create_user):
    """Their token is valid for minutes, but it no longer creates or changes users."""
    partner_id = create_user(email="socia@example.com", profiles=("owner",))
    partner = headers_of(client, "socia@example.com")
    client.patch(f"/v1/users/{partner_id}", json={"active": False}, headers=owner)

    assert client.post("/v1/users", json=NEW_USER, headers=partner).status_code == 403


def test_two_administrators_cannot_remove_each_other(client, owner, owner_id, create_user):
    """Both deactivate the other at the same time: only one succeeds."""
    partner_id = create_user(email="socia@example.com", profiles=("owner",))
    partner = headers_of(client, "socia@example.com")

    def deactivate(target: tuple[str, dict]) -> int:
        user_id, headers = target
        return client.patch(
            f"/v1/users/{user_id}", json={"active": False}, headers=headers
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(deactivate, [(partner_id, owner), (owner_id, partner)]))

    assert sorted(results) == [200, 403]


def test_reset_password(client, owner, create_user):
    """The old password and the sessions opened with it stop working."""
    user_id = create_user()
    login(client, "vendedor@example.com")

    response = client.put(
        f"/v1/users/{user_id}/password", json={"password": NEW_PASSWORD}, headers=owner
    )

    assert response.status_code == 204
    assert client.post("/v1/refresh").status_code == 401
    assert login(client, "vendedor@example.com").status_code == 401
    assert login(client, "vendedor@example.com", NEW_PASSWORD).status_code == 200


def test_unlock(client, owner, create_user):
    """After 5 wrong passwords the owner sees the lock and removes it."""
    user_id = create_user()
    for _ in range(5):
        login(client, "vendedor@example.com", "incorrecta-123")
    users = client.get("/v1/users", headers=owner).json()
    assert next(u for u in users if u["id"] == user_id)["locked"] is True
    assert login(client, "vendedor@example.com").status_code == 401

    assert client.post(f"/v1/users/{user_id}/unlock", headers=owner).status_code == 204

    assert login(client, "vendedor@example.com").status_code == 200


def test_unknown_user_is_404(client, owner):
    """Changing a user that does not exist."""
    response = client.patch(f"/v1/users/{uuid4()}", json={"name": "X"}, headers=owner)

    assert response.status_code == 404


def test_catalogs_for_the_screen(client, owner):
    """The 4 default profiles and the 29 permissions can be listed to assign them."""
    profiles = client.get("/v1/profiles", headers=owner).json()

    assert {p["code"] for p in profiles} == {"owner", "seller", "warehouse", "courier"}
    assert "order.create" in next(p for p in profiles if p["code"] == "seller")["permissions"]
    assert len(client.get("/v1/permissions", headers=owner).json()) == 29


def test_the_audit_log_cannot_be_changed(client, database_urls):
    """auth_app can add entries but not edit or delete them (RNF-05)."""
    engine = create_engine(database_urls["app"])
    for sql in ("UPDATE audit_log SET user_name = 'x'", "DELETE FROM audit_log"):
        with engine.begin() as connection, pytest.raises(ProgrammingError, match="denied"):
            connection.execute(text(sql))
    engine.dispose()


def test_couriers_are_listed_for_whoever_dispatches(client, create_user, owner):
    """Active users who can deliver, only id and name. A seller cannot see them (403)."""
    courier_id = create_user(email="r1@example.com", name="Repartidor Uno", profiles=("courier",))
    create_user(email="r2@example.com", name="Repartidor Dos", profiles=("courier",), active=False)
    create_user()
    create_user(email="almacen@example.com", name="Almacén", profiles=("warehouse",))

    listed = client.get("/v1/couriers", headers=headers_of(client, "almacen@example.com"))

    assert listed.status_code == 200, listed.text
    assert {"id": courier_id, "name": "Repartidor Uno"} in listed.json()
    # The owner can deliver too; the inactive courier is not offered.
    assert [c["name"] for c in listed.json()] == ["Dueño Ejemplo", "Repartidor Uno"]
    seller = headers_of(client, "vendedor@example.com")
    assert client.get("/v1/couriers", headers=seller).status_code == 403
    assert client.get("/v1/couriers").status_code == 401
