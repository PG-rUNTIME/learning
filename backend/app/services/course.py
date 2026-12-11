"""The course: modules, narrated lessons, progress, the sign library and the study plan."""

from __future__ import annotations

import json
import math
import shutil
from datetime import date, timedelta
from pathlib import Path

import structlog
import yaml
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, NotFound, PaymentRequired
from app.db.base import utcnow
from app.db.models import CourseModule, Lesson, LessonProgress, Question, QuizSession, RoadSign, User
from app.services import entitlements
from app.services.quiz import image_url, serve_filter

log = structlog.get_logger()

QUESTION_PAUSE = 6  # seconds the player waits for the learner to answer an in-video question


# ---------------------------------------------------------------------- importing content
async def import_course(db: AsyncSession, content_dir: Path, signs_dir: Path | None) -> dict:
    """Loads content/ (outline, lessons, audio, question grounding) and the sign pictures. Safe to re-run."""
    s = get_settings()
    media = Path(s.media_dir)
    stats = {"modules": 0, "lessons": 0, "signs": 0, "audio": 0, "questions": 0, "flagged": 0}

    if signs_dir and (signs_dir / "signs.json").exists():
        (media / "signs").mkdir(parents=True, exist_ok=True)
        await db.execute(delete(RoadSign))
        for i, sg in enumerate(json.loads((signs_dir / "signs.json").read_text())):
            src = signs_dir / Path(sg["image"]).name
            if src.exists():
                shutil.copy2(src, media / "signs" / src.name)
            db.add(RoadSign(id=sg["id"], position=i, code=sg.get("code") or None, name=sg["name"],
                            kind=sg.get("kind", "regulatory"), image_path=f"signs/{src.name}", page=sg.get("page")))
            stats["signs"] += 1

    audio_src = content_dir / "audio"
    if audio_src.exists():
        for f in audio_src.rglob("*"):
            if f.is_file():
                dest = media / "lessons" / f.relative_to(audio_src)
                if not dest.exists() or dest.stat().st_size != f.stat().st_size:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)
                    stats["audio"] += 1

    outline = yaml.safe_load((content_dir / "course_outline.yml").read_text())
    existing_lessons = {lid for lid in (await db.execute(select(Lesson.id))).scalars()}
    keep: set[str] = set()
    for mi, m in enumerate(outline["modules"]):
        mod = await db.get(CourseModule, m["id"]) or CourseModule(id=m["id"])
        mod.position, mod.title, mod.summary = mi, m["title"], m.get("summary")
        db.add(mod)
        stats["modules"] += 1
        await db.flush()
        for li, entry in enumerate(m["lessons"]):
            f = content_dir / "lessons" / f"{entry['id']}.json"
            if not f.exists():
                log.warning("course.lesson_missing", lesson=entry["id"])
                continue
            data = json.loads(f.read_text())
            lesson = await db.get(Lesson, entry["id"]) or Lesson(id=entry["id"])
            lesson.module_id, lesson.position, lesson.title = m["id"], li, entry["title"]
            lesson.summary, lesson.sections = data.get("summary"), data.get("sections", [])
            lesson.scenes, lesson.checks = data["scenes"], data.get("checks", [])
            lesson.flashcards = data.get("flashcards", [])
            lesson.seconds = int(sum((sc.get("duration") or 6) + (sc.get("reveal_duration") or 0)
                                     + (QUESTION_PAUSE if sc.get("type") == "question" else 0) for sc in data["scenes"]))
            db.add(lesson)
            keep.add(entry["id"])
            stats["lessons"] += 1
    for gone in existing_lessons - keep:
        await db.execute(delete(Lesson).where(Lesson.id == gone))

    grounding = content_dir / "question_grounding.json"
    if grounding.exists():
        for qid, g in json.loads(grounding.read_text()).items():
            q = await db.get(Question, qid)
            if q is None:
                continue
            q.format, q.sign_id, q.lesson_id = g.get("format"), g.get("sign_id"), g.get("lesson_id")
            q.grounded_explanation, q.grounded_quote = g.get("explanation"), g.get("quote")
            q.grounded_section = g.get("quote_section")
            if g.get("issue"):
                note = f"AI check: {g['issue']}"
                if note not in (q.review_notes or []):
                    q.review_notes = [*(q.review_notes or []), note]
                    q.needs_review = True
                    stats["flagged"] += 1
            stats["questions"] += 1
    await db.flush()
    return stats


