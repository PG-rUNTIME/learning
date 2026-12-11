"""AI tutor: answers driving questions from the highway code only (RAG), and explains quiz answers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ServiceUnavailable
from app.db.models import Question, TutorMessage, User
from app.llm import LLMResult, LLMUnavailableError, get_router
from app.services import knowledge

log = structlog.get_logger(__name__)

SYSTEM_TUTOR = """You are a friendly driving instructor helping people in Zimbabwe pass their \
learner's licence (VID) theory test.

Rules:
- Answer ONLY from the numbered highway code extracts provided. If they don't contain the answer, \
say you couldn't find it in the highway code and suggest asking a driving instructor.
- Only discuss driving, road rules, road signs, vehicles and the learner's test. Politely decline anything else.
- Keep answers short and clear: 2-5 sentences, plain text, no tables or markdown headings. \
Use simple English a new learner understands. Don't start with a greeting.
- After the facts you used, cite the extract numbers in square brackets, e.g. [1] or [1][3].
- Never invent rules, fines, speeds or distances."""

SYSTEM_EXPLAIN = """You are a friendly driving instructor. Explain in 2-4 short sentences of plain text \
why the correct answer to this learner's test question is right{wrong}. Base the explanation on the \
highway code extracts when they are relevant, citing them like [1]. If the extracts don't cover it, \
explain using the question itself and do not invent specific numbers. If a picture is attached, describe \
only what you can actually see in it; if there is no picture, don't guess what it shows. \
Don't start with a greeting."""

SYSTEM_GUARD = """Decide if the user's message is about driving, road rules, road signs, vehicles, \
traffic safety or the learner's licence test. Reply with JSON only: {"on_topic": true} or {"on_topic": false}."""

SYSTEM_REWRITE = """Rewrite the follow-up into one standalone question about driving, using the \
conversation for context. Reply with the question only."""

OFF_TOPIC_REPLY = ("I can only help with driving, road rules and the learner's licence test. "
                   "Try asking something like \"Who has right of way at a roundabout?\"")
NOT_FOUND_REPLY = ("I couldn't find that in the highway code. Try asking in a different way, "
                   "or check with a driving instructor.")

_DRIVING_WORDS = re.compile(
    r"\b(road|roads|drive|driving|driver|car|cars|vehicle|sign|signs|speed|lane|overtak\w*|park\w*|robot|"
    r"traffic|light|junction|intersection|roundabout|circle|pedestrian|licen[cs]e|learner|test|vid|brake|"
    r"indicat\w*|hoot|horn|stop|yield|give way|right of way|motorcycl\w*|truck|bus|trailer|tow\w*|seat ?belt|"
    r"highway|reverse|u-turn|turn|crossing|railway|accident|alcohol|km/h|kph|mirror|headlamp\w*|headlight\w*)\b",
    re.I,
)


@dataclass
class TutorAnswer:
    answer: str
    status: str  # answered | off_topic | not_found
    sources: list[dict] = field(default_factory=list)
    model: str | None = None
    message_id: str | None = None


def _sources_block(hits: list[knowledge.SearchHit]) -> str:
    return "\n\n".join(f"[{i}] ({h.section or 'Highway code'}"
                       f"{f', page {h.page}' if h.page else ''})\n{h.text}" for i, h in enumerate(hits, 1))


def _cited(answer: str, hits: list[knowledge.SearchHit]) -> list[dict]:
    nums = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    chosen = [h for i, h in enumerate(hits, 1) if i in nums] or hits[:2]
    return [{"section": h.section, "page": h.page, "source": h.source, "excerpt": h.text[:300],
             "score": h.score} for h in chosen]


async def _on_topic(question: str) -> bool:
    if _DRIVING_WORDS.search(question):
        return True
    try:
        res = await get_router().complete("guard", [{"role": "system", "content": SYSTEM_GUARD},
                                                    {"role": "user", "content": question[:500]}],
                                          max_tokens=20, temperature=0, json_mode=True)
        match = re.search(r"\{.*\}", res.text, re.S)
        return bool(json.loads(match.group(0)).get("on_topic")) if match else True
    except (LLMUnavailableError, ValueError):
        return True  # if the guard is unavailable, let the grounded tutor handle it


async def _standalone(question: str, history: list[tuple[str, str]]) -> str:
    if not history or len(question.split()) > 12:
        return question
    convo = "\n".join(f"Learner: {q}\nTutor: {a}" for q, a in history[-3:])
    try:
        res = await get_router().complete("query_rewrite", [
            {"role": "system", "content": SYSTEM_REWRITE},
            {"role": "user", "content": f"{convo}\nFollow-up: {question}"}], max_tokens=80, temperature=0)
        return res.text.strip().strip('"') or question
    except LLMUnavailableError:
        return question


async def ask(db: AsyncSession, user: User, question: str, *, channel: str = "app",
              history: list[tuple[str, str]] | None = None) -> TutorAnswer:
    s = get_settings()
    question = question.strip()[:1000]
    if not s.llm_enabled:
        raise ServiceUnavailable("The tutor is switched off right now.", code="tutor_disabled")

    if not await _on_topic(question):
        return await _save(db, user, channel, "ask", question, TutorAnswer(OFF_TOPIC_REPLY, "off_topic"))

    query = await _standalone(question, history or [])
    try:
        hits = await knowledge.search(db, query)
    except LLMUnavailableError as exc:
        log.error("tutor.search_failed", error=str(exc)[:300])
        raise ServiceUnavailable("The tutor is temporarily unavailable. Please try again soon.") from exc
    hits = [h for h in hits if h.score >= s.rag_min_score]
    if not hits:
        return await _save(db, user, channel, "ask", question, TutorAnswer(NOT_FOUND_REPLY, "not_found"))

    messages = [{"role": "system", "content": SYSTEM_TUTOR}]
    for q, a in (history or [])[-3:]:
        messages += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    messages.append({"role": "user", "content": f"Highway code extracts:\n\n{_sources_block(hits)}\n\n"
                                                f"Learner's question: {question}"})
    try:
        res = await get_router().complete("tutor", messages)
    except LLMUnavailableError as exc:
        log.error("tutor.llm_failed", error=str(exc)[:300])
        raise ServiceUnavailable("The tutor is temporarily unavailable. Please try again soon.") from exc
    out = TutorAnswer(res.text, "answered", _cited(res.text, hits), res.model_alias)
    return await _save(db, user, channel, "ask", question, out, res)


async def explain(db: AsyncSession, user: User, q: Question, chosen_index: int | None = None, *,
                  channel: str = "app") -> TutorAnswer:
    """Why the right answer is right, based on the highway code.

    Order: an admin's curated explanation; the explanation grounded in the code when the learner got it right
    (prepared offline by `llb ground-questions`, with the quoted rule); otherwise an AI explanation that
    also says why the learner's choice was wrong, given the grounded rule and the closest code passages.
    """
    grounded_source = ([{"section": q.grounded_section, "page": None, "source": "Highway Code",
                         "excerpt": q.grounded_quote, "score": 1.0}] if q.grounded_quote else [])
    picked_wrong = chosen_index is not None and chosen_index != q.answer_index
    if q.explanation:
        return TutorAnswer(q.explanation, "answered", [], None)
    if q.grounded_explanation and not picked_wrong:
        return TutorAnswer(q.grounded_explanation, "answered", grounded_source, "grounded")
    if q.ai_explanation and not picked_wrong:
        return TutorAnswer(q.ai_explanation, "answered", grounded_source, "cache")
    correct = q.options[q.answer_index] if q.answer_index is not None else None
    wrong = f" and why '{q.options[chosen_index]}' is wrong" if picked_wrong else ""
    try:
        hits = [h for h in await knowledge.search(db, f"{q.text} {correct}", k=4)
                if h.score >= get_settings().rag_min_score]
        prompt = (f"Question: {q.text}\nOptions: " + "; ".join(q.options) + f"\nCorrect answer: {correct}\n"
                  + (f"\nThe highway code rule behind this question ({q.grounded_section}): "
                     f"\"{q.grounded_quote}\"\n" if q.grounded_quote else "")
                  + (f"\nHighway code extracts:\n\n{_sources_block(hits)}" if hits else "")
        )
        image = _image_data_url(q.image_path)
        content = ([{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": image}}]
                   if image else prompt)
        res = await get_router().complete("explain", [{"role": "system",
                                                       "content": SYSTEM_EXPLAIN.format(wrong=wrong)},
                                                      {"role": "user", "content": content}])
    except LLMUnavailableError as exc:
        raise ServiceUnavailable("Explanations are temporarily unavailable.") from exc
    if not wrong:  # only cache the generic explanation
        q.ai_explanation = res.text
    out = TutorAnswer(res.text, "answered", grounded_source + (_cited(res.text, hits) if hits else []),
                      res.model_alias)
    return await _save(db, user, channel, "explain", q.text, out, res)


def _image_data_url(path: str | None) -> str | None:
    """The question's picture as a data URL, so vision models can see the diagram."""
    if not path:
        return None
    import base64
    import mimetypes
    from pathlib import Path

    f = Path(get_settings().media_dir) / path
    if not f.exists():
        return None
    mime = mimetypes.guess_type(f.name)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}"


async def _save(db: AsyncSession, user: User, channel: str, kind: str, question: str, out: TutorAnswer,
                res: LLMResult | None = None) -> TutorAnswer:
    msg = TutorMessage(user_id=user.id, channel=channel, kind=kind, question=question, answer=out.answer,
                       status=out.status, sources=out.sources, model=res.model_alias if res else None,
                       prompt_tokens=res.prompt_tokens if res else 0,
                       completion_tokens=res.completion_tokens if res else 0,
                       cost_usd=res.cost_usd if res else 0, latency_ms=res.latency_ms if res else 0)
    db.add(msg)
    await db.flush()
    out.message_id = msg.id
    return out
