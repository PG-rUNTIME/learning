import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from app.db.base import utcnow
from app.db.models import Question, QuizSession, User
from app.db.session import session_scope
from app.services.course import import_course
from app.services.course_builder import LessonSource, _match_section, validate

TEXT = ("Upon approaching an intersection, you must give precedence to vehicles approaching you on a road to "
        "your right, unless the intersection is controlled by a STOP or YIELD sign.")


def _lesson(lid, mid, title):
    return {
        "id": lid, "module_id": mid, "title": title, "summary": f"About {title}.",
        "sections": ["2.8 Yielding precedence"],
        "scenes": [
            {"type": "title", "heading": title, "narration": "Welcome.", "audio": f"lessons/{lid}/a.mp3",
             "duration": 3.5},
            {"type": "signs", "heading": "Signs", "signs": ["r1-stop-sign"], "narration": "This is a stop sign.",
             "duration": 4},
            {"type": "scenario", "preset": "crossroads_yield_right", "caption": "Yield right", "narration": "Yield.",
             "duration": 5},
            {"type": "question", "question": "Who goes first?", "options": ["Right", "Left", "Fastest"],
             "answer_index": 0, "narration": "Think.", "reveal_narration": "From the right.", "duration": 2,
             "reveal_audio": f"lessons/{lid}/b.mp3", "reveal_duration": 2},
            {"type": "exam", "question_id": "q001", "narration": "A real test question.", "duration": 4},
            {"type": "exam", "question_id": "q999-missing", "narration": "Gone.", "duration": 4},
            {"type": "sign_focus", "sign": "r1-stop-sign", "facts": ["Stop completely"], "narration": "n", "duration": 3},
            {"type": "recap", "items": ["Yield to the right"], "narration": "Remember.", "duration": 3},
        ],
        "checks": [{"question": "Who goes first?", "options": ["Right", "Left", "Fastest"], "answer_index": 0,
                    "why": "The code says so.", "section": "2.8 Yielding precedence"}],
        "flashcards": [{"front": "Stop sign?", "back": "Stop completely.", "sign": "r1-stop-sign"}],
    }


@pytest.fixture
async def course(tmp_path: Path, app):
    content = tmp_path / "content"
    (content / "lessons").mkdir(parents=True)
    (content / "audio" / "l0101").mkdir(parents=True)
    (content / "audio" / "l0101" / "a.mp3").write_bytes(b"ID3fake")
    modules = []
    for i in range(1, 5):
        mid, lid = f"m0{i}", f"l0{i}01"
        modules.append({"id": mid, "title": f"Module {i}", "summary": "s", "lessons": [{"id": lid, "title": f"Lesson {i}", "sections": ["2.8 "]}]})
        (content / "lessons" / f"{lid}.json").write_text(json.dumps(_lesson(lid, mid, f"Lesson {i}")))
    import yaml

    (content / "course_outline.yml").write_text(yaml.safe_dump({"modules": modules}))
    grounding = {}
    for n in range(1, 44):
        qid = f"q{n:03d}"
        grounding[qid] = {"format": ["sign", "scenario", "text"][n % 3], "sign_id": None,
                          "lesson_id": f"l0{(n % 4) + 1}01", "sections": ["2.8 Yielding precedence"],
                          "explanation": f"Grounded explanation {qid}.", "quote": TEXT,
                          "quote_section": "2.8 Yielding precedence", "issue": "Check this." if n == 7 else None}
    (content / "question_grounding.json").write_text(json.dumps(grounding))
    signs = tmp_path / "signs"
    signs.mkdir()
    (signs / "r1-stop-sign.png").write_bytes(b"\x89PNG fake")
    (signs / "signs.json").write_text(json.dumps([{"id": "r1-stop-sign", "code": "R1", "name": "Stop sign",
                                                    "page": 28, "image": "signs/r1-stop-sign.png", "kind": "regulatory"}]))
    async with session_scope() as db:
        stats = await import_course(db, content, signs)
    return stats


async def _user(phone: str) -> User:
    async with session_scope() as db:
        return (await db.execute(select(User).where(User.phone == phone))).scalar_one()


async def _give_pass(phone: str):
    async with session_scope() as db:
        await db.execute(update(User).where(User.phone == phone).values(plan_expires_at=utcnow() + timedelta(days=30)))


