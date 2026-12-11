from sqlalchemy import select

from app.db.models import Question
from app.db.session import session_scope


async def _answer_key():
    async with session_scope() as db:
        return {q.id: q.answer_index for q in (await db.execute(select(Question))).scalars()}


async def test_flagged_questions_are_held_as_drafts(client):
    r = await client.get("/v1/admin/questions?status=draft", headers={"X-Admin-Key": "admin-test-key"})
    assert r.status_code == 200
    assert r.json() and all(q["needs_review"] for q in r.json())
    assert (await client.get("/v1/admin/questions")).status_code == 403


async def test_topics_list(client):
    r = await client.get("/v1/topics")
    assert r.status_code == 200 and sum(t["questions"] for t in r.json()) > 0


async def test_practice_round(client, auth):
    headers, *_ = auth
    key = await _answer_key()
    r = await client.post("/v1/quizzes", json={"mode": "practice", "count": 3}, headers=headers)
    assert r.status_code == 201, r.text
    s = r.json()
    q = s["current_question"]
    assert "answer_index" not in q and q["options"]
    # right answer
    r = await client.post(f"/v1/quizzes/{s['id']}/answers",
                          json={"question_id": q["id"], "chosen_index": key[q["id"]]}, headers=headers)
    out = r.json()
    assert out["correct"] is True and out["correct_index"] == key[q["id"]]
    # answering twice is refused
    r = await client.post(f"/v1/quizzes/{s['id']}/answers",
                          json={"question_id": q["id"], "chosen_index": 0}, headers=headers)
    assert r.status_code == 409
    # wrong answer
    q2 = out["next_question"]
    wrong = (key[q2["id"]] + 1) % len(q2["options"])
    out = (await client.post(f"/v1/quizzes/{s['id']}/answers",
                             json={"question_id": q2["id"], "chosen_index": wrong}, headers=headers)).json()
    assert out["correct"] is False
    q3 = out["next_question"]
    out = (await client.post(f"/v1/quizzes/{s['id']}/answers",
                             json={"question_id": q3["id"], "chosen_index": key[q3["id"]]}, headers=headers)).json()
    assert out["finished"] is True
    res = (await client.get(f"/v1/quizzes/{s['id']}/results", headers=headers)).json()
    assert res["score"] == 2 and res["total"] == 3

    # the mistake shows up in review mode
    r = await client.post("/v1/quizzes", json={"mode": "review"}, headers=headers)
    assert r.status_code == 201 and r.json()["current_question"]["id"] == q2["id"]

    prog = (await client.get("/v1/me/progress", headers=headers)).json()
    assert prog["answered"] == 3 and prog["correct"] == 2


async def test_mock_test_hides_answers_until_the_end(client, auth):
    headers, *_ = auth
    key = await _answer_key()
    s = (await client.post("/v1/quizzes", json={"mode": "mock"}, headers=headers)).json()
    assert s["total"] == 5 and s["expires_at"] and s["score"] is None
    q = s["current_question"]
    for _ in range(5):
        out = (await client.post(f"/v1/quizzes/{s['id']}/answers",
                                 json={"question_id": q["id"], "chosen_index": key[q["id"]]},
                                 headers=headers)).json()
        assert out["correct"] is None and out["correct_index"] is None
        q = out["next_question"]
    assert out["finished"]
    res = (await client.get(f"/v1/quizzes/{s['id']}/results", headers=headers)).json()
    assert res["score"] == 5 and res["passed"] is True


async def test_unanswered_mock_counts_as_fail_when_finished_early(client, auth):
    headers, *_ = auth
    s = (await client.post("/v1/quizzes", json={"mode": "mock"}, headers=headers)).json()
    res = (await client.post(f"/v1/quizzes/{s['id']}/finish", headers=headers)).json()
    assert res["score"] == 0 and res["passed"] is False


async def test_other_users_cannot_see_my_quiz(client, auth, monkeypatch):
    headers, *_ = auth
    s = (await client.post("/v1/quizzes", json={"mode": "practice"}, headers=headers)).json()
    codes = {}

    async def capture(phone, code):
        codes[phone] = code

    monkeypatch.setattr("app.services.auth.send_otp", capture)
    p = (await client.post("/v1/auth/request-code", json={"phone": "0718888888"})).json()["phone"]
    tok = (await client.post("/v1/auth/verify-code", json={"phone": p, "code": codes[p]})).json()
    r = await client.get(f"/v1/quizzes/{s['id']}", headers={"Authorization": f"Bearer {tok['access_token']}"})
    assert r.status_code == 404


async def test_free_tier_limit_returns_402(client, auth, monkeypatch):
    headers, *_ = auth
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "free_questions_per_day", 1)
    key = await _answer_key()
    s = (await client.post("/v1/quizzes", json={"mode": "practice", "count": 2}, headers=headers)).json()
    q = s["current_question"]
    r = await client.post(f"/v1/quizzes/{s['id']}/answers",
                          json={"question_id": q["id"], "chosen_index": key[q["id"]]}, headers=headers)
    assert r.status_code == 200
    q2 = r.json()["next_question"]
    r = await client.post(f"/v1/quizzes/{s['id']}/answers",
                          json={"question_id": q2["id"], "chosen_index": 0}, headers=headers)
    assert r.status_code == 402 and r.json()["error"]["code"] == "upgrade_required"


async def test_admin_edit_question(client):
    h = {"X-Admin-Key": "admin-test-key"}
    q = (await client.get("/v1/admin/questions?status=draft", headers=h)).json()[0]
    r = await client.patch(f"/v1/admin/questions/{q['id']}", headers=h,
                           json={"answer_index": 0, "status": "active", "needs_review": False,
                                 "explanation": "Checked against the highway code."})
    assert r.status_code == 200 and r.json()["status"] == "active"
    r = await client.patch(f"/v1/admin/questions/{q['id']}", headers=h, json={"answer_index": 9})
    assert r.status_code == 422


async def test_question_pictures_are_served(client):
    r = await client.get("/media/questions/q001.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
