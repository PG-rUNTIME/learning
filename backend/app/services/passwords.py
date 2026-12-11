"""Password hashing (Argon2id) and password rules."""

from __future__ import annotations

from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.errors import AppError

MAX_LENGTH = 128

# A short list of the most common passwords; anything here is refused.
COMMON = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890", "qwertyuiop", "qwerty123",
    "11111111", "00000000", "abcd1234", "iloveyou", "letmein1", "welcome1", "admin123", "passw0rd",
    "zimbabwe", "harare123", "learner123", "licence1", "license1", "football", "sunshine", "princess",
}


@lru_cache
def _hasher() -> PasswordHasher:
    # argon2-cffi defaults follow the RFC 9106 low-memory profile (Argon2id, 64 MiB, 3 passes)
    return PasswordHasher()


@lru_cache
def _dummy_hash() -> str:
    return _hasher().hash("not-a-real-password-used-for-timing")


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, bool]:
    """Returns (matches, needs_rehash). Takes the same time whether or not the account exists."""
    target = password_hash or _dummy_hash()
    try:
        _hasher().verify(target, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False
    if not password_hash:
        return False, False
    return True, _hasher().check_needs_rehash(password_hash)


def check_password_rules(password: str, email: str | None = None) -> None:
    s = get_settings()
    problem = None
    if len(password) < s.password_min_length:
        problem = f"Use at least {s.password_min_length} characters."
    elif len(password) > MAX_LENGTH:
        problem = f"Use at most {MAX_LENGTH} characters."
    elif password.lower() in COMMON or len(set(password)) < 4:
        problem = "That password is too easy to guess. Try a short phrase you'll remember."
    elif email and password.lower() in {email.lower(), email.split("@")[0].lower()}:
        problem = "Don't use your email address as your password."
    if problem:
        raise AppError(problem, code="weak_password", status_code=422)