async def test_import_course(course):
    assert course["modules"] == 4 and course["lessons"] == 4 and course["signs"] == 1
    assert course["questions"] >= 40
    async with session_scope() as db:
        q = await db.get(Question, "q007")
        assert q.needs_review and any("AI check: Check this." in n for n in q.review_notes)
        assert q.grounded_quote == TEXT and q.lesson_id == "l0401"


async def test_course_overview_locks_paid_modules(client, auth, course):
    h, _, _ = auth
    r = await client.get("/v1/course", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert [m["locked"] for m in body["modules"]] == [False, False, False, True]
    assert body["next_lesson"]["id"] == "l0101" and body["total"] == 4
    assert body["final_exam"]["unlocked"] is False
    assert (await client.get("/v1/lessons/l0401", headers=h)).status_code == 402


async def test_lesson_has_audio_signs_and_completes(client, auth, course):
    h, _, _ = auth
    r = await client.get("/v1/lessons/l0101", headers=h)
    assert r.status_code == 200
    lesson = r.json()
    assert lesson["scenes"][0]["audio_url"].endswith("/media/lessons/l0101/a.mp3")
    assert lesson["scenes"][1]["signs"][0]["name"] == "Stop sign"
    assert lesson["flashcards"][0]["sign"]["image_url"].endswith("signs/r1-stop-sign.png")
    assert lesson["next"]["id"] == "l0201" and lesson["previous"] is None
    assert lesson["seconds"] == 15 + 2 + 6 + 2 + 4 + 4 + 3  # scenes + question pause + answer reveal
    q = next(x for x in lesson["scenes"] if x["type"] == "question")
    assert q["reveal_audio_url"].endswith("/media/lessons/l0101/b.mp3") and "covers" not in q
    exams = [x for x in lesson["scenes"] if x["type"] == "exam"]
    assert len(exams) == 1 and exams[0]["question"]["options"]  # a missing question's scene is dropped
    assert next(x for x in lesson["scenes"] if x["type"] == "sign_focus")["sign"]["name"] == "Stop sign"
    r = await client.post("/v1/lessons/l0101/complete", json={"check_score": 1, "check_total": 1}, headers=h)
    assert r.status_code == 200
    body = (await client.get("/v1/course", headers=h)).json()
    assert body["completed"] == 1 and body["next_lesson"]["id"] == "l0201"


async def test_section_quiz_and_practice_by_type(client, auth, course):
    h, _, _ = auth
    r = await client.post("/v1/quizzes", json={"mode": "section", "lesson_id": "l0101"}, headers=h)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["scope"] == "lesson:l0101"
    async with session_scope() as db:
        sess = await db.get(QuizSession, s["id"])
        qs = (await db.execute(select(Question).where(Question.id.in_(sess.question_ids)))).scalars().all()
        assert qs and all(q.lesson_id == "l0101" for q in qs)
    # answering shows the grounded explanation and the rule it rests on
    q = s["current_question"]
    r = await client.post(f"/v1/quizzes/{s['id']}/answers", json={"question_id": q["id"], "chosen_index": 0}, headers=h)
    assert r.json()["explanation"].startswith("Grounded explanation")
    assert r.json()["rule"]["quote"] == TEXT
    # locked module
    r = await client.post("/v1/quizzes", json={"mode": "section", "module_id": "m04"}, headers=h)
    assert r.status_code == 402
    # practice by question type
    r = await client.post("/v1/quizzes", json={"mode": "practice", "format": "sign"}, headers=h)
    async with session_scope() as db:
        sess = await db.get(QuizSession, r.json()["id"])
        fmts = (await db.execute(select(Question.format).where(Question.id.in_(sess.question_ids)))).scalars().all()
        assert set(fmts) == {"sign"}
    r = await client.get("/v1/question-formats", headers=h)
    assert {f["id"] for f in r.json()} == {"sign", "scenario", "text"}


async def test_final_exam_unlocks_after_lessons_and_a_mock(client, auth, course):
    h, phone, _ = auth
    r = await client.post("/v1/quizzes", json={"mode": "final"}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "final_exam_locked"
    await _give_pass(phone)
    for lid in ("l0101", "l0201", "l0301", "l0401"):
        assert (await client.post(f"/v1/lessons/{lid}/complete", json={}, headers=h)).status_code == 200
    st = (await client.get("/v1/final-exam", headers=h)).json()
    assert st["needs"] == ["pass at least one mock test"]
    user = await _user(phone)
    async with session_scope() as db:
        db.add(QuizSession(user_id=user.id, mode="mock", question_ids=[], total=25, score=23, passed=True,
                           finished_at=utcnow(), answers=[]))
    r = await client.post("/v1/quizzes", json={"mode": "final"}, headers=h)
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["mode"] == "final" and s["expires_at"] and s["score"] is None
    q = s["current_question"]
    r = await client.post(f"/v1/quizzes/{s['id']}/answers", json={"question_id": q["id"], "chosen_index": 0}, headers=h)
    assert r.json()["correct"] is None and r.json()["explanation"] is None  # revealed at the end, like the real test


async def test_study_plan(client, auth, course):
    h, _, _ = auth
    assert (await client.get("/v1/me/plan", headers=h)).json() == {"has_plan": False}
    r = await client.put("/v1/me/plan", json={"test_date": str(date.today() - timedelta(days=1)), "daily_minutes": 30},
                         headers=h)
    assert r.status_code == 422
    test_day = date.today() + timedelta(days=10)
    r = await client.put("/v1/me/plan", json={"test_date": str(test_day), "daily_minutes": 30}, headers=h)
    plan = r.json()
    assert plan["has_plan"] and plan["days_left"] == 10 and plan["lessons_left"] == 4
    lessons = [it["lesson_id"] for d in plan["days"] for it in d["items"] if it["kind"] == "lesson"]
    assert lessons == ["l0101", "l0201", "l0301", "l0401"]
    assert plan["today"]["items"][0]["lesson_id"] == "l0101"
    last = plan["days"][-1]
    assert last["date"] == str(test_day - timedelta(days=1)) and last["items"][0]["kind"] == "final"
    assert [d["date"] for d in plan["days"]] == sorted(d["date"] for d in plan["days"])


async def test_signs_library(client, auth, course):
    h, _, _ = auth
    r = await client.get("/v1/signs", headers=h)
    assert r.json()[0]["code"] == "R1"


def test_lesson_checker_rejects_made_up_quotes_and_presets():
    src = LessonSource({"id": "m", "title": "M"}, {"id": "l", "title": "L"}, [("2.8 Yielding precedence", 13, TEXT)])
    good = {"scenes": [{"type": "title", "heading": "x", "narration": "Hi."},
                       {"type": "rule", "quote": "you must give precedence to vehicles approaching you on a road to your right",
                        "section": "### 2.8 Yielding precedence (page 13)", "narration": "Yield right."},
                       {"type": "scenario", "preset": "crossroads_yield_right", "caption": "c", "narration": "n"},
                       {"type": "points", "heading": "h", "items": [{"icon": "car", "text": "t"}], "narration": "n"},
                       {"type": "recap", "items": ["a"], "narration": "n"}],
            "checks": [{"question": "q", "options": ["a", "b", "c"], "answer_index": 0, "why": "w",
                        "section": "2.8 Yielding precedence"}] * 3,
            "flashcards": [{"front": "f", "back": "b"}] * 4}
    assert validate(good, src, set()) == []
    assert good["scenes"][1]["section"] == "2.8 Yielding precedence"  # normalised
    bad = json.loads(json.dumps(good))
    bad["scenes"][1]["quote"] = "you may drive at any speed you like when the road is clear"
    bad["scenes"][2]["preset"] = "flying_car"
    problems = validate(bad, src, set())
    assert any("not copied exactly" in p for p in problems) and any("unknown preset" in p for p in problems)
    assert _match_section("2.8 YIELDING precedence", {"2.8 Yielding precedence"}) == "2.8 Yielding precedence"


def test_lesson_checker_wants_long_varied_lessons():
    src = LessonSource({"id": "m", "title": "M"}, {"id": "l", "title": "L"}, [("2.8 Yielding precedence", 13, TEXT)])
    rules = [{"id": "r1"}, {"id": "r2"}, {"id": "r3"}]
    short = {"scenes": [{"type": "title", "heading": "x", "narration": "Welcome! Today we will learn.", "covers": ["r1"]},
                        {"type": "points", "heading": "h", "items": [], "narration": "n"},
                        {"type": "points", "heading": "h", "items": [], "narration": "n"},
                        {"type": "recap", "items": ["a"], "narration": "Let's review."}],
             "checks": [], "flashcards": []}
    problems = " | ".join(validate(short, src, set(), rules, set(), minutes=3))
    for expected in ("too short", "stock phrases", "back to back", "question", "not taught", "scenes"):
        assert expected in problems, expected
