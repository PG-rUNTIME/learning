"""Command-line tools. Run `llb --help` (or `python -m app.cli --help`)."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path


async def _init_db() -> None:
    from app.db.base import Base
    from app.db.session import get_engine

    engine = get_engine()
    async with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            from sqlalchemy import text

            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    print("Database tables are ready. (In production use `alembic upgrade head` instead.)")


async def _import_questions(path: str, activate_flagged: bool) -> None:
    from app.db.session import session_scope
    from app.services.content import import_questions

    async with session_scope() as db:
        r = await import_questions(db, Path(path), activate_flagged=activate_flagged)
    print(f"Imported: {r.created} new, {r.updated} updated, {r.images_copied} pictures copied, "
          f"{r.drafts} held as drafts for review, {r.duplicates} duplicates marked.")


async def _ingest(path: str, source: str | None) -> None:
    from app.db.session import session_scope
    from app.services.knowledge import ingest

    async with session_scope() as db:
        n = await ingest(db, Path(path), source_name=source)
    print(f"Stored {n} searchable chunks from {path}.")


async def _ocr(pdf: str, out: str, first: int, last: int | None) -> None:
    from app.services.ocr import ocr_pdf

    n = await ocr_pdf(Path(pdf), Path(out), first=first, last=last)
    print(f"{n} pages transcribed into {out}. Check the text, then run `llb ingest-highway-code {out}`.")


async def _make_admin(who: str) -> None:
    from sqlalchemy import select

    from app.core.security import normalize_phone
    from app.db.models import User
    from app.db.session import session_scope
    from app.services.auth import get_or_create_user

    async with session_scope() as db:
        if "@" in who:
            email = who.strip().lower()
            user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if user is None:
                raise SystemExit(f"No account for {email}. Create the account in the app first, then run this again.")
        else:
            user = await get_or_create_user(db, normalize_phone(who))
        user.is_admin = True
    print(f"{who} is now an admin.")


async def _set_password(email: str) -> None:
    import getpass

    from app.db.session import session_scope
    from app.services.auth import set_password_admin

    pw = getpass.getpass(f"New password for {email}: ")
    if pw != getpass.getpass("Type it again: "):
        raise SystemExit("The passwords don't match.")
    async with session_scope() as db:
        await set_password_admin(db, email, pw)
    print(f"Password changed for {email}. They have been signed out everywhere.")


async def _ask(question: str) -> None:
    from app.db.session import session_scope
    from app.services import tutor
    from app.services.auth import get_or_create_user

    async with session_scope() as db:
        user = await get_or_create_user(db, "000000000000")
        res = await tutor.ask(db, user, question, channel="cli")
    print(f"[{res.status}] {res.answer}")
    for src in res.sources:
        print(f"  - {src['section']} (page {src['page']}, score {src['score']})")


def _models() -> None:
    from app.core.config import get_settings
    from app.llm.registry import load_registry

    print(json.dumps(load_registry(get_settings().models_config_path).describe(), indent=2))


async def _import_course(content: str, signs: str | None) -> None:
    from pathlib import Path

    from app.db.session import session_scope
    from app.services.course import import_course

    async with session_scope() as db:
        stats = await import_course(db, Path(content), Path(signs) if signs else None)
    print("Imported: " + ", ".join(f"{v} {k}" for k, v in stats.items()))


async def _build_course(code: str, signs: str, only: list[str] | None, force: bool) -> None:
    from pathlib import Path

    from app.services.course_builder import CONTENT_DIR, build_course

    questions = Path(code).parent / "questions.json"
    done = await build_course(Path(code), Path(signs), CONTENT_DIR / "lessons", only=only, force=force,
                              questions_file=questions)
    print(f"Wrote {len(done)} lessons to {CONTENT_DIR / 'lessons'}. Next: llb narrate-course, then llb import-course.")


async def _check_course(code: str, signs: str, fix: bool, only: list[str] | None) -> None:
    from pathlib import Path

    from app.services.course_builder import CONTENT_DIR, check_course

    report = await check_course(Path(code), Path(signs), CONTENT_DIR / "lessons", fix=fix, only=only)
    for lesson_id, [r] in sorted(report.items()):
        if r["flags"]:
            print(f"{lesson_id}: {r['flags']} unsupported claim(s)" + (f", rewrote scenes {r['changed']}" if fix else ""))
    print("Done." + (" Run llb narrate-course, then llb import-course." if fix else ""))


async def _narrate(only: list[str] | None) -> None:
    from app.services.narration import narrate_course

    n = await narrate_course(only=only)
    print(f"Recorded {n} narration clips. Next: llb import-course.")


async def _ground(questions: str, code: str, signs: str, only: list[str] | None, force: bool) -> None:
    from pathlib import Path

    from app.services.question_grounding import DEFAULT_OUT, ground_questions

    n = await ground_questions(Path(questions), Path(code), Path(signs), DEFAULT_OUT, only=only, force=force)
    print(f"Grounded {n} questions in {DEFAULT_OUT}. Next: llb import-course.")


def _check() -> None:
    from app.core.config import get_settings

    problems = get_settings().validate_for_production()
    print("\n".join(f"✗ {p}" for p in problems) or "✓ Production settings look OK.")
    raise SystemExit(1 if problems else 0)


def _content_dir():
    from app.services.course_builder import CONTENT_DIR

    return CONTENT_DIR


def main() -> None:
    p = argparse.ArgumentParser(prog="llb", description="Learner licence backend tools")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="Create tables (development / first run)")
    q = sub.add_parser("import-questions", help="Load questions.json and its pictures")
    q.add_argument("path")
    q.add_argument("--activate-flagged", action="store_true", help="Also publish questions flagged for review")
    o = sub.add_parser("ocr-pdf", help="Transcribe a scanned PDF to text with a vision AI model")
    o.add_argument("pdf")
    o.add_argument("out")
    o.add_argument("--first", type=int, default=1)
    o.add_argument("--last", type=int)
    i = sub.add_parser("ingest-highway-code", help="Make a text/markdown/PDF file searchable by the tutor")
    i.add_argument("path")
    i.add_argument("--source", help="Name to store it under (default: file name)")
    a = sub.add_parser("make-admin", help="Give an existing account (email or phone) admin access")
    a.add_argument("who", help="e.g. you@gmail.com")
    sp = sub.add_parser("set-password", help="Reset someone's password (e.g. they forgot it)")
    sp.add_argument("email")
    ic = sub.add_parser("import-course", help="Load the course (lessons, voiceover, sign pictures, explanations)")
    ic.add_argument("--content", default=None, help="content folder (default: the one in this repo)")
    ic.add_argument("--signs", default=None, help="folder with signs.json and sign pictures")
    bc = sub.add_parser("build-course", help="Write the lessons from the highway code with the 'author' AI role")
    bc.add_argument("highway_code")
    bc.add_argument("signs")
    bc.add_argument("--only", nargs="*", help="lesson ids, e.g. l0302")
    bc.add_argument("--force", action="store_true", help="rewrite lessons that already exist")
    cc = sub.add_parser("check-course", help="Fact-check every lesson against the highway code")
    cc.add_argument("highway_code")
    cc.add_argument("signs")
    cc.add_argument("--fix", action="store_true", help="rewrite the scenes that make unsupported claims")
    cc.add_argument("--only", nargs="*")
    nc = sub.add_parser("narrate-course", help="Record the lesson voiceovers (needs GEMINI_API_KEY)")
    nc.add_argument("--only", nargs="*")
    gq = sub.add_parser("ground-questions", help="Tie each test question to the highway code and explain it")
    gq.add_argument("questions")
    gq.add_argument("highway_code")
    gq.add_argument("signs")
    gq.add_argument("--only", nargs="*")
    gq.add_argument("--force", action="store_true")
    k = sub.add_parser("ask", help="Ask the tutor a question from the terminal")
    k.add_argument("question")
    sub.add_parser("models", help="Show which AI models each role will use")
    sub.add_parser("check-config", help="Check settings are safe for production")
    args = p.parse_args()

    from app.core.config import get_settings
    from app.core.logging import configure_logging

    configure_logging(get_settings().log_level, json=False)
    if args.cmd == "models":
        return _models()
    if args.cmd == "check-config":
        return _check()
    coro = {
        "init-db": lambda: _init_db(),
        "import-questions": lambda: _import_questions(args.path, args.activate_flagged),
        "ocr-pdf": lambda: _ocr(args.pdf, args.out, args.first, args.last),
        "ingest-highway-code": lambda: _ingest(args.path, args.source),
        "make-admin": lambda: _make_admin(args.who),
        "set-password": lambda: _set_password(args.email),
        "ask": lambda: _ask(args.question),
        "import-course": lambda: _import_course(args.content or str(_content_dir()), args.signs),
        "build-course": lambda: _build_course(args.highway_code, args.signs, args.only, args.force),
        "narrate-course": lambda: _narrate(args.only),
        "check-course": lambda: _check_course(args.highway_code, args.signs, args.fix, args.only),
        "ground-questions": lambda: _ground(args.questions, args.highway_code, args.signs, args.only, args.force),
    }[args.cmd]()
    asyncio.run(coro)


if __name__ == "__main__":
    main()
