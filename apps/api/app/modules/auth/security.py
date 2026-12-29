"""Cryptographic primitives for authentication using maintained libraries only.

- Password hashing: Argon2id via argon2-cffi (OWASP recommended defaults).
- Session & CSRF tokens: 256-bit CSPRNG tokens via `secrets.token_urlsafe(32)`.
- Token storage: SHA-256 hex digest only (never plaintext tokens in DB).
"""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerifyMismatchError

_password_hasher = PasswordHasher(type=Type.ID)
# Dummy Argon2id hash computed once to equalize timing on unknown-email logins.
_DUMMY_HASH = _password_hasher.hash("dummy-timing-equalizer-not-a-real-password")


def normalize_email(email: str) -> str:
    """Normalize email addresses consistently for uniqueness and lookups."""
    return email.strip().lower()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def verify_dummy_password(password: str) -> None:
    """Run a dummy Argon2id verify to reduce email-enumeration timing signals."""
    verify_password(password, _DUMMY_HASH)


def generate_opaque_token() -> str:
    """Generate a cryptographically secure 256-bit URL-safe token."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Return SHA-256 hex digest of an opaque session or CSRF token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    """Constant-time string comparison preventing timing side-channels."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