# ---------------------------------------------------------------------- reading the course
def _locked(user: User, module_position: int) -> bool:
    free = get_settings().free_course_modules
    return not (user.is_admin or entitlements.has_pass(user)) and module_position >= free


async def _progress_map(db: AsyncSession, user: User) -> dict[str, LessonProgress]:
    rows = (await db.execute(select(LessonProgress).where(LessonProgress.user_id == user.id))).scalars()
    return {p.lesson_id: p for p in rows}


async def overview(db: AsyncSession, user: User) -> dict:
    modules = (await db.execute(select(CourseModule).order_by(CourseModule.position))).scalars().all()
    lessons = (await db.execute(select(Lesson).order_by(Lesson.position))).scalars().all()
    counts = dict((await db.execute(select(Question.lesson_id, func.count()).where(serve_filter())
                                    .group_by(Question.lesson_id))).all())
    prog = await _progress_map(db, user)
    out, done_total, total = [], 0, 0
    next_lesson = None
    for m in modules:
        items = []
        for ls in [x for x in lessons if x.module_id == m.id]:
            p = prog.get(ls.id)
            done = bool(p and p.completed_at)
            done_total += done
            total += 1
            items.append({"id": ls.id, "title": ls.title, "summary": ls.summary, "minutes": max(1, round(ls.seconds / 60)),
                          "completed": done, "questions": counts.get(ls.id, 0),
                          "check_score": p.check_score if p else None, "check_total": p.check_total if p else None})
            if not done and next_lesson is None and not _locked(user, m.position):
                next_lesson = {"id": ls.id, "title": ls.title, "module": m.title}
        out.append({"id": m.id, "title": m.title, "summary": m.summary, "position": m.position,
                    "locked": _locked(user, m.position), "lessons": items,
                    "completed": sum(i["completed"] for i in items), "questions": sum(i["questions"] for i in items)})
    final = await final_exam_status(db, user, done_total, total)
    return {"modules": out, "completed": done_total, "total": total, "next_lesson": next_lesson, "final_exam": final}


