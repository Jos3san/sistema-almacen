"""Tests for PUT /v1/me/password: each person changes their own password."""

import pytest
from conftest import PASSWORD
from sqlalchemy import create_engine, text

NEW_PASSWORD = "otra-contrasena-456"
EMAIL = "repartidor@example.com"


def login(client, password=PASSWORD):
    """Sign in and return the response."""
    return client.post("/v1/login", json={"email": EMAIL, "password": password})


def change(client, headers, current=PASSWORD, new=NEW_PASSWORD):
    """Ask to change the password."""
    body = {"current_password": current, "new_password": new}
    return client.put("/v1/me/password", json=body, headers=headers)


def refresh_with(client, token: str):
    """Renew the session of another device, with exactly this cookie."""
    client.cookies.clear()
    return client.post("/v1/refresh", headers={"Cookie": f"refresh_token={token}"})


@pytest.fixture
def user_id(create_user) -> str:
    """A courier: no permission is needed to change your own password."""
    return create_user(email=EMAIL, profiles=("courier",))


@pytest.fixture
def headers(client, user_id) -> dict[str, str]:
    """Authorization header of the courier."""
    return {"Authorization": f"Bearer {login(client).json()['access_token']}"}


def test_needs_a_session(client):
    """Without a token: 401."""
    assert change(client, headers={}).status_code == 401


def test_change_my_password(client, headers, user_id, database_urls):
    """The new password works, the old one does not, and it is audited without passwords."""
    response = change(client, headers)

    assert response.status_code == 200
    assert response.json()["access_token"]
    assert login(client).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200
    engine = create_engine(database_urls["app"])
    with engine.connect() as connection:
        rows = connection.execute(
            text('SELECT action, user_id, "before", "after" FROM audit_log WHERE entity_id = :id'),
            {"id": user_id},
        ).all()
    engine.dispose()
    assert [tuple(row) for row in rows] == [("user.change_password", user_id, None, None)]


def test_other_devices_are_closed_and_this_one_goes_on(client, headers):
    """The other device cannot renew, and its attempt does not close the new session."""
    other_device = login(client).cookies["refresh_token"]
    this_device = change(client, headers).cookies["refresh_token"]

    assert refresh_with(client, other_device).status_code == 401
    assert refresh_with(client, this_device).status_code == 200


def test_wrong_current_password_changes_nothing(client, headers):
    """403, and the password stays the same."""
    assert change(client, headers, current="incorrecta-123").status_code == 403
    assert login(client).status_code == 200


def test_guessing_the_current_password_locks_the_user(client, headers):
    """Five wrong ones lock the account, as in the login: not even the right one works then."""
    for _ in range(5):
        change(client, headers, current="incorrecta-123")

    assert change(client, headers).status_code == 403
    assert login(client).status_code == 401


def test_a_deactivated_user_cannot_change_it(client, headers, user_id, database_urls):
    """The token lasts up to 15 minutes more, but the account is closed."""
    engine = create_engine(database_urls["app"])
    with engine.begin() as connection:
        connection.execute(text("UPDATE users SET active = false WHERE id = :id"), {"id": user_id})
    engine.dispose()

    assert change(client, headers).status_code == 403


def test_the_new_password_is_checked(client, headers):
    """Too short, the same one, or an unknown field: 422."""
    extra = {"current_password": PASSWORD, "new_password": NEW_PASSWORD, "email": "x@example.com"}

    assert change(client, headers, new="corta").status_code == 422
    assert change(client, headers, new=PASSWORD).status_code == 422
    assert client.put("/v1/me/password", json=extra, headers=headers).status_code == 422
