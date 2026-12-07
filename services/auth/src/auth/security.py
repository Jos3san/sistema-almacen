"""Access control of the auth service, with the same library as core (T-11).

auth signs tokens with its private key and, like everyone else, checks them
with the public one.
"""

from functools import lru_cache

from almacen_security import TokenGuard, TokenValidator

from auth.config import get_settings


@lru_cache
def get_token_validator() -> TokenValidator:
    """Create the token validator once, with the public key and the expected iss/aud."""
    settings = get_settings()
    return TokenValidator(
        settings.jwt_public_key_path,
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )


guard = TokenGuard(get_token_validator)