async def get_lesson(db: AsyncSession, user: User, lesson_id: str) -> dict:
    ls = await db.get(Lesson, lesson_id)
    if ls is None:
        raise NotFound("Lesson not found.")
    mod = await db.get(CourseModule, ls.module_id)
    if _locked(user, mod.position):
        raise PaymentRequired("This module is part of the full course. Get a pass to unlock every lesson.")
    sign_ids = {sid for sc in ls.scenes if sc.get("type") == "signs" for sid in sc.get("signs", [])} | \
               {sc["sign"] for sc in ls.scenes if sc.get("type") == "sign_focus" and sc.get("sign")} | \
               {f["sign"] for f in ls.flashcards if f.get("sign")}
    signs = {sg.id: sg for sg in (await db.execute(select(RoadSign).where(RoadSign.id.in_(sign_ids)))).scalars()}

    def sign_out(sid):
        sg = signs.get(sid)
        return {"id": sid, "code": sg.code, "name": sg.name, "image_url": image_url(sg.image_path)} if sg else None

    exam_ids = [sc.get("question_id") for sc in ls.scenes if sc.get("type") == "exam"]
    exam_qs = {q.id: q for q in (await db.execute(select(Question).where(Question.id.in_(exam_ids)))).scalars()} \
        if exam_ids else {}
    scenes = []
    for sc in ls.scenes:
        sc = dict(sc)
        sc.pop("covers", None)
        if sc.get("audio"):
            sc["audio_url"] = image_url(sc.pop("audio"))
        if sc.get("reveal_audio"):
            sc["reveal_audio_url"] = image_url(sc.pop("reveal_audio"))
        if sc.get("type") == "exam":
            q = exam_qs.get(sc.get("question_id"))
            if q is None or q.answer_index is None:
                continue  # the question was retired or changed; skip the scene
            sc["question"] = {"text": q.text, "image_url": image_url(q.image_path), "options": q.options,
                              "answer_index": q.answer_index}
        if sc.get("type") == "sign_focus":
            sc["sign"] = sign_out(sc.get("sign"))
            if not sc["sign"]:
                continue
        if sc.get("type") == "signs":
            sc["signs"] = [x for x in (sign_out(i) for i in sc.get("signs", [])) if x]
        scenes.append(sc)
    cards = [{**f, "sign": sign_out(f["sign"]) if f.get("sign") else None} for f in ls.flashcards]
    siblings = (await db.execute(select(Lesson.id, Lesson.title).join(CourseModule)
                                 .order_by(CourseModule.position, Lesson.position))).all()
    ids = [r[0] for r in siblings]
    i = ids.index(ls.id)
    p = (await _progress_map(db, user)).get(ls.id)
    if p is None:
        db.add(LessonProgress(user_id=user.id, lesson_id=ls.id))
        await db.flush()
    questions = await db.scalar(select(func.count()).select_from(Question)
                                .where(serve_filter(), Question.lesson_id == ls.id))
    return {"id": ls.id, "title": ls.title, "summary": ls.summary, "module": {"id": mod.id, "title": mod.title},
            "sections": ls.sections, "scenes": scenes, "checks": ls.checks, "flashcards": cards,
            "seconds": ls.seconds, "question_pause": QUESTION_PAUSE, "questions": questions or 0, "completed": bool(p and p.completed_at),
            "previous": {"id": siblings[i - 1][0], "title": siblings[i - 1][1]} if i > 0 else None,
            "next": {"id": siblings[i + 1][0], "title": siblings[i + 1][1]} if i + 1 < len(ids) else None}


async def complete_lesson(db: AsyncSession, user: User, lesson_id: str, check_score: int | None,
                          check_total: int | None) -> dict:
    ls = await db.get(Lesson, lesson_id)
    if ls is None:
        raise NotFound("Lesson not found.")
    p = (await db.execute(select(LessonProgress).where(LessonProgress.user_id == user.id,
                                                       LessonProgress.lesson_id == lesson_id))).scalar_one_or_none()
    if p is None:
        p = LessonProgress(user_id=user.id, lesson_id=lesson_id)
        db.add(p)
    p.completed_at = p.completed_at or utcnow()
    if check_total:
        p.check_score, p.check_total = max(0, min(check_score or 0, check_total)), check_total
    await db.flush()
    return {"lesson_id": lesson_id, "completed": True}


async def signs(db: AsyncSession) -> list[dict]:
    rows = (await db.execute(select(RoadSign).order_by(RoadSign.position))).scalars()
    return [{"id": r.id, "code": r.code, "name": r.name, "kind": r.kind, "image_url": image_url(r.image_path)}
            for r in rows]


# ---------------------------------------------------------------------- final exam
async def final_exam_status(db: AsyncSession, user: User, done: int | None = None, total: int | None = None) -> dict:
    if done is None or total is None:
        total = await db.scalar(select(func.count()).select_from(Lesson)) or 0
        done = await db.scalar(select(func.count()).select_from(LessonProgress)
                               .where(LessonProgress.user_id == user.id, LessonProgress.completed_at.is_not(None))) or 0
    mocks_passed = await db.scalar(select(func.count()).select_from(QuizSession).where(
        QuizSession.user_id == user.id, QuizSession.mode == "mock", QuizSession.passed.is_(True))) or 0
    best = (await db.execute(select(QuizSession).where(QuizSession.user_id == user.id, QuizSession.mode == "final",
                                                       QuizSession.finished_at.is_not(None))
                             .order_by(QuizSession.score.desc()).limit(1))).scalar_one_or_none()
    needs = []
    if total and done < total:
        needs.append(f"finish all lessons ({done} of {total} done)")
    if mocks_passed < 1:
        needs.append("pass at least one mock test")
    unlocked = user.is_admin or not needs
    return {"unlocked": unlocked, "needs": [] if user.is_admin else needs, "lessons_done": done, "lessons_total": total,
            "mocks_passed": mocks_passed, "passed": bool(best and best.passed),
            "best": {"session_id": best.id, "score": best.score, "total": best.total,
                     "finished_at": best.finished_at.isoformat()} if best else None}


