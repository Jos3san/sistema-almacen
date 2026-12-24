"""Fixtures shared by every test module of the core service.

One PostgreSQL container serves the whole test session (catalog, stock...): it
is created with infra's init scripts and migrated as core_owner; the API runs
as core_app, exactly as in Compose. Each test starts with empty tables.
"""

import os
import re
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import jwt
import pytest
from alembic import command
from alembic.config import Config
from almacen_security import TokenValidator
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from testcontainers.community.postgres import PostgresContainer

SERVICE_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = SERVICE_DIR.parents[1]
COMPOSE_FILE = REPO_DIR / "infra" / "compose.yaml"
INIT_DIR = REPO_DIR / "infra" / "postgres" / "init"

# Every business table of core_db, emptied before each test (children first is not
# needed: TRUNCATE ... CASCADE handles the foreign keys).
TABLES = (
    "dispatch_lines, dispatches, payments, order_lines, orders, "
    "stock_movements, stock_balances, receipt_lines, receipts, transfer_lines, transfers, "
    "adjustment_lines, adjustments, customers, suppliers, audit_log, minimum_stock, "
    "price_tiers, presentations, products, locations, brands, categories"
)


@pytest.fixture(scope="session")
def postgres_image() -> str:
    """Return the PostgreSQL image used by infra/compose.yaml.

    Tests read it from there, so they always run against the version used in
    the real environment, and Dependabot updates it in a single place.
    """
    match = re.search(r"image:\s*(postgres:\S+)", COMPOSE_FILE.read_text(encoding="utf-8"))
    if match is None:
        raise RuntimeError(f"No postgres image found in {COMPOSE_FILE}")
    return match.group(1)


@pytest.fixture(scope="session")
def database_urls(postgres_image) -> Iterator[dict[str, str]]:
    """PostgreSQL with infra's init scripts, migrated to the latest version."""
    container = (
        PostgresContainer(postgres_image, username="postgres", password="admin", driver="psycopg")
        .with_env("CORE_OWNER_PASSWORD", "owner")
        .with_env("CORE_APP_PASSWORD", "app")
        .with_env("AUTH_OWNER_PASSWORD", "auth-owner")
        .with_env("AUTH_APP_PASSWORD", "auth-app")
        .with_volume_mapping(str(INIT_DIR), "/docker-entrypoint-initdb.d", "ro")
    )
    with container as postgres:
        address = f"{postgres.get_container_host_ip()}:{postgres.get_exposed_port(5432)}"
        urls = {
            "owner": f"postgresql+psycopg://core_owner:owner@{address}/core_db",
            "app": f"postgresql+psycopg://core_app:app@{address}/core_db",
        }
        os.environ["MIGRATION_DATABASE_URL"] = urls["owner"]
        command.upgrade(Config(str(SERVICE_DIR / "alembic.ini")), "head")
        yield urls


@pytest.fixture(scope="session")
def private_key() -> rsa.RSAPrivateKey:
    """Test key pair standing in for auth's keys."""
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def app_engine(database_urls):
    """A connection pool as core_app, the user the service runs with."""
    engine = create_engine(database_urls["app"])
    yield engine
    engine.dispose()


@pytest.fixture
def client(database_urls, private_key, app_engine, tmp_path) -> Iterator[TestClient]:
    """The core app running as core_app, with empty tables."""
    from core.db import get_engine
    from core.main import app
    from core.security import get_token_validator

    owner_engine = create_engine(database_urls["owner"])
    with owner_engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
        # The counters are data of the migration: reset them instead of emptying them.
        connection.execute(text("UPDATE document_counters SET last_number = 0"))
    owner_engine.dispose()

    key_path = tmp_path / "jwt_public.pem"
    key_path.write_bytes(
        private_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    validator = TokenValidator(key_path, issuer="auth", audience="almacen")
    app.dependency_overrides[get_engine] = lambda: app_engine
    app.dependency_overrides[get_token_validator] = lambda: validator
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def as_user(private_key) -> Callable[..., dict[str, str]]:
    """Return a function that gives the Authorization header of a user with those permissions."""

    def _headers(permissions: list[str], user_id: str = "user-1") -> dict[str, str]:
        now = int(time.time())
        claims = {
            "sub": user_id,
            "name": "Usuario Ejemplo",
            "perms": permissions,
            "iss": "auth",
            "aud": "almacen",
            "iat": now,
            "exp": now + 900,
        }
        return {"Authorization": f"Bearer {jwt.encode(claims, private_key, algorithm='RS256')}"}

    return _headers
