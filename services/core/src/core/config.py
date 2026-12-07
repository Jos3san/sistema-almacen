"""Configuration of the core service, read from environment variables (docs/06 D1.6)."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings of the core service.

    Each field is read from the environment variable with the same name in
    uppercase (database_url -> DATABASE_URL). A missing required value raises
    a validation error that names it, instead of failing later in odd ways.
    """

    database_url: str
    # auth's public key, mounted as a file; core never calls auth (ADR-0007).
    jwt_public_key_path: Path
    # Who must have issued the tokens and for whom (docs/06 D1.3).
    jwt_issuer: str = "auth"
    jwt_audience: str = "almacen"


@lru_cache
def get_settings() -> Settings:
    """Read the settings once and reuse them for the whole process."""
    return Settings()


class BusinessSettings(BaseSettings):
    """The business printed on the sale note (RF-15), from BUSINESS_* variables.

    REAL values live only in infra/.env, never in the repo: the repository is
    public (CLAUDE.md). Name and RUC are required, so no "example" value can
    reach a customer by mistake. Kept apart from Settings so only the sale note
    depends on it.
    """

    model_config = SettingsConfigDict(env_prefix="BUSINESS_")

    name: str
    ruc: str
    address: str | None = None
    phone: str | None = None
    # Optional PNG or JPG logo, mounted as a file like the JWT key.
    logo_path: Path | None = None


@lru_cache
def get_business_settings() -> BusinessSettings:
    """Read the business data once (BUSINESS_NAME, BUSINESS_RUC...)."""
    return BusinessSettings()
