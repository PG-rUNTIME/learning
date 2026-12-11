"""Paid passes through Paynow (EcoCash / OneMoney / web checkout).

Protocol notes (Paynow "remote" integration):
- Each request/response is form-encoded and signed: SHA512 over the field values in order
  (excluding `hash`) followed by the integration key, upper-case hex.
- Mobile payments go to /interface/remotetransaction, web checkout to /interface/initiatetransaction.
- Paynow POSTs status updates to the result URL and also exposes a poll URL.
Test everything with Paynow's test mode before going live.
"""

from __future__ import annotations

import hashlib
import secrets
from decimal import Decimal
from urllib.parse import parse_qsl

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, NotFound, ServiceUnavailable
from app.db.base import utcnow
from app.db.models import Payment, User
from app.services.entitlements import extend_pass

log = structlog.get_logger(__name__)

PAYNOW_BASE = "https://www.paynow.co.zw/interface"
PAID_STATUSES = {"paid", "awaiting delivery", "delivered"}
FAILED_STATUSES = {"failed", "cancelled", "disputed", "refunded"}
MOBILE_METHODS = {"ecocash", "onemoney"}


def _sign(values: list[tuple[str, str]], key: str) -> str:
    raw = "".join(v for k, v in values if k.lower() != "hash") + key
    return hashlib.sha512(raw.encode("utf-8")).hexdigest().upper()


def verify_signature(pairs: list[tuple[str, str]]) -> bool:
    key = _key()
    given = next((v for k, v in pairs if k.lower() == "hash"), "")
    return bool(given) and secrets.compare_digest(given.upper(), _sign(pairs, key))


def _key() -> str:
    s = get_settings()
    if not (s.paynow_integration_id and s.paynow_integration_key):
        raise ServiceUnavailable("Payments are not configured yet.", code="payments_not_configured")
    return s.paynow_integration_key.get_secret_value()


async def _post(url: str, fields: list[tuple[str, str]], http: httpx.AsyncClient | None = None) -> list[tuple]:
    client = http or httpx.AsyncClient(timeout=20)
    try:
        r = await client.post(url, data=dict(fields))
        r.raise_for_status()
    except httpx.HTTPError as exc:
        log.error("paynow.http_error", error=str(exc)[:300])
        raise ServiceUnavailable("The payment service is not responding. Please try again.") from exc
    finally:
        if http is None:
            await client.aclose()
    pairs = parse_qsl(r.text, keep_blank_values=True)
    status = next((v for k, v in pairs if k.lower() == "status"), "").lower()
    if status == "error":
        msg = next((v for k, v in pairs if k.lower() == "error"), "Payment request rejected")
        raise AppError(f"Payment could not be started: {msg}", code="payment_rejected", status_code=502)
    if not verify_signature(pairs):
        raise ServiceUnavailable("Payment response failed verification.", code="payment_signature")
    return pairs


async def create_payment(db: AsyncSession, user: User, plan: str, method: str, phone: str | None = None,
                         http: httpx.AsyncClient | None = None) -> Payment:
    s = get_settings()
    if plan not in s.plans:
        raise AppError("Unknown plan.", code="invalid_plan", status_code=422)
    method = method.lower()
    if method not in MOBILE_METHODS | {"web"}:
        raise AppError("method must be ecocash, onemoney or web.", code="invalid_method", status_code=422)
    if method in MOBILE_METHODS and not (phone or user.phone):
        raise AppError("Enter the EcoCash or OneMoney number to pay from.", code="phone_required", status_code=422)
    p = s.plans[plan]
    key = _key()
    ref = f"LL-{utcnow():%y%m%d}-{secrets.token_hex(4).upper()}"
    payment = Payment(user_id=user.id, plan=plan, amount=str(p["amount"]), currency=p.get("currency", "USD"),
                      method=method, reference=ref, status="created")
    db.add(payment)
    await db.flush()

    result_url = s.paynow_result_url or f"{s.public_base_url.rstrip('/')}{s.api_prefix}/payments/paynow/result"
    return_url = s.paynow_return_url or f"{s.public_base_url.rstrip('/')}/payment-complete?ref={ref}"
    fields = [("id", s.paynow_integration_id), ("reference", ref), ("amount", str(p["amount"])),
              ("additionalinfo", p.get("label", plan)), ("returnurl", return_url), ("resulturl", result_url),
              ("authemail", s.paynow_auth_email or ""), ("status", "Message")]
    if method in MOBILE_METHODS:
        wallet = phone or user.phone
        if not wallet:
            raise AppError("Enter the EcoCash or OneMoney number to pay from.", code="phone_required",
                           status_code=422)
        fields[7:7] = [("phone", "0" + wallet[-9:]), ("method", method)]
        url = f"{PAYNOW_BASE}/remotetransaction"
    else:
        url = f"{PAYNOW_BASE}/initiatetransaction"
    fields.append(("hash", _sign(fields, key)))

    pairs = dict((k.lower(), v) for k, v in await _post(url, fields, http))
    payment.status = "sent"
    payment.poll_url = pairs.get("pollurl")
    payment.provider_reference = pairs.get("paynowreference")
    payment.raw = {"init": {k: v for k, v in pairs.items() if k != "hash"}}
    log.info("payment.started", ref=ref, plan=plan, method=method)
    return payment


def instructions(payment: Payment) -> dict:
    init = (payment.raw or {}).get("init", {})
    return {"redirect_url": init.get("browserurl"), "instructions": init.get("instructions")}


async def apply_status(db: AsyncSession, payment: Payment, pairs: list[tuple[str, str]]) -> Payment:
    """Update a payment from a verified Paynow status message; grant the pass once when paid."""
    data = {k.lower(): v for k, v in pairs}
    status = data.get("status", "").lower()
    if data.get("reference") and data["reference"] != payment.reference:
        raise AppError("Reference mismatch.", code="payment_mismatch")
    if status in PAID_STATUSES:
        if Decimal(data.get("amount", "0")) < Decimal(payment.amount):
            log.error("payment.amount_mismatch", ref=payment.reference, got=data.get("amount"))
            payment.status = "amount_mismatch"
        else:
            payment.status = "paid"
    elif status in FAILED_STATUSES:
        payment.status = status
    payment.raw = {**(payment.raw or {}), "last_status": {k: v for k, v in data.items() if k != "hash"}}
    if payment.status == "paid" and payment.applied_at is None:
        user = await db.get(User, payment.user_id, with_for_update=True)
        days = int(get_settings().plans[payment.plan]["days"])
        expires = extend_pass(user, days)
        payment.applied_at = utcnow()
        log.info("payment.applied", ref=payment.reference, user=user.id, expires=str(expires))
    await db.flush()
    return payment


async def handle_result_callback(db: AsyncSession, body: str) -> None:
    pairs = parse_qsl(body, keep_blank_values=True)
    if not verify_signature(pairs):
        raise AppError("Invalid signature.", code="invalid_signature", status_code=400)
    ref = dict((k.lower(), v) for k, v in pairs).get("reference")
    payment = (await db.execute(select(Payment).where(Payment.reference == ref).with_for_update())
               ).scalar_one_or_none()
    if payment is None:
        raise NotFound("Unknown payment.")
    await apply_status(db, payment, pairs)


async def refresh_status(db: AsyncSession, payment: Payment, http: httpx.AsyncClient | None = None) -> Payment:
    if payment.status in {"paid"} | FAILED_STATUSES or not payment.poll_url:
        return payment
    pairs = await _post(payment.poll_url, [], http)
    return await apply_status(db, payment, pairs)
