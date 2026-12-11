"""Quiz engine: practice by topic, timed mock tests, reviewing mistakes, and progress."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import metrics
from app.core.config import get_settings
from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.db.base import utcnow
from app.db.models import Question, QuizAnswer, QuizSession, User
from app.services import entitlements

MODES = ("practice", "mock", "review")

TOPIC_LABELS = {
    "right_of_way": "Right of way",
    "signs_signals_markings": "Signs, signals & markings",
    "speed_limits": "Speed limits",
    "vehicle_types": "Vehicles & loads",
    "general_rules": "Rules of the road",
}


def image_url(path: str | None) -> str | None:
    if not path:
        return None
    s = get_settings()
    base = s.media_base_url or f"{s.public_base_url.rstrip('/')}/media"
    return f"{base.rstrip('/')}/{path.lstrip('/')}"


def serve_filter():
    """Questions that may be shown to learners."""
    return and_(Question.status == "active", Question.duplicate_of.is_(None), Question.answer_index.is_not(None))


# ---------------------------------------------------------------------- starting
async def start_session(db: AsyncSession, user: User, *, mode: str, topic: str | None = None,
                        count: int | None = None, channel: str = "app") -> QuizSession:
    s = get_settings()
    if mode not in MODES:
        raise AppError(f"mode must be one of {MODES}", code="invalid_mode", status_code=422)
    if topic and topic not in TOPIC_LABELS:
        raise AppError("Unknown topic.", code="invalid_topic", status_code=422)
    await entitlements.require_question_quota(db, user)

    if mode == "mock":
        await entitlements.require_mock_quota(db, user)
        ids = await _random_ids(db, s.mock_test_questions, None)
        expires = utcnow() + timedelta(minutes=s.mock_test_minutes)
    elif mode == "review":
        ids = await _mistake_ids(db, user, count or s.practice_default_questions)
        if not ids:
            raise AppError("You have no mistakes to review yet. Try a practice round first!",
                           code="nothing_to_review", status_code=409)
        expires = None
    else:
        ids = await _practice_ids(db, user, count or s.practice_default_questions, topic)
        expires = None
    if not ids:
        raise AppError("No questions are available yet.", code="no_questions", status_code=409)

    session = QuizSession(user_id=user.id, mode=mode, topic=topic if mode == "practice" else None,
                          channel=channel, question_ids=ids, total=len(ids), expires_at=expires,
                          answers=[])
    db.add(session)
    await db.flush()
    return session


async def _random_ids(db: AsyncSession, n: int, topic: str | None) -> list[str]:
    stmt = select(Question.id).where(serve_filter())
    if topic:
        stmt = stmt.where(Question.topic == topic)
    ids = list((await db.execute(stmt)).scalars())
    random.shuffle(ids)
    return ids[:n]


async def _practice_ids(db: AsyncSession, user: User, n: int, topic: str | None) -> list[str]:
    """Unseen questions first, then ones the learner got wrong, then the rest."""
    stmt = select(Question.id).where(serve_filter())
    if topic:
        stmt = stmt.where(Question.topic == topic)
    all_ids = list((await db.execute(stmt)).scalars())
    stats = await _per_question_stats(db, user.id)
    unseen = [q for q in all_ids if q not in stats]
    wrong = [q for q in all_ids if q in stats and not stats[q]]
    right = [q for q in all_ids if q in stats and stats[q]]
    for bucket in (unseen, wrong, right):
        random.shuffle(bucket)
    return (unseen + wrong + right)[:n]


async def _per_question_stats(db: AsyncSession, user_id: str) -> dict[str, bool]:
    """question_id -> whether the learner's most recent answer was correct."""
    rows = await db.execute(select(QuizAnswer.question_id, QuizAnswer.correct, QuizAnswer.answered_at)
                            .where(QuizAnswer.user_id == user_id).order_by(QuizAnswer.answered_at))
    latest: dict[str, bool] = {}
    for qid, correct, _ in rows:
        latest[qid] = correct
    return latest


async def _mistake_ids(db: AsyncSession, user: User, n: int) -> list[str]:
    stats = await _per_question_stats(db, user.id)
    wrong = [q for q, ok in stats.items() if not ok]
    if not wrong:
        return []
    servable = set((await db.execute(select(Question.id).where(serve_filter(), Question.id.in_(wrong))))
                   .scalars())
    ids = [q for q in wrong if q in servable]
    random.shuffle(ids)
    return ids[:n]


# ---------------------------------------------------------------------- reading
async def get_session(db: AsyncSession, user: User, session_id: str) -> QuizSession:
    session = await db.get(QuizSession, session_id)
    if session is None or session.user_id != user.id:
        raise NotFound("Quiz not found.")
    await _expire_if_needed(db, session)
    return session


async def _expire_if_needed(db: AsyncSession, session: QuizSession) -> None:
    if session.finished_at is None and session.expires_at and session.expires_at <= utcnow():
        await finish(db, session)


async def questions_by_id(db: AsyncSession, ids: list[str]) -> dict[str, Question]:
    rows = (await db.execute(select(Question).where(Question.id.in_(ids)))).scalars()
    return {q.id: q for q in rows}


def question_public(q: Question) -> dict:
    """A question as shown before answering (no answer)."""
    return {"id": q.id, "text": q.text, "image_url": image_url(q.image_path), "options": q.options,
            "topic": q.topic}


def next_question_id(session: QuizSession) -> str | None:
    answered = {a.question_id for a in session.answers}
    return next((qid for qid in session.question_ids if qid not in answered), None)


