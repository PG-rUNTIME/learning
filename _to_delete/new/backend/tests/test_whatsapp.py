import hashlib
import hmac
import json

from sqlalchemy import select

from app import tasks
from app.db.models import Question
from app.db.session import session_scope


def _sign(body: bytes) -> str:
    return "sha256=" + hmac.new(b"wa-secret", body, hashlib.sha256).hexdigest()


def _payload(phone: str, msg_id: str, message: dict) -> bytes:
    return json.dumps({"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages",
        "value": {"messaging_product": "whatsapp", "contacts": [{"wa_id": phone, "profile": {"name": "Tendai M"}}],
                  "messages": [{"from": phone, "id": msg_id, "timestamp": "1", **message}]}}]}]}).encode()


async def _send(client, phone, msg_id, message):
    body = _payload(phone, msg_id, message)
    r = await client.post("/v1/whatsapp/webhook", content=body,
                          headers={"X-Hub-Signature-256": _sign(body), "content-type": "application/json"})
    await tasks.drain()
    return r


def _button(btn_id):
    return {"type": "interactive", "interactive": {"type": "button_reply", "button_reply": {"id": btn_id, "title": "x"}}}


async def test_verify_handshake(client):
    r = await client.get("/v1/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "wa-verify",
                                                         "hub.challenge": "42"})
    assert r.status_code == 200 and r.text == "42"
    r = await client.get("/v1/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                                         "hub.challenge": "42"})
    assert r.status_code == 403


async def test_rejects_unsigned_webhook(client, fake_wa):
    body = _payload("263770000001", "wamid.bad", {"type": "text", "text": {"body": "hi"}})
    r = await client.post("/v1/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=00"})
    assert r.status_code == 403 and not fake_wa.sent


async def test_greeting_shows_menu_and_duplicates_are_ignored(client, fake_wa):
    phone = "263770000002"
    r = await _send(client, phone, "wamid.1", {"type": "text", "text": {"body": "Hi"}})
    assert r.json()["queued"] == 1
    menu = fake_wa.last("list")
    assert "Tendai" in menu["interactive"]["body"]["text"]
    n = len(fake_wa.sent)
    r = await _send(client, phone, "wamid.1", {"type": "text", "text": {"body": "Hi"}})  # Meta retry
    assert r.json()["queued"] == 0 and len(fake_wa.sent) == n


async def test_practice_question_with_picture_buttons_and_feedback(client, fake_wa):
    phone = "263770000003"
    await _send(client, phone, "wamid.10", _button("practice"))
    await _send(client, phone, "wamid.11", {"type": "interactive", "interactive": {
        "type": "list_reply", "list_reply": {"id": "topic:right_of_way", "title": "x"}}})
    q_msg = fake_wa.last("buttons")["interactive"]
    assert "Question 1 of" in q_msg["body"]["text"]
    btn = q_msg["action"]["buttons"][0]["reply"]["id"]  # ans:<session>:<qid>:0
    _, session_id, qid, _ = btn.split(":")
    async with session_scope() as db:
        q = (await db.execute(select(Question).where(Question.id == qid))).scalar_one()
    if q.image_path:
        assert q_msg["header"]["image"]["link"] == f"https://api.example.test/media/{q.image_path}"
    else:
        assert "header" not in q_msg
    await _send(client, phone, "wamid.12", _button(f"ans:{session_id}:{qid}:{q.answer_index}"))
    fb = fake_wa.last("buttons")["interactive"]
    assert fb["body"]["text"].startswith("✅")
    # tapping the same answer button again does nothing
    n = len(fake_wa.sent)
    await _send(client, phone, "wamid.13", _button(f"ans:{session_id}:{qid}:{q.answer_index}"))
    assert len(fake_wa.sent) == n
    # typed answers work too
    await _send(client, phone, "wamid.14", _button(f"next:{session_id}"))
    await _send(client, phone, "wamid.15", {"type": "text", "text": {"body": "b"}})
    assert fake_wa.last("buttons")["interactive"]["body"]["text"][0] in "✅❌"


async def test_free_text_goes_to_tutor(client, fake_wa):
    await _send(client, "263770000004", "wamid.20",
                {"type": "text", "text": {"body": "What should I do when overtaking near a corner?"}})
    reply = fake_wa.last("buttons")["interactive"]["body"]["text"]
    assert reply.startswith("[fake answer]")
