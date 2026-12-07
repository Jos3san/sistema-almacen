"""HTTP endpoints of user management (HU-04). All of them need user.manage."""

import uuid
from typing import Annotated

from almacen_security import TokenClaims
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from auth.db import get_session
from auth.security import guard
from auth.users import repository as repo
from auth.users import service
from auth.users.schemas import (
    PasswordReset,
    PermissionOut,
    ProfileOut,
    UserCreate,
    UserOut,
    UserUpdate,
)

router = APIRouter(
    prefix="/v1",
    tags=["users"],
    responses={
        401: {"description": "Missing or invalid token"},
        403: {"description": "Missing permission"},
    },
)

DbSession = Annotated[Session, Depends(get_session)]
Manager = Annotated[TokenClaims, Depends(guard.require(service.MANAGE))]


@router.get("/users")
def list_users(_: Manager, session: DbSession) -> list[UserOut]:
    """Every user, active or not, sorted by name."""
    return service.list_users(session)


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, actor: Manager, session: DbSession) -> UserOut:
    """Create a user with a first password, profiles and extra permissions."""
    return service.create_user(session, actor, body)


@router.patch("/users/{user_id}")
def update_user(
    user_id: uuid.UUID, body: UserUpdate, actor: Manager, session: DbSession
) -> UserOut:
    """Change a user's data, profiles or permissions, or deactivate them.

    Deactivating closes their sessions. New permissions apply in at most 15 minutes.
    """
    return service.update_user(session, actor, user_id, body)


@router.put("/users/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    user_id: uuid.UUID, body: PasswordReset, actor: Manager, session: DbSession
) -> None:
    """Set a new password for a user who forgot theirs; closes their sessions."""
    service.reset_password(session, actor, user_id, body.password)


@router.post("/users/{user_id}/unlock", status_code=status.HTTP_204_NO_CONTENT)
def unlock_user(user_id: uuid.UUID, actor: Manager, session: DbSession) -> None:
    """Unlock a user after too many failed logins."""
    service.unlock_user(session, actor, user_id)


@router.get("/profiles")
def list_profiles(_: Manager, session: DbSession) -> list[ProfileOut]:
    """The profiles that can be assigned, with their permissions."""
    return [
        ProfileOut(code=profile.code, name=profile.name, permissions=permissions)
        for profile, permissions in repo.list_profiles(session)
    ]


@router.get("/permissions")
def list_permissions(_: Manager, session: DbSession) -> list[PermissionOut]:
    """Every permission that can be given to a user."""
    return [
        PermissionOut(code=permission.code, description=permission.description)
        for permission in repo.list_permissions(session)
    ]
