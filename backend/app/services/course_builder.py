"""Builds the learner's licence course from the highway code.

`llb build-course` writes one JSON file per lesson into content/lessons/. Every lesson is written by the
"author" AI role from the exact highway code sections listed in content/course_outline.yml, and is then
checked here: quotes must appear word for word in the code, signs must exist in the sign catalogue,
animations must be ones the web player can draw, and quick checks must be well formed. Files that fail are
rewritten with the problems fed back, so what ships is grounded in the code.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

import structlog
import yaml

from app.llm import get_router
from app.services.knowledge import read_document, split_sections

log = structlog.get_logger()

# In Docker the package lives in site-packages, so the image sets CONTENT_DIR=/app/content.
CONTENT_DIR = Path(os.environ.get("CONTENT_DIR") or Path(__file__).resolve().parents[2] / "content")

# Animations the web player can draw (web/src/features/learn/scenarios.ts). Keep the two lists in step.
SCENARIOS: dict[str, str] = {
    "keep_left": "cars driving on the LEFT side of a two-way road (Zimbabwe drives on the left)",
    "meeting_oncoming": "two cars passing each other on a narrow road, each keeping well to its left",
    "following_distance": "a car following another with a safe gap that is highlighted",
    "lane_change": "a car on a multi-lane road signals, checks and moves into the next lane",
    "being_overtaken": "a car being overtaken keeps left and does not speed up",
    "overtaking": "a car signals, overtakes a slow truck on the right and returns to the left",
    "no_overtaking_bend": "a car stays behind a truck before a blind bend while an oncoming car appears around it",
    "crossroads_yield_right": "at an uncontrolled crossroads a car gives way to a vehicle approaching from its RIGHT",
    "turn_left": "a car keeps to the far left, signals and turns left at a T-junction",
    "turn_right": "a car moves to the right of its side of the road, waits for oncoming traffic, then turns right",
    "major_minor": "a car on a minor road waits at the junction until cross traffic on the major road has passed",
    "traffic_circle": "a car waits for traffic already circulating (clockwise) and enters when there is room",
    "box_junction": "a car waits outside a yellow box junction until its exit is clear",
    "stop_sign": "a car comes to a complete stop at the stop line, looks both ways, then goes",
    "traffic_lights": "traffic lights change; the car stops on red and moves on green",
    "pedestrian_crossing": "a car stops for pedestrians on a zebra crossing",
    "school_zone": "children cross near a school; the car slows right down and stops",
    "bus_stop": "a bus stopped at a bus stop with passengers getting off; the car slows and passes with care",
    "emergency_vehicle": "an ambulance with flashing lights approaches; cars move left and stop until it passes",
    "motorcade": "a state motorcade approaches; cars pull off the road and stop",
    "cyclist": "a car slows and passes a cyclist leaving plenty of room",
    "animals": "cattle cross the road; the car slows down and stops",
    "railway_crossing": "a car stops before a level crossing while a train passes",
    "road_works": "a car slows past cones and a flagman at road works",
    "breakdown": "a broken-down car pulled off the road with hazard lights and a warning triangle behind it",
    "parallel_parking": "a car reverses into a parking space parallel to the kerb",
    "night_driving": "at night a car dips its headlights when an oncoming car approaches",
    "speed_zone": "a car slows down when entering a lower speed limit zone",
    "police_control": "a police officer at an intersection stops one direction and waves the other through",
    "heavy_vehicle": "a long heavy vehicle turning needs extra room; a car waits behind",
}
WEATHER = {"day", "dusk", "rain", "night"}

ICONS = ["check", "x", "warning", "car", "truck", "bus", "bike", "motorbike", "pedestrian", "child", "animal",
         "clock", "speed", "light", "phone", "alcohol", "seatbelt", "eye", "hand", "road", "sign", "info",
         "licence", "first_aid", "parking", "train", "night", "rain", "tool", "police"]

SCENE_TYPES = {"title", "points", "rule", "dodont", "number", "signs", "scenario", "recap",
               "question", "exam", "sign_focus", "steps", "compare"}

# Stock phrases that made the first version feel repetitive. Openers and closers must be fresh.
BANNED = ["welcome", "today we will", "today we'll", "in this lesson", "let's review", "lets review", "to recap",
          "let's recap", "let's look at", "stay safe", "keep everyone safe", "happy driving", "great job"]

WORDS_PER_MINUTE = 150


def target_minutes(src: "LessonSource") -> int:
    """Roughly one minute of teaching per 700 characters of highway code text, between 3 and 7 minutes."""
    return max(3, min(7, round(len(src.text) / 700)))


@dataclass
class LessonSource:
    module: dict
    lesson: dict
    sections: list[tuple[str, int | None, str]]

    @property
    def text(self) -> str:
        return "\n\n".join(f"### {path} (page {page})\n{text}" for path, page, text in self.sections)


def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    s = re.sub(r"\*\*|__|\[[^\]]*\]", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def load_outline(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CONTENT_DIR / "course_outline.yml").read_text())


def lesson_sources(outline: dict, code_path: Path) -> list[LessonSource]:
    secs = split_sections(read_document(code_path))
    used: set[str] = set()
    out: list[LessonSource] = []
    for m in outline["modules"]:
        for lesson in m["lessons"]:
            picked = []
            for path, page, text in secs:
                match = any((path == p.strip()) if lesson.get("only_exact") else path.startswith(p)
                            for p in lesson["sections"])
                if match and not any(x in path for x in lesson.get("exclude", [])):
                    picked.append((path, page, text))
                    used.add(path)
            out.append(LessonSource(m, lesson, picked))
    for src in out:  # lessons that collect whatever is left of a chapter (e.g. the 18.2 symbol list)
        if prefix := src.lesson.get("rest_of"):
            src.sections += [s for s in secs if s[0].startswith(prefix) and s[0] not in used]
    return out


def load_signs(signs_dir: Path) -> list[dict]:
    f = signs_dir / "signs.json"
    return json.loads(f.read_text()) if f.exists() else []


RULES_PROMPT = """You are preparing a learner's licence lesson for Zimbabwe (VID test). Read the Highway Code text and list
EVERY separate rule, fact, number, sign meaning or procedure a learner must know from it, in the order they appear.
Merge only true duplicates. Skip page furniture (headings, page numbers, figure captions).

