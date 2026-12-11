"""Shared request dependencies: current user, admin access, rate limits."""

from __future__ import annotations

import hmac

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Forbidden, Unauthorized
from app.core.ratelimit import get_limiter
from app.core.security import decode_token
from app.db.base import utcnow
from app.db.models import User
from app.db.session import get_db

bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str:
    """Caller's IP. X-Forwarded-For is only trusted behind your own proxy (TRUST_PROXY_HEADERS=true);
    X-Client-IP only from the web app, which proves itself with WEB_PROXY_SECRET."""
    s = get_settings()
    secret = request.headers.get("x-web-proxy-secret")
    if s.web_proxy_secret and secret and hmac.compare_digest(secret, s.web_proxy_secret):
        ip = (request.headers.get("x-client-ip") or "").strip()
        if ip:
            return ip[:64]
    fwd = request.headers.get("x-forwarded-for")
    if fwd and get_settings().trust_proxy_headers:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                       db: AsyncSession = Depends(get_db)) -> User:
    if creds is None:
        raise Unauthorized("Sign in required.")
    payload = decode_token(creds.credentials, "access")
    user = await db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise Unauthorized("Invalid session.", code="invalid_token")
    now = utcnow()
    if not user.last_seen_at or (now - user.last_seen_at).total_seconds() > 300:
        user.last_seen_at = now
    await get_limiter().enforce(f"user:{user.id}", get_settings().rate_limit_per_minute, 60)
    return user


async def require_admin(x_admin_key: str | None = Header(default=None),
                        creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                        db: AsyncSession = Depends(get_db)) -> None:
    """Admin access: either the X-Admin-Key header or a signed-in user marked as admin."""
    key = get_settings().admin_api_key
    if x_admin_key and key and hmac.compare_digest(x_admin_key, key.get_secret_value()):
        return
    if creds is not None:
        payload = decode_token(creds.credentials, "access")
        user = await db.get(User, payload["sub"])
        if user and user.is_admin and user.is_active:
            return
    raise Forbidden("Admin access required.")


async def tutor_rate_limit(user: User = Depends(current_user)) -> User:
    await get_limiter().enforce(f"tutor:{user.id}", get_settings().tutor_requests_per_minute, 60,
                                "You're asking very quickly. Please wait a moment.")
    return user
