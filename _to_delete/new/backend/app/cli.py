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


async def _make_admin(phone: str) -> None:
    from app.core.security import normalize_phone
    from app.db.session import session_scope
    from app.services.auth import get_or_create_user

    async with session_scope() as db:
        user = await get_or_create_user(db, normalize_phone(phone))
        user.is_admin = True
    print(f"{user.phone} is now an admin.")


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


def _check() -> None:
    from app.core.config import get_settings

    problems = get_settings().validate_for_production()
    print("\n".join(f"✗ {p}" for p in problems) or "✓ Production settings look OK.")
    raise SystemExit(1 if problems else 0)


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
    a = sub.add_parser("make-admin", help="Give a phone number admin access")
    a.add_argument("phone")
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
        "make-admin": lambda: _make_admin(args.phone),
        "ask": lambda: _ask(args.question),
    }[args.cmd]()
    asyncio.run(coro)


if __name__ == "__main__":
    main()