# ---------------------------------------------------------------------- answering
@dataclass
class AnswerOutcome:
    correct: bool | None  # None in mock tests (revealed at the end)
    correct_index: int | None
    explanation: str | None
    finished: bool
    next_question_id: str | None


async def answer(db: AsyncSession, user: User, session: QuizSession, question_id: str, chosen_index: int,
                 time_ms: int | None = None) -> AnswerOutcome:
    await _expire_if_needed(db, session)
    if session.user_id != user.id:
        raise Forbidden("Not your quiz.")
    if session.finished_at is not None:
        raise Conflict("This quiz has finished.", code="quiz_finished")
    if question_id not in session.question_ids:
        raise AppError("That question is not part of this quiz.", code="wrong_question", status_code=422)
    if any(a.question_id == question_id for a in session.answers):
        raise Conflict("You've already answered this question.", code="already_answered")
    q = await db.get(Question, question_id)
    if q is None:
        raise NotFound("Question not found.")
    if not 0 <= chosen_index < len(q.options):
        raise AppError("That option doesn't exist.", code="invalid_option", status_code=422)
    if session.mode != "mock":
        await entitlements.require_question_quota(db, user)

    correct = chosen_index == q.answer_index
    ans = QuizAnswer(session_id=session.id, user_id=user.id, question_id=q.id, chosen_index=chosen_index,
                     correct=correct, time_ms=time_ms)
    session.answers.append(ans)
    if correct:
        session.score += 1
    await db.flush()
    metrics.QUIZ_ANSWERS.labels(channel=session.channel, correct=str(correct).lower()).inc()

    nxt = next_question_id(session)
    if nxt is None:
        await finish(db, session)
    reveal = session.mode != "mock"
    return AnswerOutcome(correct=correct if reveal else None,
                         correct_index=q.answer_index if reveal else None,
                         explanation=q.explanation if reveal else None,
                         finished=session.finished_at is not None, next_question_id=nxt)


async def finish(db: AsyncSession, session: QuizSession) -> QuizSession:
    if session.finished_at is None:
        s = get_settings()
        session.finished_at = utcnow()
        session.score = sum(1 for a in session.answers if a.correct)
        if session.mode == "mock":
            # Unanswered questions count as wrong, like the real test.
            needed = round(s.mock_test_pass_mark * session.total / s.mock_test_questions)
            session.passed = session.score >= needed
        await db.flush()
    return session


async def results(db: AsyncSession, session: QuizSession) -> dict:
    qs = await questions_by_id(db, session.question_ids)
    by_q = {a.question_id: a for a in session.answers}
    items = []
    for qid in session.question_ids:
        q, a = qs.get(qid), by_q.get(qid)
        if q is None:
            continue
        items.append({**question_public(q), "chosen_index": a.chosen_index if a else None,
                      "correct_index": q.answer_index, "correct": bool(a and a.correct),
                      "explanation": q.explanation})
    topics: dict[str, list[int]] = {}
    for it in items:
        t = topics.setdefault(it["topic"], [0, 0])
        t[0] += int(it["correct"])
        t[1] += 1
    return {
        "score": session.score, "total": session.total, "passed": session.passed,
        "pass_mark": get_settings().mock_test_pass_mark if session.mode == "mock" else None,
        "by_topic": [{"topic": k, "label": TOPIC_LABELS.get(k, k), "correct": v[0], "total": v[1]}
                     for k, v in topics.items()],
        "questions": items,
    }


# ---------------------------------------------------------------------- progress
async def progress(db: AsyncSession, user: User) -> dict:
    s = get_settings()
    rows = await db.execute(
        select(Question.topic, func.count(), func.sum(case((QuizAnswer.correct, 1), else_=0)))
        .join(Question, Question.id == QuizAnswer.question_id)
        .where(QuizAnswer.user_id == user.id).group_by(Question.topic)
    )
    by_topic = []
    total = correct = 0
    for topic, n, c in rows:
        c = int(c or 0)
        total += n
        correct += c
        by_topic.append({"topic": topic, "label": TOPIC_LABELS.get(topic, topic), "answered": n,
                         "correct": c, "accuracy": round(c / n, 3) if n else None})
    by_topic.sort(key=lambda t: (t["accuracy"] if t["accuracy"] is not None else 1))
    stats = await _per_question_stats(db, user.id)
    servable = await db.scalar(select(func.count()).select_from(Question).where(serve_filter())) or 0
    mocks = (await db.execute(
        select(QuizSession).where(QuizSession.user_id == user.id, QuizSession.mode == "mock",
                                  QuizSession.finished_at.is_not(None))
        .order_by(QuizSession.finished_at.desc()).limit(10)
    )).scalars().all()
    recent = [m.score / m.total for m in mocks[:3] if m.total]
    pass_ratio = s.mock_test_pass_mark / s.mock_test_questions
    return {
        "answered": total, "correct": correct, "accuracy": round(correct / total, 3) if total else None,
        "questions_seen": len(stats), "questions_available": servable,
        "currently_correct": sum(1 for ok in stats.values() if ok),
        "by_topic": by_topic,
        "weakest_topic": by_topic[0]["topic"] if by_topic and by_topic[0]["answered"] >= 5 else None,
        "mock_tests": [{"id": m.id, "score": m.score, "total": m.total, "passed": m.passed,
                        "finished_at": m.finished_at} for m in mocks],
        "ready_for_test": len(recent) >= 3 and all(r >= pass_ratio for r in recent),
    }
