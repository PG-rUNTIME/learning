from urllib.parse import urlencode

from sqlalchemy import select

from app.db.models import Payment, QuizAnswer, User
from app.db.session import session_scope
from app.services import knowledge, payments


def test_chunking_keeps_section_titles():
    pages = knowledge.read_document(__import__("pathlib").Path(__file__).parent / "fixtures" /
                                    "highway_code_sample.md")
    chunks = knowledge.chunk_document(pages)
    assert {c.section for c in chunks} >= {"Traffic circles", "Overtaking", "Speed limits"}
    assert any(c.page == 2 for c in chunks)


async def test_tutor_answers_from_the_highway_code(client, auth):
    headers, *_ = auth
    r = await client.post("/v1/tutor/ask", json={"question": "Who do I give way to at a traffic circle?"},
                          headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "answered"
    assert body["sources"] and body["sources"][0]["section"] == "Traffic circles"


async def test_tutor_refuses_off_topic(client, auth):
    headers, *_ = auth
    r = await client.post("/v1/tutor/ask", json={"question": "Write me a poem about football"}, headers=headers)
    assert r.json()["status"] == "off_topic"


async def test_explain_requires_answering_first(client, auth):
    headers, *_ = auth
    s = (await client.post("/v1/quizzes", json={"mode": "practice", "count": 1}, headers=headers)).json()
    qid = s["current_question"]["id"]
    r = await client.post("/v1/tutor/explain", json={"question_id": qid}, headers=headers)
    assert r.status_code == 409
    await client.post(f"/v1/quizzes/{s['id']}/answers", json={"question_id": qid, "chosen_index": 0},
                      headers=headers)
    r = await client.post("/v1/tutor/explain", json={"question_id": qid, "chosen_index": 0}, headers=headers)
    assert r.status_code == 200 and r.json()["answer"]


# ------------------------------------------------------------------ payments
def _signed(fields: list[tuple[str, str]]) -> str:
    return urlencode(fields + [("hash", payments._sign(fields, "paynow-key"))])


async def test_paynow_flow(client, auth, monkeypatch):
    headers, phone, _ = auth
    captured = {}

    async def fake_post(url, fields, http=None):
        captured["url"], captured["fields"] = url, dict(fields)
        assert payments.verify_signature(fields)  # our request is signed correctly
        return [("status", "Ok"), ("instructions", "Dial *151*2*4# and approve"),
                ("pollurl", "https://www.paynow.co.zw/Interface/CheckPayment/?guid=x"),
                ("paynowreference", "999")]

    monkeypatch.setattr(payments, "_post", fake_post)
    r = await client.post("/v1/payments", json={"plan": "week", "method": "ecocash"}, headers=headers)
    assert r.status_code == 201, r.text
    p = r.json()
    assert captured["url"].endswith("/remotetransaction") and captured["fields"]["method"] == "ecocash"
    assert p["status"] == "sent" and "approve" in p["instructions"]

    body = _signed([("reference", p["reference"]), ("paynowreference", "999"), ("amount", "2.00"),
                    ("status", "Paid"), ("pollurl", "https://x")])
    for _ in range(2):  # Paynow may send the same update twice: the pass is granted once
        r = await client.post("/v1/payments/paynow/result", content=body,
                              headers={"content-type": "application/x-www-form-urlencoded"})
        assert r.status_code == 200
    usage = (await client.get("/v1/me/usage", headers=headers)).json()
    assert usage["has_pass"] is True
    async with session_scope() as db:
        user = (await db.execute(select(User).where(User.phone == phone))).scalar_one()
        pay = (await db.execute(select(Payment).where(Payment.reference == p["reference"]))).scalar_one()
        assert pay.status == "paid" and pay.applied_at is not None
        days = (user.plan_expires_at - pay.applied_at).days
        assert 6 <= days <= 7


async def test_paynow_rejects_bad_signature_and_underpayment(client, auth, monkeypatch):
    headers, *_ = auth

    async def fake_post(url, fields, http=None):
        return [("status", "Ok"), ("pollurl", "https://x"), ("paynowreference", "1")]

    monkeypatch.setattr(payments, "_post", fake_post)
    p = (await client.post("/v1/payments", json={"plan": "month", "method": "web"}, headers=headers)).json()
    forged = urlencode([("reference", p["reference"]), ("amount", "5.00"), ("status", "Paid"), ("hash", "BAD")])
    r = await client.post("/v1/payments/paynow/result", content=forged)
    assert r.status_code == 400
    under = _signed([("reference", p["reference"]), ("amount", "0.50"), ("status", "Paid")])
    await client.post("/v1/payments/paynow/result", content=under)
    assert (await client.get("/v1/me/usage", headers=headers)).json()["has_pass"] is False


# ------------------------------------------------------------------ ops
async def test_health_ready_metrics(client):
    assert (await client.get("/healthz")).json() == {"status": "ok"}
    r = await client.get("/readyz")
    assert r.status_code == 200 and r.json()["checks"]["database"] == "ok"
    assert "http_requests_total" in (await client.get("/metrics")).text


async def test_errors_have_request_ids(client):
    r = await client.get("/v1/quizzes/does-not-exist", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    assert r.json()["error"]["request_id"] == r.headers["x-request-id"]


async def test_admin_models_endpoint_hides_secrets(client):
    r = await client.get("/v1/admin/models", headers={"X-Admin-Key": "admin-test-key"})
    assert r.status_code == 200 and "api_key" not in r.text
    assert r.json()["tutor"][0]["alias"] == "fake"


async def test_answers_are_stored(client, auth):
    async with session_scope() as db:
        assert (await db.execute(select(QuizAnswer).limit(1))).first() is not None
