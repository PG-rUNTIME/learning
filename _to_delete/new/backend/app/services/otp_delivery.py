"""Sends one-time sign-in codes by console (development), WhatsApp or SMS."""

from __future__ import annotations

import httpx
import structlog

from app.core import metrics
from app.core.config import get_settings
from app.core.errors import ServiceUnavailable

log = structlog.get_logger(__name__)


async def send_otp(phone: str, code: str) -> None:
    s = get_settings()
    provider = s.otp_provider
    try:
        if provider == "console":
            if s.is_production:
                raise ServiceUnavailable("Sign-in codes are not configured.", code="otp_not_configured")
            log.warning("otp.console", phone=phone, code=code, note="development only")
        elif provider == "whatsapp":
            from app.channels.whatsapp.client import get_whatsapp_client

            await get_whatsapp_client().send_otp_template(phone, code)
        elif provider == "twilio_sms":
            await _send_twilio(phone, code)
        metrics.OTP_SENT.labels(provider=provider, outcome="ok").inc()
    except ServiceUnavailable:
        raise
    except Exception as exc:
        metrics.OTP_SENT.labels(provider=provider, outcome="error").inc()
        log.error("otp.send_failed", provider=provider, error=str(exc)[:300])
        raise ServiceUnavailable("We couldn't send your code. Please try again shortly.",
                                 code="otp_send_failed") from exc


async def _send_twilio(phone: str, code: str) -> None:
    s = get_settings()
    if not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_from_number):
        raise RuntimeError("Twilio settings are incomplete")
    url = f"https://api.twilio.com/2010-04-01/Accounts/{s.twilio_account_sid}/Messages.json"
    async with httpx.AsyncClient(timeout=10) as http:
        r = await http.post(url, auth=(s.twilio_account_sid, s.twilio_auth_token.get_secret_value()),
                            data={"To": f"+{phone}", "From": s.twilio_from_number,
                                  "Body": f"Your {s.app_name} code is {code}. It expires in "
                                          f"{s.otp_ttl_seconds // 60} minutes."})
        r.raise_for_status()
