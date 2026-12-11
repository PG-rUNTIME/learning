"""Importing and managing the question bank."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Question


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    images_copied: int = 0
    drafts: int = 0
    duplicates: int = 0


def _fingerprint(text: str, options: list[str], image_bytes: bytes | None) -> str:
    norm = re.sub(r"\W+", " ", text.lower()).strip()
    opts = "|".join(sorted(re.sub(r"\W+", " ", o.lower()).strip() for o in options))
    img = hashlib.md5(image_bytes).hexdigest() if image_bytes else ""
    return f"{norm}#{opts}#{img}"


async def import_questions(db: AsyncSession, json_path: Path, *, activate_flagged: bool = False,
                           overwrite_reviewed: bool = False) -> ImportReport:
    """Load questions.json (from the PDF extraction) and copy its pictures into MEDIA_DIR.

    Questions flagged for review are imported as drafts (not shown to learners) unless
    ``activate_flagged`` is set. Exact repeats across practice tests are kept but marked
    as duplicates so learners don't see the same question twice in one round.
    Questions edited by an admin (source.reviewed = true) are not overwritten unless asked.
    """
    s = get_settings()
    json_path = Path(json_path)
    items = json.loads(json_path.read_text())
    media = Path(s.media_dir) / "questions"
    media.mkdir(parents=True, exist_ok=True)
    report = ImportReport()
    seen: dict[str, str] = {}

    existing = {q.id: q for q in (await db.execute(select(Question))).scalars()}
    for it in items:
        image_rel, image_bytes = None, None
        if it.get("image"):
            src = json_path.parent / it["image"]
            if src.exists():
                image_bytes = src.read_bytes()
                dest = media / src.name
                if not dest.exists() or dest.read_bytes() != image_bytes:
                    shutil.copyfile(src, dest)
                    report.images_copied += 1
                image_rel = f"questions/{src.name}"
        fp = _fingerprint(it["question"], it["options"], image_bytes)
        duplicate_of = seen.get(fp)
        if duplicate_of is None:
            seen[fp] = it["id"]
        else:
            report.duplicates += 1
        flagged = bool(it.get("needs_review")) or it.get("answer_index") is None
        status = "active" if (activate_flagged or not flagged) else "draft"
        report.drafts += status == "draft"
        values = dict(test_number=it.get("test_number"), topic=it.get("topic") or "general_rules",
                      text=it["question"], image_path=image_rel, options=it["options"],
                      answer_index=it.get("answer_index"), needs_review=flagged,
                      review_notes=it.get("review_notes") or [], source=it.get("source") or {},
                      duplicate_of=duplicate_of)
        q = existing.get(it["id"])
        if q is None:
            db.add(Question(id=it["id"], status=status, **values))
            report.created += 1
        elif overwrite_reviewed or not (q.source or {}).get("reviewed"):
            for k, v in values.items():
                setattr(q, k, v)
            q.status = status if q.status != "retired" else "retired"
            report.updated += 1
    await db.flush()
    return report
