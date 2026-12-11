"""Ties every test question to the highway code.

`llb ground-questions` writes content/question_grounding.json. For each question the "grounding" AI role
1. looks at the question (and its picture) and picks the highway code sections and course lesson it tests,
   the question type (road sign, picture scenario or written) and, for signs, the matching sign picture;
2. reads those sections and explains the right answer, quoting the rule word for word. Quotes are checked
   against the code here, and anything that cannot be grounded is flagged for review instead of guessed.
"""

from __future__ import annotations

import asyncio
import base64
import json
import mimetypes
import re
from pathlib import Path

import structlog

from app.llm import get_router
from app.services.course_builder import CONTENT_DIR, _norm, lesson_sources, load_outline, load_signs
from app.services.knowledge import read_document, split_sections

log = structlog.get_logger()

PICK = """You are tagging a question from Zimbabwe's VID learner's licence test (Zimbabwe drives on the LEFT).

Question: {question}
Options: {options}
Marked correct answer: {answer}
{picture_note}

1. "format": "sign" if the picture mainly shows a road sign, road marking or traffic signal; "scenario" if it shows
   a road situation (cars, junctions, pedestrians...); "text" if there is no picture.
2. "sign_id": if format is "sign", the id of the matching sign from this list, else "". List (id | code | name):
{signs}
3. "sections": the 1-3 highway code sections (copy names exactly from this list) whose rules answer the question:
{sections}
Return JSON: {{"format": "...", "sign_id": "...", "sections": ["..."]}}"""

EXPLAIN = """Explain the answer to this Zimbabwe VID learner's licence test question, using ONLY the highway code text
below. Zimbabwe drives on the LEFT.

Question: {question}
Options: {options}
Marked correct answer: {answer}
{picture_note}

HIGHWAY CODE TEXT:
{source}

Return JSON:
{{"explanation": "2-4 short sentences for a learner: why the correct answer is right according to the code; if a wrong
option is a common mistake, say briefly why it is wrong. Refer to the rule in plain words, not section numbers.",
 "quote": "the single most relevant sentence or phrase copied EXACTLY from the highway code text (8-40 words)",
 "section": "the ### section name the quote comes from",
 "issue": "empty string, or one sentence if the marked answer looks wrong according to the code or the picture,
           or the question cannot be answered from the picture/options (e.g. an option that is not in the picture)"}}
If the code does not cover the question, set quote to "" and explain from the picture only, and say so in issue.
Note: VID questions always offer "Car A / Car B / Car C" style options even when the picture shows fewer cars;
that alone is NOT an issue."""


def _keyword_sections(query: str, secs: dict[str, str], exclude: list[str], n: int = 4) -> list[str]:
    """Sections sharing the most uncommon words with the question: a fallback when the first pick missed."""
    words = lambda t: {w for w in re.findall(r"[a-z]{4,}", t.lower())}  # noqa: E731
    qw = words(query)
    df: dict[str, int] = {}
    for t in secs.values():
        for w in words(t):
            df[w] = df.get(w, 0) + 1
    scored = sorted(((sum(1 / df[w] for w in qw & words(t)), p) for p, t in secs.items() if p not in exclude),
                    reverse=True)
    return [p for score, p in scored[:n] if score > 0]


