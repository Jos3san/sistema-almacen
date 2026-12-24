"""Database queries about users and their permissions."""

import uuid

from sqlalchemy import Select, delete, select, union
from sqlalchemy.orm import Session

from auth.users.models import (
    Permission,
    Profile,
    ProfilePermission,
    User,
    UserPermission,
    UserProfile,
)


def find_by_email_for_update(session: Session, email: str) -> User | None:
    """Find a user by email and lock the row, so two logins cannot race on the counters."""
    return session.scalar(select(User).where(User.email == email).with_for_update())


def get(session: Session, user_id: uuid.UUID) -> User | None:
    """Find a user by id."""
    return session.get(User, user_id)


def permission_codes(session: Session, user_id: uuid.UUID) -> list[str]:
    """All permission codes of a user: those of their profiles plus the extra ones, sorted."""
    from_profiles = (
        select(ProfilePermission.permission_code)
        .join(UserProfile, UserProfile.profile_code == ProfilePermission.profile_code)
        .where(UserProfile.user_id == user_id)
    )
    extra = select(UserPermission.permission_code).where(UserPermission.user_id == user_id)
    return sorted(session.scalars(union(from_profiles, extra)))


def owner_exists(session: Session) -> bool:
    """Tell whether any active user has the owner profile (used by the bootstrap command)."""
    query = (
        select(User.id)
        .join(UserProfile, UserProfile.user_id == User.id)
        .where(UserProfile.profile_code == "owner", User.active.is_(True))
        .limit(1)
    )
    return session.scalar(query) is not None


def add(session: Session, user: User, profile_codes: list[str]) -> None:
    """Insert a user with their profiles."""
    session.add(user)
    session.flush()
    session.add_all(UserProfile(user_id=user.id, profile_code=code) for code in profile_codes)


# ---------- user management (HU-04) ----------


def lock_administration(session: Session, permission: str) -> None:
    """Make user changes wait for each other, by locking the row of their permission."""
    session.execute(select(Permission.code).where(Permission.code == permission).with_for_update())


def get_for_update(session: Session, user_id: uuid.UUID) -> User | None:
    """Find a user by id and lock the row, reading its latest data.

    Lock order everywhere: the user first, then their refresh tokens.
    """
    return session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def list_users(session: Session) -> list[User]:
    """Every user, sorted by name."""
    return list(session.scalars(select(User).order_by(User.name, User.email)))


def profile_codes(session: Session, user_id: uuid.UUID) -> list[str]:
    """Profiles of a user, sorted."""
    query = select(UserProfile.profile_code).where(UserProfile.user_id == user_id)
    return sorted(session.scalars(query))


def extra_permission_codes(session: Session, user_id: uuid.UUID) -> list[str]:
    """Permissions given directly to a user, without those of their profiles, sorted."""
    query = select(UserPermission.permission_code).where(UserPermission.user_id == user_id)
    return sorted(session.scalars(query))


def set_profiles(session: Session, user_id: uuid.UUID, codes: set[str]) -> None:
    """Replace the profiles of a user."""
    session.execute(delete(UserProfile).where(UserProfile.user_id == user_id))
    session.add_all(UserProfile(user_id=user_id, profile_code=code) for code in codes)


def set_permissions(session: Session, user_id: uuid.UUID, codes: set[str]) -> None:
    """Replace the extra permissions of a user."""
    session.execute(delete(UserPermission).where(UserPermission.user_id == user_id))
    session.add_all(UserPermission(user_id=user_id, permission_code=code) for code in codes)


def unknown_codes(session: Session, profiles: set[str], permissions: set[str]) -> set[str]:
    """Codes that do not exist in the catalogs of profiles and permissions."""
    known_profiles = set(session.scalars(select(Profile.code)))
    known_permissions = set(session.scalars(select(Permission.code)))
    return (profiles - known_profiles) | (permissions - known_permissions)


def _active_with(permission: str) -> Select[tuple[User]]:
    """Active users who have the permission, by profile or directly."""
    by_profile = (
        select(UserProfile.user_id)
        .join(ProfilePermission, ProfilePermission.profile_code == UserProfile.profile_code)
        .where(ProfilePermission.permission_code == permission)
    )
    direct = select(UserPermission.user_id).where(UserPermission.permission_code == permission)
    return select(User).where(User.active.is_(True), User.id.in_(union(by_profile, direct)))


def active_user_with_permission_exists(session: Session, permission: str) -> bool:
    """Tell whether any active user has the permission."""
    return session.scalar(_active_with(permission).limit(1)) is not None


def users_who_can(session: Session, permission: str) -> list[User]:
    """Active users who have the permission, sorted by name."""
    return list(session.scalars(_active_with(permission).order_by(User.name, User.id)))


def list_profiles(session: Session) -> list[tuple[Profile, list[str]]]:
    """Every profile with the codes of its permissions."""
    permissions: dict[str, list[str]] = {}
    for row in session.scalars(
        select(ProfilePermission).order_by(ProfilePermission.permission_code)
    ):
        permissions.setdefault(row.profile_code, []).append(row.permission_code)
    profiles = session.scalars(select(Profile).order_by(Profile.name))
    return [(profile, permissions.get(profile.code, [])) for profile in profiles]


def list_permissions(session: Session) -> list[Permission]:
    """The permission catalog, sorted by code."""
    return list(session.scalars(select(Permission).order_by(Permission.code)))
