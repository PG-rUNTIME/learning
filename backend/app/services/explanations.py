"""Explanations for why a quiz answer is correct.

Order of preference: the curated explanation, then an AI explanation saved earlier, then a fresh AI
explanation (saved for next time). If the AI is unavailable the learner still sees the correct
answer, never a blank.
"""

from __future__ import annotations

import asyncio

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Question
from app.llm import LLMUnavailableError, get_router
from app.services import knowledge
from app.services.tutor import SYSTEM_EXPLAIN, _cited, _sources_block

log = structlog.get_logger(__name__)


def fallback(q: Question) -> str:
    if q.answer_index is None:
        return ""
    return f"The correct answer is: {q.options[q.answer_index]}."


def stored(q: Question) -> str | None:
    return q.explanation or q.ai_explanation


async def _generate(q: Question, extracts: str = "") -> str | None:
    correct = q.options[q.answer_index]
    prompt = (f"Question: {q.text}\nOptions: " + "; ".join(q.options) + f"\nCorrect answer: {correct}\n"
              + (f"\nHighway code extracts:\n\n{extracts}" if extracts else ""))
    try:
        res = await get_router().complete("explain", [
            {"role": "system", "content": SYSTEM_EXPLAIN.format(wrong="")},
            {"role": "user", "content": prompt}])
    except LLMUnavailableError as exc:
        log.warning("explain.unavailable", question=q.id, error=str(exc)[:200])
        return None
    return res.text.strip() or None


async def fill_missing(db: AsyncSession, questions: list[Question]) -> None:
    """Make sure every question has an explanation saved (AI calls run side by side)."""
    todo = [q for q in questions if q.answer_index is not None and not stored(q)]
    if not todo or not get_settings().llm_enabled:
        return
    sem = asyncio.Semaphore(6)

    async def one(q: Question):
        async with sem:
            return q, await _generate(q)

    for q, text in await asyncio.gather(*(one(q) for q in todo)):
        if text:
            q.ai_explanation = text
    await db.flush()


async def generate_all(db: AsyncSession, limit: int | None = None, grounded: bool = True) -> tuple[int, int]:
    """Admin batch job: write explanations for every question that lacks one (uses the highway code)."""
    qs = (await db.execute(select(Question).where(Question.answer_index.is_not(None),
                                                  Question.explanation.is_(None),
                                                  Question.ai_explanation.is_(None)))).scalars().all()
    done = failed = 0
    for q in qs[:limit]:
        extracts = ""
        if grounded:
            try:
                hits = [h for h in await knowledge.search(db, f"{q.text} {q.options[q.answer_index]}", k=3)
                        if h.score >= get_settings().rag_min_score]
                extracts = _sources_block(hits) if hits else ""
            except LLMUnavailableError:
                pass
        text = await _generate(q, extracts)
        if text:
            q.ai_explanation = text
            done += 1
        else:
            failed += 1
        await db.commit()
    return done, failed
