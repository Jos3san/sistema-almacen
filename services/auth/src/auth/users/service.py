"""Business rules of user management (HU-04, UC-02, docs/06 D2).

Every change takes the same lock first (lock_administration), so two
administrators never change users at the same time: they cannot, for example,
remove each other and leave the system without anyone who can manage it.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from almacen_security import TokenClaims
from sqlalchemy.orm import Session

from auth import audit
from auth.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from auth.sessions import repository as sessions_repo
from auth.users import passwords
from auth.users import repository as repo
from auth.users.models import User
from auth.users.schemas import UserCreate, UserOut, UserUpdate

MANAGE = "user.manage"


def list_users(session: Session) -> list[UserOut]:
    """Every user, active or not, sorted by name."""
    return [_to_out(session, user) for user in repo.list_users(session)]


def create_user(session: Session, actor: TokenClaims, data: UserCreate) -> UserOut:
    """Create a user with their profiles and extra permissions."""
    with session.begin():
        _start_change(session, actor)
        _require_free_email(session, data.email)
        _require_known_codes(session, data.profiles, data.permissions)
        user = User(
            email=data.email,
            name=data.name,
            password_hash=passwords.hash_password(data.password),
        )
        repo.add(session, user, sorted(data.profiles))
        repo.set_permissions(session, user.id, data.permissions)
        session.flush()
        result = _to_out(session, user)
        audit.record(session, actor, "user.create", user.id, after=_snapshot(result))
    return result


def update_user(
    session: Session, actor: TokenClaims, user_id: uuid.UUID, data: UserUpdate
) -> UserOut:
    """Change a user. Deactivating closes their sessions; the last administrator stays."""
    with session.begin():
        _start_change(session, actor)
        user = _get_for_update(session, user_id)
        before = _snapshot(_to_out(session, user))
        if data.email is not None and data.email != user.email:
            _require_free_email(session, data.email)
            user.email = data.email
        if data.name is not None:
            user.name = data.name
        if data.active is not None:
            user.active = data.active
        _require_known_codes(session, data.profiles or set(), data.permissions or set())
        if data.profiles is not None:
            repo.set_profiles(session, user.id, data.profiles)
        if data.permissions is not None:
            repo.set_permissions(session, user.id, data.permissions)
        session.flush()
        if not repo.active_user_with_permission_exists(session, MANAGE):
            raise BusinessRuleError("At least one active user must be able to manage users")
        if not user.active:
            sessions_repo.revoke_all_of_user(session, user.id, datetime.now(UTC))
        result = _to_out(session, user)
        audit.record(session, actor, "user.update", user.id, before, _snapshot(result))
    return result


def reset_password(session: Session, actor: TokenClaims, user_id: uuid.UUID, password: str) -> None:
    """Set a new password, unlock the user and close every session opened with the old one."""
    with session.begin():
        _start_change(session, actor)
        user = _get_for_update(session, user_id)
        user.password_hash = passwords.hash_password(password)
        _clear_lock(user)
        sessions_repo.revoke_all_of_user(session, user.id, datetime.now(UTC))
        audit.record(session, actor, "user.reset_password", user.id)


def unlock_user(session: Session, actor: TokenClaims, user_id: uuid.UUID) -> None:
    """Let a user locked by failed logins try again now."""
    with session.begin():
        _start_change(session, actor)
        _clear_lock(_get_for_update(session, user_id))
        audit.record(session, actor, "user.unlock", user_id)


def _start_change(session: Session, actor: TokenClaims) -> None:
    """Take the administration lock and check that the actor can STILL manage users.

    A token keeps its permissions for up to 15 minutes. That is fine elsewhere,
    but here a dismissed administrator could use them to create another account.
    """
    repo.lock_administration(session, MANAGE)
    user = repo.get(session, uuid.UUID(actor.user_id))
    if user is None or not user.active or MANAGE not in repo.permission_codes(session, user.id):
        raise ForbiddenError("Missing permission")


def _get_for_update(session: Session, user_id: uuid.UUID) -> User:
    user = repo.get_for_update(session, user_id)
    if user is None:
        raise NotFoundError("The user does not exist")
    return user


def _require_free_email(session: Session, email: str) -> None:
    if repo.find_by_email_for_update(session, email) is not None:
        raise ConflictError("Another user already has this email")


def _require_known_codes(session: Session, profiles: set[str], permissions: set[str]) -> None:
    unknown = repo.unknown_codes(session, profiles, permissions)
    if unknown:
        raise BusinessRuleError(f"Unknown profiles or permissions: {', '.join(sorted(unknown))}")


def _clear_lock(user: User) -> None:
    user.failed_logins = 0
    user.locked_until = None


def _to_out(session: Session, user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        name=user.name,
        active=user.active,
        locked=user.locked_until is not None and user.locked_until > datetime.now(UTC),
        profiles=repo.profile_codes(session, user.id),
        permissions=repo.extra_permission_codes(session, user.id),
    )


def _snapshot(user: UserOut) -> dict[str, Any]:
    """What the audit log keeps about a user."""
    return user.model_dump(mode="json", exclude={"id", "locked"})
