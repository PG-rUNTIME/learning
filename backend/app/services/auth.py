"""Phone-number sign-in with one-time codes, and token refresh/rotation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from sqlalchemy.exc import IntegrityError

from app.core.errors import Conflict, Forbidden, NotFound, Unauthorized
from app.core.ratelimit import get_limiter
from app.core.security import (create_access_token, create_refresh_token, decode_token, generate_otp,
                               hash_otp, normalize_phone, verify_otp_hash)
from app.db.base import new_id, utcnow
from app.db.models import OtpCode, RefreshToken, User
from app.services.otp_delivery import send_otp
from app.services.passwords import check_password_rules, hash_password, verify_password


REUSE_GRACE_SECONDS = 30  # a just-rotated refresh token may be reused this long (parallel requests)


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int
    user: User


def _require_phone_login() -> None:
    if not get_settings().phone_login_enabled:
        raise NotFound("Phone sign-in is turned off. Please sign in with Google.", code="phone_login_disabled")


async def google_sign_in(db: AsyncSession, id_token: str, user_agent: str | None = None) -> TokenPair:
    """Sign in (or sign up) with a verified Google account and issue our own tokens."""
    from app.services.google_auth import verify_google_id_token

    ident = await verify_google_id_token(id_token)
    user = (await db.execute(select(User).where(User.google_sub == ident.sub))).scalar_one_or_none()
    if user is None:
        # Same email signed in before with a different Google id (rare): link rather than duplicate.
        user = (await db.execute(select(User).where(User.email == ident.email))).scalar_one_or_none()
    if user is None:
        user = User(google_sub=ident.sub, email=ident.email, name=ident.name, avatar_url=ident.picture,
                    email_verified=True)
        db.add(user)
        await db.flush()
    else:
        if not user.email_verified and user.password_hash:
            # Someone registered this email with a password before its owner proved it was theirs.
            # The owner now has: remove that password and end its sessions so nobody else keeps access.
            user.password_hash = None
            await _revoke_all(db, user.id)
        user.email_verified = True
        user.google_sub = user.google_sub or ident.sub
        user.email = ident.email
        user.name = user.name or ident.name
        user.avatar_url = ident.picture or user.avatar_url
    if not user.is_active:
        raise Unauthorized("This account is disabled.", code="account_disabled")
    if ident.email in get_settings().admin_emails:
        user.is_admin = True
    user.last_seen_at = utcnow()
    return await issue_tokens(db, user, user_agent)


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


def _check_domain(email: str) -> None:
    domains = get_settings().allowed_email_domains
    if domains and email.rsplit("@", 1)[-1] not in domains:
        raise Forbidden(f"Please use a {' or '.join('@' + d for d in domains)} address.",
                        code="email_domain_not_allowed")


def _require_password_login() -> None:
    if not get_settings().password_login_enabled:
        raise NotFound("Email and password sign-in is turned off.", code="password_login_disabled")


async def _revoke_all(db: AsyncSession, user_id: str) -> None:
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
                     .values(revoked_at=utcnow(), revoked_reason="revoked"))
    # tokens rotated moments ago would otherwise still be usable inside the reuse grace window
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_reason == "rotated")
                     .values(revoked_reason="revoked"))


async def register(db: AsyncSession, raw_email: str, password: str, name: str | None, client_ip: str | None,
                   user_agent: str | None = None) -> TokenPair:
    """Create an email + password account and sign it in."""
    _require_password_login()
    email = normalize_email(raw_email)
    if client_ip:
        await get_limiter().enforce(f"register:ip:{client_ip}", 20, 3600,
                                    "Too many new accounts from this network. Try again later.")
    _check_domain(email)
    check_password_rules(password, email)
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        raise Conflict("An account with this email already exists. Sign in instead.", code="email_taken")
    user = User(email=email, name=(name or "").strip()[:120] or None, password_hash=hash_password(password))
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as exc:  # two sign-ups for the same email at the same moment
        raise Conflict("An account with this email already exists. Sign in instead.", code="email_taken") from exc
    user.last_seen_at = utcnow()
    return await issue_tokens(db, user, user_agent)


async def password_login(db: AsyncSession, raw_email: str, password: str, client_ip: str | None,
                         user_agent: str | None = None) -> TokenPair:
    _require_password_login()
    email = normalize_email(raw_email)
    limiter = get_limiter()
    await limiter.enforce(f"login:email:{email}", 10, 900,
                          "Too many sign-in attempts for this account. Wait 15 minutes and try again.")
    if client_ip:
        await limiter.enforce(f"login:ip:{client_ip}", 60, 900, "Too many sign-in attempts. Try again later.")
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    ok, rehash = verify_password(password, user.password_hash if user else None)
    if not ok or user is None:
        raise Unauthorized("Wrong email or password.", code="invalid_credentials")
    if not user.is_active:
        raise Unauthorized("This account is disabled.", code="account_disabled")
    if rehash:
        user.password_hash = hash_password(password)
    user.last_seen_at = utcnow()
    return await issue_tokens(db, user, user_agent)


async def change_password(db: AsyncSession, user: User, current: str | None, new: str,
                          user_agent: str | None = None) -> TokenPair:
    """Change (or, for Google-only accounts, add) a password. Signs out every other session."""
    if user.password_hash:
        ok, _ = verify_password(current or "", user.password_hash)
        if not ok:
            raise Unauthorized("Your current password is wrong.", code="wrong_password")
    check_password_rules(new, user.email)
    user.password_hash = hash_password(new)
    await _revoke_all(db, user.id)
    return await issue_tokens(db, user, user_agent)


async def set_password_admin(db: AsyncSession, raw_email: str, new: str) -> User:
    """For an admin resetting a forgotten password (CLI)."""
    email = normalize_email(raw_email)
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        raise NotFound(f"No account for {email}.")
    check_password_rules(new, email)
    user.password_hash = hash_password(new)
    await _revoke_all(db, user.id)
    return user


async def request_code(db: AsyncSession, raw_phone: str, client_ip: str | None) -> str:
    _require_phone_login()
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
    _require_phone_login()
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
    if (stored.revoked_at is not None and stored.revoked_reason == "rotated"
            and (utcnow() - stored.revoked_at).total_seconds() <= REUSE_GRACE_SECONDS):
        # Two requests from the same browser refreshed at the same moment: not theft.
        user = await db.get(User, stored.user_id)
        if user is None or not user.is_active:
            raise Unauthorized("Invalid session.", code="invalid_token")
        return await issue_tokens(db, user, user_agent)
    if stored.revoked_at is not None:
        # A revoked token being reused later suggests theft: end every session for this user.
        await _revoke_all(db, stored.user_id)
        await db.commit()
        raise Unauthorized("Session ended for security reasons. Please sign in again.", code="token_reused")
    stored.revoked_at = utcnow()
    stored.revoked_reason = "rotated"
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
    if stored and (stored.revoked_at is None or stored.revoked_reason == "rotated"):
        stored.revoked_at = stored.revoked_at or utcnow()
        stored.revoked_reason = "revoked"
