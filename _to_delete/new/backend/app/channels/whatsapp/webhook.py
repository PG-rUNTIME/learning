"""WhatsApp Cloud API webhook: subscription handshake and inbound messages."""

from __future__ import annotations

import hashlib
import hmac

import structlog
from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Forbidden, NotFound
from app.db.models import ProcessedEvent
from app.db.session import get_db
from app import tasks

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


def _enabled():
    if not get_settings().whatsapp_enabled:
        raise NotFound("WhatsApp is not enabled.")


@router.get("/webhook", dependencies=[Depends(_enabled)])
async def verify(mode: str = Query(alias="hub.mode"), token: str = Query(alias="hub.verify_token"),
                 challenge: str = Query(alias="hub.challenge")):
    expected = get_settings().whatsapp_verify_token
    if mode == "subscribe" and expected and hmac.compare_digest(token, expected.get_secret_value()):
        return Response(content=challenge, media_type="text/plain")
    raise Forbidden("Verification failed.")


def _valid_signature(body: bytes, header: str | None) -> bool:
    secret = get_settings().whatsapp_app_secret
    if not secret or not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.removeprefix("sha256="), digest)


@router.post("/webhook", dependencies=[Depends(_enabled)])
async def receive(request: Request, db: AsyncSession = Depends(get_db)):
    body = await request.body()
    if not _valid_signature(body, request.headers.get("X-Hub-Signature-256")):
        log.warning("whatsapp.bad_signature")
        raise Forbidden("Invalid signature.")
    payload = await request.json()
    queued = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for status in value.get("statuses", []):
                if status.get("status") == "failed":
                    log.warning("whatsapp.delivery_failed", errors=status.get("errors"))
            for msg in value.get("messages", []):
                # Meta retries webhooks; store each message id once so it's handled once.
                try:
                    async with db.begin_nested():
                        db.add(ProcessedEvent(id=f"wa:{msg['id']}", source="whatsapp"))
                except IntegrityError:
                    continue
                await db.commit()
                await tasks.enqueue("handle_whatsapp_message", msg, names.get(msg.get("from")),
                                    job_id=f"wa:{msg['id']}")
                queued += 1
    # Always answer 200 quickly, or Meta will retry and eventually disable the webhook.
    return {"ok": True, "queued": queued}