HIGHWAY CODE TEXT:
{source}

Return JSON: {{"rules": [{{"id": "r1", "rule": "<the rule in plain words, max 30 words>",
"anchor": "<5-20 words copied EXACTLY from the text that state it>", "section": "<the ### section name>"}}]}}"""

SCRIPT_PROMPT = """You are the scriptwriter and director of an animated, narrated video lesson for a learner's licence
course in Zimbabwe (VID test). Learners are often 16-25, on a phone, with English as a second language. Use clear,
warm, conversational English with short sentences, concrete local examples (kombis, ZUPCO buses, cattle on rural
roads, school children, Harare and Bulawayo traffic) and NO filler. Zimbabwe drives on the LEFT.

The ONLY source of truth is the Highway Code text below. Local examples (places, vehicles, people) may add colour,
but every claim about a rule, sign, colour, shape, number, penalty or consequence must be stated in the text.
Do not invent reasons or consequences the text does not give; say "the code says" instead of guessing.

MODULE: {module}
LESSON {position}: {title}

HIGHWAY CODE TEXT:
{source}

RULES THIS LESSON MUST TEACH (every id must be covered by at least one scene's "covers"):
{rules}

REAL VID TEST QUESTIONS ABOUT THIS LESSON (for "exam" scenes; id | question | correct answer | has picture):
{questions}

ROAD SIGN PICTURES (id | code | name):
{signs}

ANIMATIONS (preset | what it shows):
{scenarios}

LENGTH: about {minutes} minutes of narration in total (~{words} words), in {scenes_min}-{scenes_max} scenes.
Each narration is 2-5 sentences (25-75 words). Explain WHY each rule exists and what goes wrong when it is broken.

VARIETY (this matters - the first version was boring and repetitive):
- Open with a hook: a real situation, a surprising fact or a question, not a greeting. Never start with
  "Welcome", "Today we will", "In this lesson", and never use "Let's review", "To recap", "Stay safe",
  "Keep everyone safe". Vary sentence openings.
- Use at least 7 different scene types. Never put two scenes of the same type next to each other.
- Include: at least 2 "scenario" scenes when any animation fits (never the same preset twice), at least 2
  "question" scenes spread through the lesson, an "exam" scene for each of up to 2 real test questions above
  (prefer ones with pictures), and "sign_focus"/"signs" scenes whenever the text describes signs in the picture list.
- Only the last scene is a "recap".

SCENE TYPES (every scene has "narration" and "covers": [rule ids it teaches]; never read out section numbers):
- {{"type":"title","heading":"<lesson title or a sharper version>","subheading":"<the hook in max 12 words>"}}
- {{"type":"scenario","preset":"<preset>","weather":"day|dusk|rain|night","rotated":true|false,
   "beats":[{{"at":0.0-1.0,"text":"<on-screen caption, max 8 words>","tone":"good|bad|info"}}, 1-3 beats in time order]}}
   The narration talks the learner through what happens in the animation.
- {{"type":"points","heading":"...","items":[{{"icon":"<icon>","text":"<max 14 words>"}}, 2-5]}}
- {{"type":"rule","quote":"<8-35 words copied EXACTLY from the text>","section":"<### section name>"}}
- {{"type":"dodont","heading":"...","do":["<max 12 words>", 2-4],"dont":["<max 12 words>", 2-4]}}
- {{"type":"compare","heading":"...","wrong":{{"title":"<max 6 words>","text":"<max 25 words>"}},
   "right":{{"title":"<max 6 words>","text":"<max 25 words>"}}}}
- {{"type":"steps","heading":"...","steps":["<max 14 words>", 3-6]}}   (procedures, in order)
- {{"type":"number","value":"<number from the text>","unit":"<unit>","caption":"<max 14 words>"}}
- {{"type":"signs","heading":"...","signs":["<sign id>", 2-4]}}
- {{"type":"sign_focus","sign":"<sign id>","facts":["<shape/colour/meaning/what to do, max 10 words>", 2-4]}}
- {{"type":"question","question":"<max 25 words>","options":["A","B","C"],"answer_index":0-2,
   "narration":"<asks the question and invites the learner to think; do not give the answer>",
   "reveal_narration":"<gives the answer and explains why from the code, 2-4 sentences>"}}
- {{"type":"exam","question_id":"<id from the real test questions>","narration":"<how to read the picture,
   which rule decides it, and which answer is right and why, 3-5 sentences>"}}
- {{"type":"recap","items":["<max 14 words>", 4-6]}}
Icons: {icons}

Return JSON: {{"summary": "<what the learner can do after this lesson, one sentence>", "scenes": [...],
"checks": [3-4 questions {{"question","options":[3],"answer_index","why","section"}}, different from the
"question" scenes], "flashcards": [5-8 {{"front","back","sign"?}}]}}"""


def _sign_lines(signs: list[dict], source_text: str) -> str:
    text = source_text.lower()
    pages = set(re.findall(r"\(page (\d+)\)", source_text))
    rel = [s for s in signs if (s["code"] and s["code"].lower() in text) or str(s["page"]) in pages
           or (len(s["name"]) > 5 and s["name"].lower() in text)]
    return "\n".join(f'{s["id"]} | {s["code"] or "-"} | {s["name"]}' for s in rel) or "(none for this lesson)"


def _match_section(raw: str | None, names: set[str]) -> str | None:
    """Accepts '### 2.2 Your everyday driving (page 5)' and similar; returns the exact section name."""
    if not raw:
        return None
    t = re.sub(r"\s*\(page \d+\)\s*$", "", raw.strip().lstrip("#").strip())
    if t in names:
        return t
    hits = [n for n in names if _norm(n) == _norm(t) or _norm(n).startswith(_norm(t)) or _norm(t).startswith(_norm(n))]
    return max(hits, key=len) if hits else None


def _lesson_questions(lesson_id: str, questions: list[dict], grounding: dict) -> list[dict]:
    out = []
    for q in questions:
        g = grounding.get(q["id"]) or {}
        if g.get("lesson_id") == lesson_id and q.get("answer_index") is not None and not g.get("issue"):
            out.append({"id": q["id"], "text": q["question"], "answer": q["options"][q["answer_index"]],
                        "picture": bool(q.get("image"))})
    out.sort(key=lambda x: not x["picture"])
    return out[:12]


def validate(lesson: dict, src: LessonSource, sign_ids: set[str], rules: list[dict] | None = None,
             question_ids: set[str] | None = None, minutes: int | None = None) -> list[str]:
    problems: list[str] = []
    source_norm = _norm(src.text)
    section_names = {p for p, _, _ in src.sections}
    scenes = lesson.get("scenes") or []
    lo, hi = (minutes * 3 + 2, minutes * 5 + 4) if minutes else (5, 11)
    if not lo <= len(scenes) <= hi:
        problems.append(f"use {lo}-{hi} scenes (got {len(scenes)})")
    if scenes and scenes[0].get("type") != "title":
        problems.append("the first scene must be type 'title'")
    if scenes and scenes[-1].get("type") != "recap":
        problems.append("the last scene must be type 'recap'")
    if not any(s.get("type") == "rule" for s in scenes):
        problems.append("include at least one 'rule' scene")
    if minutes:
        words = sum(len((s.get("narration") or "").split()) + len((s.get("reveal_narration") or "").split())
                    for s in scenes)
        target = minutes * WORDS_PER_MINUTE
        if words < target * 0.75:
            problems.append(f"the narration is too short: {words} words, write about {target}")
        types = [s.get("type") for s in scenes]
        if len(set(types)) < 6:
            problems.append("use at least 7 different scene types")
        for i in range(1, len(types)):
            if types[i] == types[i - 1]:
                problems.append(f"scenes {i - 1} and {i} are both '{types[i]}'; never repeat a type back to back")
        if sum(t == "question" for t in types) < 2:
            problems.append("include at least 2 'question' scenes")
        if sum(t == "recap" for t in types) > 1:
            problems.append("only the last scene may be a recap")
        presets = [s.get("preset") for s in scenes if s.get("type") == "scenario"]
        if len(presets) != len(set(presets)):
            problems.append("never use the same animation preset twice in a lesson")
        all_text = " ".join(f"{s.get('narration', '')} {s.get('reveal_narration', '')}" for s in scenes).lower()
        used = [b for b in BANNED if re.search(rf"\b{re.escape(b)}\b", all_text)]
        if used:
            problems.append(f"do not use these stock phrases: {used}")
    if rules:
        covered = {r for s in scenes for r in (s.get("covers") or [])}
        missing = [r["id"] for r in rules if r["id"] not in covered]
        if len(missing) > max(1, len(rules) // 12):
            problems.append(f"these rules are not taught by any scene (add them to 'covers' of scenes that teach "
                            f"them, or add scenes): {missing}")
    for i, s in enumerate(scenes):
        t = s.get("type")
        if t not in SCENE_TYPES:
            problems.append(f"scene {i}: unknown type {t!r}")
            continue
        narration = s.get("narration") or ""
        if not narration or len(narration.split()) > 95:
            problems.append(f"scene {i}: narration must be 2-5 sentences, at most 75 words")
        if t == "rule":
            q = _norm(s.get("quote", ""))
            if len(q.split()) < 5 or q not in source_norm:
                problems.append(f"scene {i}: the quote is not copied exactly from the highway code text: "
                                f"{s.get('quote')!r}")
            s["section"] = _match_section(s.get("section"), section_names) or s.get("section")
            if s.get("section") not in section_names:
                problems.append(f"scene {i}: section must be one of the ### names, got {s.get('section')!r}")
        if t == "signs":
            bad = [x for x in s.get("signs", []) if x not in sign_ids]
            if bad or not s.get("signs"):
                problems.append(f"scene {i}: unknown sign ids {bad}")
        if t == "sign_focus" and s.get("sign") not in sign_ids:
            problems.append(f"scene {i}: unknown sign id {s.get('sign')!r}")
        if t == "scenario":
            if s.get("preset") not in SCENARIOS:
                problems.append(f"scene {i}: unknown preset {s.get('preset')!r}")
            if s.get("weather") not in WEATHER:
                s["weather"] = "day"
            beats = [b for b in s.get("beats") or [] if isinstance(b, dict) and b.get("text")]
            for b in beats:
                b["at"] = max(0.0, min(0.9, float(b.get("at") or 0)))
                b["tone"] = b.get("tone") if b.get("tone") in ("good", "bad", "info") else "info"
            s["beats"] = sorted(beats, key=lambda b: b["at"])[:3]
        if t == "question":
            if len(s.get("options") or []) != 3 or s.get("answer_index") not in (0, 1, 2) or not s.get("reveal_narration"):
                problems.append(f"scene {i}: a question needs 3 options, answer_index and reveal_narration")
        if t == "exam" and (question_ids is not None and s.get("question_id") not in question_ids):
            problems.append(f"scene {i}: question_id must be one of the real test question ids listed")
        if t == "points":
            for it in s.get("items", []):
                if it.get("icon") not in ICONS:
                    it["icon"] = "info"
        if t == "number" and _norm(str(s.get("value", ""))) not in source_norm:
            problems.append(f"scene {i}: the number {s.get('value')!r} does not appear in the text")
        if t == "compare" and not (isinstance(s.get("wrong"), dict) and isinstance(s.get("right"), dict)):
            problems.append(f"scene {i}: compare needs 'wrong' and 'right' objects")
        if t == "steps" and not 2 <= len(s.get("steps") or []) <= 7:
            problems.append(f"scene {i}: steps needs 3-6 steps")
    checks = lesson.get("checks") or []
    if not 3 <= len(checks) <= 4:
        problems.append("write 3 or 4 checks")
    for i, c in enumerate(checks):
        if len(c.get("options", [])) != 3 or c.get("answer_index") not in (0, 1, 2):
            problems.append(f"check {i}: needs exactly 3 options and answer_index 0-2")
        c["section"] = _match_section(c.get("section"), section_names) or c.get("section")
        if c.get("section") not in section_names:
            problems.append(f"check {i}: section must be one of the ### names")
    for f in lesson.get("flashcards") or []:
        if f.get("sign") and f["sign"] not in sign_ids:
            f.pop("sign")
    if not 3 <= len(lesson.get("flashcards") or []) <= 10:
        problems.append("write 5-8 flashcards")
    return problems


FACTCHECK_PROMPT = """You are fact-checking a driving lesson script against Zimbabwe's Highway Code.

HIGHWAY CODE TEXT (the only source of truth):
{source}

SCRIPT (scene index: on-screen text and narration):
{script}

List every statement about rules, signs (meaning, shape, colour), numbers, procedures, penalties or consequences
that the Highway Code text does NOT support, or that contradicts it. Local colour (place names, kinds of vehicles,
imagined situations) is fine. Return JSON: {{"unsupported": [{{"scene": <index>, "claim": "<the statement>",
"fix": "<how to change it so it matches the code, or 'remove'>"}}]}} ({{"unsupported": []}} if everything is supported)."""


def _script_text(scenes: list[dict]) -> str:
    keys = ("heading", "subheading", "items", "quote", "do", "dont", "caption", "value", "unit", "steps", "facts",
            "wrong", "right", "question", "options", "beats", "narration", "reveal_narration")
    return "\n".join(f"{i}: " + json.dumps({k: s[k] for k in keys if k in s}, ensure_ascii=False)
                     for i, s in enumerate(scenes))


async def fact_check(src: LessonSource, scenes: list[dict]) -> list[dict]:
    for _ in range(3):
        _, raw = await _ask_json([{"role": "user", "content": FACTCHECK_PROMPT.format(
            source=src.text, script=_script_text(scenes))}], 24000)
        try:
            return [u for u in json.loads(raw).get("unsupported", []) if u.get("claim")]
        except (json.JSONDecodeError, AttributeError):
            continue
    raise RuntimeError("the fact-check reply could not be read")


async def _ask_json(messages: list[dict], max_tokens: int):
    res = await get_router().complete("author", messages, max_tokens=max_tokens, json_mode=True)
    raw = re.sub(r"^```(?:json)?|```$", "", res.text.strip()).strip()
    return res, raw


async def extract_rules(src: LessonSource) -> list[dict]:
    """Step 1: every rule the lesson must teach, each anchored to words that are really in the code."""
    source_norm = _norm(src.text)
    for _ in range(3):
        _, raw = await _ask_json([{"role": "user", "content": RULES_PROMPT.format(source=src.text)}], 32000)
        try:
            rules = json.loads(raw)["rules"]
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        rules = [r for r in rules if r.get("rule") and _norm(r.get("anchor", "")) in source_norm]
        if rules:
            for i, r in enumerate(rules, 1):
                r["id"] = f"r{i}"
            return rules
    raise RuntimeError(f"{src.lesson['id']}: could not list the rules")


async def build_lesson(src: LessonSource, signs: list[dict], *, position: int = 1, questions: list[dict] | None = None,
                       attempts: int = 4) -> dict:
    sign_ids = {s["id"] for s in signs}
    rules = await extract_rules(src)
    minutes = target_minutes(src)
    qs = questions or []
    prompt = SCRIPT_PROMPT.format(
        module=src.module["title"], title=src.lesson["title"], position=position, source=src.text,
        rules="\n".join(f'{r["id"]}: {r["rule"]}' for r in rules),
        questions="\n".join(f'{q["id"]} | {q["text"]} | {q["answer"]} | {"picture" if q["picture"] else "no picture"}'
                            for q in qs) or "(none)",
        signs=_sign_lines(signs, src.text), icons=", ".join(ICONS),
        scenarios="\n".join(f"{k} | {v}" for k, v in SCENARIOS.items()),
        minutes=minutes, words=minutes * WORDS_PER_MINUTE, scenes_min=minutes * 3 + 2, scenes_max=minutes * 5 + 2)
    messages = [{"role": "user", "content": prompt}]
    problems: list[str] = []
    best: tuple[int, dict] | None = None
    for attempt in range(attempts):
        res, raw = await _ask_json(messages, 32000)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            problems = ["the reply was not valid JSON; return only the JSON object"]
        else:
            problems = validate(data, src, sign_ids, rules, {q["id"] for q in qs}, minutes)
            if not problems and attempt < attempts - 1:
                wrong = await fact_check(src, data["scenes"])
                problems = [f'scene {u.get("scene")}: "{u["claim"]}" is not supported by the highway code text '
                            f'({u.get("fix") or "fix or remove it"})' for u in wrong]
                if problems:
                    log.info("course.fact_check", lesson=src.lesson["id"], unsupported=len(problems))
            hard = [p for p in problems if "not copied exactly" in p or "unknown" in p or "question_id" in p
                    or "does not appear" in p or "section must be" in p or "not supported by" in p]
            if not problems or (attempt == attempts - 1 and not hard):
                if problems:
                    log.warning("course.lesson_accepted_with_notes", lesson=src.lesson["id"], notes=problems[:4])
                return {
                    "id": src.lesson["id"], "module_id": src.module["id"], "title": src.lesson["title"],
                    "summary": data["summary"], "sections": [p for p, _, _ in src.sections],
                    "rules": rules, "minutes_target": minutes,
                    "scenes": data["scenes"], "checks": data["checks"], "flashcards": data["flashcards"],
                    "model": res.model_alias,
                }
            if best is None or len(problems) < best[0]:
                best = (len(problems), data)
        messages = messages[:1] + [{"role": "assistant", "content": raw},
                                   {"role": "user", "content": "Fix these problems and return the whole JSON "
                                    "again:\n- " + "\n- ".join(problems)}]
        log.warning("course.lesson_retry", lesson=src.lesson["id"], attempt=attempt + 1, problems=problems[:5])
    raise RuntimeError(f"{src.lesson['id']}: could not produce a valid lesson: {problems[:5]}")


async def build_course(code_path: Path, signs_dir: Path, out_dir: Path, *, only: list[str] | None = None,
                       force: bool = False, concurrency: int = 4, questions_file: Path | None = None) -> list[str]:
    outline = load_outline()
    signs = load_signs(signs_dir)
    questions: list[dict] = []
    grounding: dict = {}
    if questions_file and questions_file.exists():
        raw = json.loads(questions_file.read_text())
        questions = raw["questions"] if isinstance(raw, dict) else raw
    gfile = CONTENT_DIR / "question_grounding.json"
    if gfile.exists():
        grounding = json.loads(gfile.read_text())
    out_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(concurrency)
    done: list[str] = []
    sources = lesson_sources(outline, code_path)

    async def one(position: int, src: LessonSource):
        target = out_dir / f"{src.lesson['id']}.json"
        if (only and src.lesson["id"] not in only) or (target.exists() and not force):
            return
        async with sem:
            lesson = await build_lesson(src, signs, position=position,
                                        questions=_lesson_questions(src.lesson["id"], questions, grounding))
        target.write_text(json.dumps(lesson, indent=1, ensure_ascii=False))
        done.append(src.lesson["id"])
        log.info("course.lesson_written", lesson=src.lesson["id"], scenes=len(lesson["scenes"]))

    results = await asyncio.gather(*(one(i + 1, s) for i, s in enumerate(sources)), return_exceptions=True)
    for r in results:
        if isinstance(r, Exception):
            log.error("course.lesson_failed", error=str(r)[:300])
    return done


REVISE_PROMPT = """A fact-checker flagged some scenes of this driving lesson as not supported by Zimbabwe's Highway Code.

HIGHWAY CODE TEXT (the only source of truth):
{source}

FLAGGED (scene index: claim -> suggested fix):
{flags}

THE FLAGGED SCENES AS THEY ARE NOW:
{scenes}

For each flagged scene return a corrected version of the WHOLE scene (same "type" and fields). Fix only what is
wrong; keep the style, length and everything that is supported. If a flag is a false alarm (for example the
"claim" is a question, a caption that merely restates a rule in the text, or local colour), return the scene
unchanged. Quotes in "rule" scenes must stay copied exactly from the text.
Return JSON: {{"scenes": {{"<index>": <scene>, ...}}}}"""


async def revise_lesson(lesson: dict, src: LessonSource, flags: list[dict], sign_ids: set[str]) -> list[int]:
    """Rewrites only the flagged scenes. Returns the indexes that changed."""
    idx = sorted({int(u["scene"]) for u in flags if str(u.get("scene", "")).isdigit()
                  and int(u["scene"]) < len(lesson["scenes"])})
    if not idx:
        return []
    _, raw = await _ask_json([{"role": "user", "content": REVISE_PROMPT.format(
        source=src.text,
        flags="\n".join(f'{u["scene"]}: {u["claim"]} -> {u.get("fix", "")}' for u in flags),
        scenes="\n".join(f"{i}: {json.dumps(lesson['scenes'][i], ensure_ascii=False)}" for i in idx))}], 32000)
    try:
        new = json.loads(raw)["scenes"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return []
    changed = []
    for k, scene in new.items():
        i = int(k)
        if i not in idx or not isinstance(scene, dict) or scene.get("type") != lesson["scenes"][i]["type"]:
            continue
        scene["covers"] = lesson["scenes"][i].get("covers", [])
        trial = {**lesson, "scenes": [*lesson["scenes"][:i], scene, *lesson["scenes"][i + 1:]]}
        if any(p.startswith(f"scene {i}:") for p in validate(trial, src, sign_ids)):
            continue  # e.g. a quote that is no longer word for word: keep the old scene
        if scene != lesson["scenes"][i]:
            for key in ("audio", "duration", "reveal_audio", "reveal_duration"):
                scene.pop(key, None)  # re-recorded by narrate-course
            lesson["scenes"][i] = scene
            changed.append(i)
    return changed


async def check_course(code_path: Path, signs_dir: Path, lessons_dir: Path, *, fix: bool = False,
                       only: list[str] | None = None, concurrency: int = 6) -> dict[str, list]:
    """Fact-checks every lesson against its sections; with fix=True rewrites the flagged scenes."""
    sources = {s.lesson["id"]: s for s in lesson_sources(load_outline(), code_path)}
    sign_ids = {s["id"] for s in load_signs(signs_dir)}
    sem = asyncio.Semaphore(concurrency)
    report: dict[str, list] = {}

    async def one(f: Path):
        lesson = json.loads(f.read_text())
        src = sources.get(lesson["id"])
        if src is None:
            return
        async with sem:
            flags = await fact_check(src, lesson["scenes"])
            changed = await revise_lesson(lesson, src, flags, sign_ids) if fix and flags else []
        if changed:
            f.write_text(json.dumps(lesson, indent=1, ensure_ascii=False))
        report[lesson["id"]] = [{"flags": len(flags), "changed": changed}]

    await asyncio.gather(*(one(f) for f in sorted(lessons_dir.glob("*.json")) if not only or f.stem in only))
    return report
