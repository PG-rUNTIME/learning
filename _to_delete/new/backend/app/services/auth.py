"""Phone-number sign-in with one-time codes, and token refresh/rotation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Unauthorized
from app.core.ratelimit import get_limiter
from app.core.security import (create_access_token, create_refresh_token, decode_token, generate_otp,
                               hash_otp, normalize_phone, verify_otp_hash)
from app.db.base import new_id, utcnow
from app.db.models import OtpCode, RefreshToken, User
from app.services.otp_delivery import send_otp


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int
    user: User


async def request_code(db: AsyncSession, raw_phone: str, client_ip: str | None) -> str:
    s = get_settings()
    phone = normalize_phone(raw_phone)
    limiter = get_limiter()
    await limiter.enforce(f"otp:phone:{phone}", s.otp_requests_per_hour, 3600,
                          "Too many codes requested for this number. Try again later.")
    if client_ip:
        await limiter.enforce(f"otp:ip:{client_ip}", s.otp_requests_per_hour * 4, 3600)
    # Invalidate earlier unused codes for this number
    await db.execute(update(OtpCode).where(OtpCode.phone == phone, OtpCode.consumed_at.is_(None))
                     .values(consumed_at=utcnow()))
    code = generate_otp()
    db.add(OtpCode(phone=phone, code_hash=hash_otp(phone, code),
                   expires_at=utcnow() + timedelta(seconds=s.otp_ttl_seconds)))
    await db.flush()
    await send_otp(phone, code)
    return phone


async def get_or_create_user(db: AsyncSession, phone: str) -> User:
    user = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
    if user is None:
        user = User(phone=phone)
        db.add(user)
        await db.flush()
    return user


async def verify_code(db: AsyncSession, raw_phone: str, code: str, user_agent: str | None = None) -> TokenPair:
    s = get_settings()
    phone = normalize_phone(raw_phone)
    otp = (await db.execute(
        select(OtpCode).where(OtpCode.phone == phone, OtpCode.consumed_at.is_(None))
        .order_by(OtpCode.created_at.desc()).limit(1).with_for_update()
    )).scalar_one_or_none()
    bad = Unauthorized("That code is wrong or has expired. Request a new one.", code="invalid_code")
    if otp is None or otp.expires_at < utcnow():
        raise bad
    if otp.attempts >= s.otp_max_attempts:
        otp.consumed_at = utcnow()
        await db.commit()
        raise bad
    if not verify_otp_hash(phone, code.strip(), otp.code_hash):
        otp.attempts += 1
        await db.commit()  # keep the attempt count even though we raise
        raise bad
    otp.consumed_at = utcnow()
    user = await get_or_create_user(db, phone)
    if not user.is_active:
        raise Unauthorized("This account is disabled.", code="account_disabled")
    user.last_seen_at = utcnow()
    return await issue_tokens(db, user, user_agent)


async def issue_tokens(db: AsyncSession, user: User, user_agent: str | None = None) -> TokenPair:
    s = get_settings()
    token_id = new_id()
    db.add(RefreshToken(id=token_id, user_id=user.id, user_agent=(user_agent or "")[:255],
                        expires_at=utcnow() + timedelta(days=s.refresh_token_days)))
    await db.flush()
    return TokenPair(access_token=create_access_token(user.id, is_admin=user.is_admin),
                     refresh_token=create_refresh_token(user.id, token_id),
                     expires_in=s.access_token_minutes * 60, user=user)


async def refresh(db: AsyncSession, refresh_token: str, user_agent: str | None = None) -> TokenPair:
    payload = decode_token(refresh_token, "refresh")
    stored = await db.get(RefreshToken, payload["jti"], with_for_update=True)
    if stored is None or stored.user_id != payload["sub"]:
        raise Unauthorized("Invalid session.", code="invalid_token")
    if stored.revoked_at is not None:
        # A revoked token being reused suggests theft: end every session for this user.
        await db.execute(update(RefreshToken).where(RefreshToken.user_id == stored.user_id,
                                                    RefreshToken.revoked_at.is_(None))
                         .values(revoked_at=utcnow()))
        await db.commit()
        raise Unauthorized("Session ended for security reasons. Please sign in again.", code="token_reused")
    stored.revoked_at = utcnow()
    user = await db.get(User, stored.user_id)
    if user is None or not user.is_active:
        raise Unauthorized("Invalid session.", code="invalid_token")
    return await issue_tokens(db, user, user_agent)


async def logout(db: AsyncSession, refresh_token: str) -> None:
    try:
        payload = decode_token(refresh_token, "refresh")
    except Unauthorized:
        return
    stored = await db.get(RefreshToken, payload["jti"])
    if stored and stored.revoked_at is None:
        stored.revoked_at = utcnow()
