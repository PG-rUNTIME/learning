"""Free-tier limits and paid passes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import PaymentRequired
from app.db.base import utcnow
from app.db.models import QuizAnswer, QuizSession, TutorMessage, User


def has_pass(user: User) -> bool:
    return bool(user.plan_expires_at and user.plan_expires_at > utcnow())


def _start_of_day() -> datetime:
    now = utcnow()
    return datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)


@dataclass
class Usage:
    has_pass: bool
    plan_expires_at: datetime | None
    questions_today: int
    questions_limit: int | None
    tutor_today: int
    tutor_limit: int | None
    mock_tests_used: int
    mock_tests_limit: int | None


async def usage(db: AsyncSession, user: User) -> Usage:
    s = get_settings()
    paid = has_pass(user)
    day = _start_of_day()
    q_today = await db.scalar(select(func.count()).select_from(QuizAnswer)
                              .where(QuizAnswer.user_id == user.id, QuizAnswer.answered_at >= day))
    t_today = await db.scalar(select(func.count()).select_from(TutorMessage)
                              .where(TutorMessage.user_id == user.id, TutorMessage.created_at >= day,
                                     TutorMessage.status.in_(("answered", "not_found"))))
    mocks = await db.scalar(select(func.count()).select_from(QuizSession)
                            .where(QuizSession.user_id == user.id, QuizSession.mode == "mock"))
    return Usage(paid, user.plan_expires_at, q_today or 0, None if paid else s.free_questions_per_day,
                 t_today or 0, None if paid else s.free_tutor_questions_per_day,
                 mocks or 0, None if paid else s.free_mock_tests_total)


async def require_question_quota(db: AsyncSession, user: User) -> None:
    u = await usage(db, user)
    if u.questions_limit is not None and u.questions_today >= u.questions_limit:
        raise PaymentRequired(f"You've used today's {u.questions_limit} free questions. "
                              "Get a pass for unlimited practice, or come back tomorrow.")


async def require_tutor_quota(db: AsyncSession, user: User) -> None:
    u = await usage(db, user)
    if u.tutor_limit is not None and u.tutor_today >= u.tutor_limit:
        raise PaymentRequired(f"You've used today's {u.tutor_limit} free tutor questions. "
                              "Get a pass for unlimited help.")


async def require_mock_quota(db: AsyncSession, user: User) -> None:
    u = await usage(db, user)
    if u.mock_tests_limit is not None and u.mock_tests_used >= u.mock_tests_limit:
        raise PaymentRequired("Your free mock test is used up. Get a pass for unlimited mock tests.")


def extend_pass(user: User, days: int) -> datetime:
    start = user.plan_expires_at if has_pass(user) else utcnow()
    user.plan_expires_at = start + timedelta(days=days)
    return user.plan_expires_at