async def require_final_unlocked(db: AsyncSession, user: User) -> None:
    st = await final_exam_status(db, user)
    if not st["unlocked"]:
        raise AppError("The final exam unlocks when you " + " and ".join(st["needs"]) + ".",
                       code="final_exam_locked", status_code=409)


# ---------------------------------------------------------------------- study plan
async def set_plan(db: AsyncSession, user: User, test_date: date | None, daily_minutes: int | None) -> None:
    if test_date and test_date < date.today():
        raise AppError("Your test date is in the past.", code="invalid_test_date", status_code=422)
    if daily_minutes is not None and not 5 <= daily_minutes <= 240:
        raise AppError("Choose between 5 and 240 minutes a day.", code="invalid_minutes", status_code=422)
    user.test_date, user.daily_minutes = test_date, daily_minutes
    await db.flush()


async def plan(db: AsyncSession, user: User, today: date | None = None) -> dict:
    """Spreads the remaining lessons over the days left, then mock tests, then the final exam.

    Each lesson takes about (lesson length + quick check + section practice) minutes. Days are filled up to
    the learner's daily minutes; the last two days before the test are for mock tests and the final exam.
    """
    today = today or date.today()
    if not user.test_date:
        return {"has_plan": False}
    minutes = user.daily_minutes or 30
    ov = await overview(db, user)
    remaining = [(m, ls) for m in ov["modules"] for ls in m["lessons"] if not ls["completed"]]
    days_left = max(1, (user.test_date - today).days)
    study_days = max(1, days_left - 2) if days_left > 3 else max(1, days_left - 1)
    cost = lambda ls: ls["minutes"] + 3 + min(10, math.ceil(ls["questions"] / 2))  # noqa: E731
    need = sum(cost(ls) for _, ls in remaining)
    per_day = max(minutes, math.ceil(need / study_days)) if remaining else minutes
    days: list[dict] = []
    d, used, items = today, 0, []
    for m, ls in remaining:
        c = cost(ls)
        if items and used + c > per_day:
            days.append({"date": d.isoformat(), "items": items, "minutes": used})
            d, used, items = d + timedelta(days=1), 0, []
        items.append({"kind": "lesson", "lesson_id": ls["id"], "title": ls["title"], "module": m["title"],
                      "minutes": c, "locked": m["locked"]})
        used += c
    if items:
        days.append({"date": d.isoformat(), "items": items, "minutes": used})
        d += timedelta(days=1)
    while d < user.test_date:
        last = d == user.test_date - timedelta(days=1)
        days.append({"date": d.isoformat(), "minutes": 15 if last else 20, "items": [
            {"kind": "final" if last else "mock", "title": "Final exam" if last else "Mock test", "minutes": 8},
            {"kind": "review", "title": "Review your mistakes", "minutes": 10 if not last else 5}]})
        d += timedelta(days=1)
    s = get_settings()
    return {"has_plan": True, "test_date": user.test_date.isoformat(), "daily_minutes": minutes,
            "days_left": (user.test_date - today).days, "lessons_left": len(remaining),
            "needed_minutes_per_day": per_day, "behind": per_day > minutes,
            "today": days[0] if days and days[0]["date"] == today.isoformat() else None,
            "days": days[:60], "mock_minutes": s.mock_test_minutes}
