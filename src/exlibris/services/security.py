import unicodedata
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from exlibris.config import Settings

# Argon2id with pwdlib's recommended parameters. Stateless, so a module-level instance
# is safe; nothing in a request needs to replace it.
_password_hash = PasswordHash.recommended()

JWT_ALGORITHM = "HS256"
# Largest value of a 64-bit INTEGER column; a bigger id would overflow the DB driver.
_MAX_ID = 2**63 - 1


def _normalize(password: str) -> str:
    # NFKC (NIST SP 800-63B): "é" typed as one code point or as "e" + a combining accent
    # is the same password, whatever keyboard or OS the client uses.
    return unicodedata.normalize("NFKC", password)


def hash_password(password: str) -> str:
    """Hash with a random salt; the result embeds the algorithm, parameters and salt."""
    return _password_hash.hash(_normalize(password))


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(_normalize(password), password_hash)


# Computed at import, so even the first unknown-email login does a single verify, like
# a wrong-password login; a lazy hash would make that first one twice as slow.
_DUMMY_HASH = hash_password("dummy password for timing")


def verify_dummy_password(password: str) -> None:
    """Spend the same time as a real verification, for logins with an unknown email.

    Without it, an unknown email would be answered faster than a wrong password,
    which tells an attacker which addresses have accounts.
    """
    verify_password(password, _DUMMY_HASH)


def create_access_token(user_id: int, settings: Settings) -> str:
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    # RFC 7519 makes "sub" a string, and PyJWT rejects a non-string one when decoding.
    claims = {"sub": str(user_id), "exp": expires_at}
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> int:
    """Return the user id from a valid token.

    Raises jwt.InvalidTokenError for a bad signature, a malformed or expired token,
    or a missing or non-numeric "sub".
    """
    claims = jwt.decode(
        token,
        settings.jwt_secret.get_secret_value(),
        # An explicit list: never let the token's own header pick the algorithm
        # (e.g. "none").
        algorithms=[JWT_ALGORITHM],
        options={"require": ["exp", "sub"]},
    )
    sub = claims["sub"]
    # Plain ASCII digits only: int() would also take "+1", " 1", "1_0" or other scripts.
    if not (sub.isascii() and sub.isdigit()) or not 1 <= int(sub) <= _MAX_ID:
        raise jwt.InvalidTokenError("Subject must be a user id")
    return int(sub)
