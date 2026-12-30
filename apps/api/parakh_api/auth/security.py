"""Password hashing, token generation and input normalisation. No database access."""

from __future__ import annotations

import hashlib
import re
import secrets
import unicodedata

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# argon2id with the library defaults (RFC 9106 low-memory profile). Tests may swap in a cheaper hasher.
password_hasher = PasswordHasher()

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128  # bounds hashing cost for oversized input
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


class CredentialError(ValueError):
    """Input that can be shown to the user (never contains the secret itself)."""


def normalize_email(raw: str) -> str:
    email = unicodedata.normalize("NFKC", raw).strip().lower()
    if len(email) > 254 or not _EMAIL.match(email) or ".." in email:
        raise CredentialError("Enter a valid email address.")
    return email


def validate_new_password(password: str, email: str) -> None:
    """Length-based policy (NIST SP 800-63B style): no composition rules, no truncation."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise CredentialError(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise CredentialError(f"Use at most {MAX_PASSWORD_LENGTH} characters.")
    folded = password.casefold()
    local_part = email.split("@", 1)[0]
    if folded in {email, local_part} or len(set(folded)) < 5:
        raise CredentialError("Choose a password that is harder to guess.")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(stored_hash: str) -> bool:
    try:
        return password_hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return False


def dummy_verify(password: str) -> None:
    """Spend comparable time for unknown accounts so response time does not reveal them."""
    verify_password(_dummy_hash(), password)


_DUMMY: str | None = None


def _dummy_hash() -> str:
    global _DUMMY
    if _DUMMY is None or password_needs_rehash(_DUMMY):
        _DUMMY = hash_password("parakh-timing-equalisation-placeholder")
    return _DUMMY


def new_session_token() -> tuple[str, str]:
    """Return (cookie token, stored hash). The token is 256 random bits and never stored."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def constant_time_equals(left: str, right: str) -> bool:
    return secrets.compare_digest(left.encode("utf-8"), right.encode("utf-8"))
