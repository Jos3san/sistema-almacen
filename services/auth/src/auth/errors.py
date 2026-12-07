"""Domain errors: services raise them, main.py turns them into HTTP answers (docs/06 D1.11).

Their messages are written by us for the user, so they never leak internal details.
"""


class DomainError(Exception):
    """Base class of every expected business error."""

    status_code = 400


class ForbiddenError(DomainError):
    """The token was valid, but the user may no longer do this (403)."""

    status_code = 403


class NotFoundError(DomainError):
    """The requested record does not exist (404)."""

    status_code = 404


class ConflictError(DomainError):
    """The change clashes with existing data, e.g. a repeated email (409)."""

    status_code = 409


class BusinessRuleError(DomainError):
    """The change breaks a business rule (422)."""

    status_code = 422
