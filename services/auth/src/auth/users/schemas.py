"""Request and response bodies of user management (HU-04). Password hashes never leave auth."""

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from auth.users.passwords import MIN_LENGTH

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Password = Annotated[str, StringConstraints(min_length=MIN_LENGTH, max_length=128)]
Codes = Annotated[set[str], Field(max_length=50)]


class _In(BaseModel):
    """Request bodies reject unknown fields (ADR-0010)."""

    model_config = ConfigDict(extra="forbid")


class UserCreate(_In):
    """A new user, with a first password that the owner hands over in person."""

    email: Email
    name: Name
    password: Password
    profiles: Codes = Field(default_factory=set, description='E.g. ["seller"]')
    permissions: Codes = Field(
        default_factory=set, description="Extra permissions, on top of the profiles"
    )


class UserUpdate(_In):
    """Only the fields sent change. profiles and permissions replace the whole list."""

    email: Email | None = None
    name: Name | None = None
    active: bool | None = None
    profiles: Codes | None = None
    permissions: Codes | None = None


class PasswordReset(_In):
    """A new password for a user who forgot theirs."""

    password: Password


class UserOut(BaseModel):
    """A user as the owner sees it."""

    id: uuid.UUID
    email: str
    name: str
    active: bool
    locked: bool = Field(description="Locked for a while after failed logins")
    profiles: list[str]
    permissions: list[str] = Field(description="Extra permissions, on top of the profiles")


class CourierOut(BaseModel):
    """Someone who can deliver: only what is needed to choose them."""

    id: uuid.UUID
    name: str


class PermissionOut(BaseModel):
    """A permission that can be given to a user."""

    code: str
    description: str


class ProfileOut(BaseModel):
    """A profile and the permissions it includes."""

    code: str
    name: str
    permissions: list[str]