def _picture(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return [{"type": "image_url",
             "image_url": {"url": f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"}}]


async def _json(role: str, text: str, picture: list[dict], max_tokens: int = 1500) -> dict:
    content = [{"type": "text", "text": text}, *picture] if picture else text
    res = await get_router().complete(role, [{"role": "user", "content": content}], max_tokens=max_tokens,
                                      json_mode=True)
    raw = re.sub(r"^```(?:json)?|```$", "", res.text.strip()).strip()
    return json.loads(raw)


async def ground_question(q: dict, secs: dict[str, str], section_lesson: dict[str, str], signs: list[dict],
                          images_dir: Path) -> dict:
    options = "; ".join(f"{chr(65 + i)}) {o}" for i, o in enumerate(q["options"]))
    answer = q["options"][q["answer_index"]] if q.get("answer_index") is not None else "(not marked)"
    pic = _picture(images_dir / Path(q["image"]).name) if q.get("image") else []
    note = "The question's picture is attached." if pic else "This question has no picture."
    pick = await _json("grounding", PICK.format(
        question=q["question"], options=options, answer=answer, picture_note=note,
        signs="\n".join(f'{s["id"]} | {s["code"] or "-"} | {s["name"]}' for s in signs),
        sections="\n".join(secs)), pic, 600)
    chosen = [s for s in pick.get("sections", []) if s in secs][:3]
    fmt = pick.get("format") if pick.get("format") in ("sign", "scenario", "text") else ("scenario" if pic else "text")
    if not pic:
        fmt = "text"
    out = {"format": fmt, "sign_id": pick.get("sign_id") if fmt == "sign" and pick.get("sign_id") in
           {s["id"] for s in signs} else None, "sections": chosen,
           "lesson_id": next((section_lesson[s] for s in chosen if s in section_lesson), None)}
    tries = [chosen, chosen + _keyword_sections(f"{q['question']} {answer}", secs, chosen)]
    for attempt, picked in enumerate(tries):
        source = "\n\n".join(f"### {s}\n{secs[s]}" for s in picked) or "(no matching section found)"
        exp = await _json("grounding", EXPLAIN.format(question=q["question"], options=options, answer=answer,
                                                      picture_note=note, source=source), pic, 1200)
        quote = (exp.get("quote") or "").strip()
        if quote and _norm(quote) in _norm(source):
            if exp.get("section") in secs and exp["section"] not in chosen:
                chosen.append(exp["section"])
            break
        log.info("grounding.widen", q=q["id"], attempt=attempt + 1)
        quote = ""
    out["sections"] = chosen[:4]
    out["lesson_id"] = out["lesson_id"] or next((section_lesson[s] for s in chosen if s in section_lesson), None)
    out.update(explanation=(exp.get("explanation") or "").strip(), quote=quote or None,
               quote_section=exp.get("section") if quote and exp.get("section") in secs else
               (chosen[0] if quote and chosen else None),
               issue=(exp.get("issue") or "").strip() or None)
    if not quote:
        out["issue"] = out["issue"] or "No supporting highway code passage was found; please review."
    return out


async def ground_questions(questions_file: Path, code_path: Path, signs_dir: Path, out_file: Path, *,
                           only: list[str] | None = None, force: bool = False, redo_flagged: bool = False,
                           concurrency: int = 6) -> int:
    questions = json.loads(questions_file.read_text())
    questions = questions["questions"] if isinstance(questions, dict) else questions
    secs = {p: t for p, _, t in split_sections(read_document(code_path)) if len(t) > 60
            and p not in ("Front matter", "Foreword", "Content layout", "Uhc 115007", "The highway code")}
    section_lesson = {p: src.lesson["id"] for src in lesson_sources(load_outline(), code_path)
                      for p, _, _ in src.sections}
    signs = load_signs(signs_dir)
    done: dict = json.loads(out_file.read_text()) if out_file.exists() else {}
    todo = [q for q in questions if q.get("answer_index") is not None and (not only or q["id"] in only)
            and (force or q["id"] not in done or (redo_flagged and done[q["id"]].get("issue")))]
    sem = asyncio.Semaphore(concurrency)
    images_dir = questions_file.parent / "images"

    async def one(q):
        async with sem:
            try:
                done[q["id"]] = await ground_question(q, secs, section_lesson, signs, images_dir)
            except Exception as exc:  # noqa: BLE001 - keep going; the question is retried next run
                log.warning("grounding.failed", q=q["id"], error=str(exc)[:200])
                return
        if len(done) % 20 == 0:
            out_file.write_text(json.dumps(done, indent=1, ensure_ascii=False))

    await asyncio.gather(*(one(q) for q in todo))
    out_file.write_text(json.dumps(dict(sorted(done.items())), indent=1, ensure_ascii=False))
    return len(todo)


DEFAULT_OUT = CONTENT_DIR / "question_grounding.json"
