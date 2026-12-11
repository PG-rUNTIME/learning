"""Verifies "Sign in with Google" ID tokens.

The web app gets an ID token from Google's sign-in button and sends it here. We check
Google's signature (public keys from Google, cached), that the token was issued for one of
our OAuth client IDs, that it hasn't expired, and that Google has verified the email.
Only then do we create or find the user and issue our own tokens.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import lru_cache

import jwt
import structlog

from app.core.config import get_settings
from app.core.errors import Forbidden, ServiceUnavailable, Unauthorized

log = structlog.get_logger(__name__)

GOOGLE_CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str | None
    picture: str | None


@lru_cache
def _jwks_client() -> jwt.PyJWKClient:
    # Keys are cached in memory and refreshed when Google rotates them.
    return jwt.PyJWKClient(GOOGLE_CERTS_URL, cache_keys=True, lifespan=3600, timeout=10)


def _verify_sync(id_token: str) -> GoogleIdentity:
    s = get_settings()
    if not s.google_client_ids:
        raise ServiceUnavailable("Google sign-in is not configured.", code="google_not_configured")
    try:
        key = _jwks_client().get_signing_key_from_jwt(id_token)
    except jwt.PyJWKClientConnectionError as exc:
        log.error("google.jwks_unreachable", error=str(exc)[:200])
        raise ServiceUnavailable("Couldn't reach Google to check your sign-in. Please try again.") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid Google sign-in.", code="invalid_google_token") from exc
    try:
        claims = jwt.decode(id_token, key.key, algorithms=["RS256"], audience=s.google_client_ids,
                            issuer=GOOGLE_ISSUERS, leeway=30,
                            options={"require": ["exp", "iat", "aud", "iss", "sub"]})
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("Your Google sign-in expired. Please try again.", code="google_token_expired") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid Google sign-in.", code="invalid_google_token") from exc

    email = (claims.get("email") or "").lower()
    if not email or claims.get("email_verified") not in (True, "true"):
        raise Unauthorized("Your Google account's email isn't verified.", code="email_not_verified")
    domain = email.rsplit("@", 1)[-1]
    if s.allowed_email_domains and domain not in s.allowed_email_domains:
        raise Forbidden(f"Please sign in with a {' or '.join('@' + d for d in s.allowed_email_domains)} account.",
                        code="email_domain_not_allowed")
    return GoogleIdentity(sub=str(claims["sub"]), email=email, name=claims.get("name"),
                          picture=claims.get("picture"))


async def verify_google_id_token(id_token: str) -> GoogleIdentity:
    # PyJWKClient does blocking HTTP on a cache miss, so keep it off the event loop.
    return await asyncio.to_thread(_verify_sync, id_token)
