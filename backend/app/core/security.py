"""Phone normalisation, one-time codes and JWT tokens."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

import jwt

from app.core.config import get_settings
from app.core.errors import AppError, Unauthorized
from app.db.base import new_id, utcnow


def normalize_phone(raw: str) -> str:
    """Return digits-only international format, e.g. '0771 234 567' -> '263771234567'."""
    s = get_settings()
    digits = re.sub(r"\D", "", raw or "")
    if raw.strip().startswith("+") or digits.startswith("00"):
        digits = digits.lstrip("0") if digits.startswith("00") else digits
    elif digits.startswith("0"):
        digits = s.default_country_code + digits[1:]
    if not 8 <= len(digits) <= 15:
        raise AppError("That doesn't look like a valid phone number.", code="invalid_phone", status_code=422)
    return digits


def generate_otp() -> str:
    n = get_settings().otp_length
    return f"{secrets.randbelow(10 ** n):0{n}d}"


def hash_otp(phone: str, code: str) -> str:
    key = get_settings().jwt_secret.get_secret_value().encode()
    return hmac.new(key, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def verify_otp_hash(phone: str, code: str, expected: str) -> bool:
    return hmac.compare_digest(hash_otp(phone, code), expected)


def create_access_token(user_id: str, *, is_admin: bool = False) -> str:
    s = get_settings()
    now = utcnow()
    payload = {"sub": user_id, "type": "access", "adm": is_admin, "iat": now,
               "exp": now + timedelta(minutes=s.access_token_minutes), "jti": new_id()}
    return jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm=s.jwt_algorithm)


def create_refresh_token(user_id: str, token_id: str) -> str:
    s = get_settings()
    now = utcnow()
    payload = {"sub": user_id, "type": "refresh", "iat": now,
               "exp": now + timedelta(days=s.refresh_token_days), "jti": token_id}
    return jwt.encode(payload, s.jwt_secret.get_secret_value(), algorithm=s.jwt_algorithm)


def decode_token(token: str, expected_type: str) -> dict:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret.get_secret_value(), algorithms=[s.jwt_algorithm],
                             options={"require": ["exp", "sub", "type"]})
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("Your session has expired. Please sign in again.", code="token_expired") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid token.", code="invalid_token") from exc
    if payload.get("type") != expected_type:
        raise Unauthorized("Invalid token type.", code="invalid_token")
    return payload
