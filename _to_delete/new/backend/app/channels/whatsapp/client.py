"""Thin client for the WhatsApp Cloud API (Graph API)."""

from __future__ import annotations

import asyncio

import httpx
import structlog

from app.core import metrics
from app.core.config import get_settings

log = structlog.get_logger(__name__)

MAX_BUTTON_TITLE = 20  # WhatsApp limit for reply-button titles
MAX_BODY = 1024  # limit for interactive message bodies
MAX_TEXT = 4096


class WhatsAppError(RuntimeError):
    pass


class WhatsAppClient:
    def __init__(self, http: httpx.AsyncClient | None = None):
        s = get_settings()
        self.phone_number_id = s.whatsapp_phone_number_id
        token = s.whatsapp_access_token.get_secret_value() if s.whatsapp_access_token else ""
        self.base = f"https://graph.facebook.com/{s.whatsapp_api_version}"
        self._http = http or httpx.AsyncClient(
            timeout=httpx.Timeout(15, connect=5), headers={"Authorization": f"Bearer {token}"}
        )

    async def _post(self, path: str, payload: dict, kind: str) -> dict:
        url = f"{self.base}/{path}"
        for attempt in range(3):
            try:
                r = await self._http.post(url, json=payload)
            except httpx.TransportError as exc:
                log.warning("whatsapp.transport_error", attempt=attempt + 1, error=str(exc))
                await asyncio.sleep(0.5 * 2 ** attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                log.warning("whatsapp.retryable_status", status=r.status_code, attempt=attempt + 1)
                await asyncio.sleep(0.5 * 2 ** attempt)
                continue
            if r.status_code >= 400:
                metrics.WHATSAPP_MESSAGES.labels(direction="out", kind=f"{kind}_error").inc()
                raise WhatsAppError(f"WhatsApp API {r.status_code}: {r.text[:500]}")
            metrics.WHATSAPP_MESSAGES.labels(direction="out", kind=kind).inc()
            return r.json()
        metrics.WHATSAPP_MESSAGES.labels(direction="out", kind=f"{kind}_error").inc()
        raise WhatsAppError("WhatsApp API unreachable after retries")

    async def _message(self, to: str, body: dict, kind: str) -> dict:
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, **body}
        return await self._post(f"{self.phone_number_id}/messages", payload, kind)

    # ------------------------------------------------------------------ public API
    async def send_text(self, to: str, text: str) -> None:
        for chunk in split_text(text, MAX_TEXT):
            await self._message(to, {"type": "text", "text": {"body": chunk, "preview_url": False}}, "text")

    async def send_image(self, to: str, image_url: str, caption: str | None = None) -> None:
        image = {"link": image_url}
        if caption:
            image["caption"] = caption[:1024]
        await self._message(to, {"type": "image", "image": image}, "image")

    async def send_buttons(self, to: str, body: str, buttons: list[tuple[str, str]],
                           image_url: str | None = None, footer: str | None = None) -> None:
        """Up to 3 reply buttons, optionally with a picture on top. buttons = [(id, title), ...]."""
        interactive: dict = {
            "type": "button",
            "body": {"text": body[:MAX_BODY]},
            "action": {"buttons": [{"type": "reply", "reply": {"id": bid, "title": title[:MAX_BUTTON_TITLE]}}
                                   for bid, title in buttons[:3]]},
        }
        if image_url:
            interactive["header"] = {"type": "image", "image": {"link": image_url}}
        if footer:
            interactive["footer"] = {"text": footer[:60]}
        await self._message(to, {"type": "interactive", "interactive": interactive}, "buttons")

    async def send_list(self, to: str, body: str, button: str, rows: list[tuple[str, str, str]],
                        section_title: str = "Options") -> None:
        """A menu of up to 10 rows. rows = [(id, title, description), ...]."""
        interactive = {
            "type": "list",
            "body": {"text": body[:MAX_BODY]},
            "action": {"button": button[:20], "sections": [{
                "title": section_title[:24],
                "rows": [{"id": rid, "title": t[:24], "description": d[:72]} for rid, t, d in rows[:10]],
            }]},
        }
        await self._message(to, {"type": "interactive", "interactive": interactive}, "list")

    async def send_otp_template(self, to: str, code: str) -> None:
        s = get_settings()
        template = {
            "name": s.whatsapp_otp_template,
            "language": {"code": s.whatsapp_template_language},
            "components": [
                {"type": "body", "parameters": [{"type": "text", "text": code}]},
                {"type": "button", "sub_type": "url", "index": "0", "parameters": [{"type": "text", "text": code}]},
            ],
        }
        await self._message(to, {"type": "template", "template": template}, "otp")

    async def mark_read(self, message_id: str) -> None:
        try:
            await self._post(f"{self.phone_number_id}/messages",
                             {"messaging_product": "whatsapp", "status": "read", "message_id": message_id}, "read")
        except WhatsAppError as exc:  # non-critical
            log.info("whatsapp.mark_read_failed", error=str(exc)[:200])

    async def aclose(self) -> None:
        await self._http.aclose()


def split_text(text: str, limit: int) -> list[str]:
    """Split long text on paragraph/line boundaries so each part fits WhatsApp's limit."""
    if len(text) <= limit:
        return [text]
    parts, current = [], ""
    for para in text.split("\n"):
        while len(para) > limit:
            parts.append(para[:limit])
            para = para[limit:]
        if len(current) + len(para) + 1 > limit:
            parts.append(current)
            current = para
        else:
            current = f"{current}\n{para}" if current else para
    if current:
        parts.append(current)
    return parts


_client: WhatsAppClient | None = None


def get_whatsapp_client() -> WhatsAppClient:
    global _client
    if _client is None:
        _client = WhatsAppClient()
    return _client


def set_whatsapp_client(client: WhatsAppClient | None) -> None:
    """Swap the client (used by tests)."""
    global _client
    _client = client
