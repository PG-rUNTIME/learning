"""Highway code knowledge base: ingestion (chunk + embed) and semantic search."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import KnowledgeChunk
from app.llm import get_router

log = structlog.get_logger(__name__)

HEADING = re.compile(r"^(#{1,6}\s+.+|\d+(\.\d+)*\s+[A-Z][A-Za-z ,'&/-]{2,80}|[A-Z][A-Z0-9 ,'&/-]{4,80})$")


@dataclass
class Chunk:
    text: str
    section: str | None
    page: int | None


@dataclass
class SearchHit:
    id: str
    text: str
    section: str | None
    page: int | None
    source: str
    score: float


def read_document(path: Path) -> list[tuple[int | None, str]]:
    """Return [(page_number, text)] for .txt/.md files or PDFs that have a text layer."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        pages = [(i + 1, p.extract_text() or "") for i, p in enumerate(PdfReader(str(path)).pages)]
        if sum(len(t.strip()) for _, t in pages) < 200:
            raise ValueError(f"{path.name} has no text layer (it is a scan). Run `llb ocr-pdf` on it first.")
        return pages
    text = path.read_text(encoding="utf-8")
    # Pages produced by `llb ocr-pdf` are separated by '<!-- page N -->' markers.
    parts = re.split(r"<!--\s*page\s+(\d+)\s*-->", text)
    if len(parts) > 1:
        return [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]
    return [(None, text)]


NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2})?)\.?\s+(\S.*)$")
SMALL = {"and", "or", "of", "the", "to", "for", "on", "in", "a", "an", "by", "at", "its", "with"}


def tidy_heading(raw: str) -> str:
    """'2.7 ROAD JUNCTIONS' -> '2.7 Road junctions'; keeps sign codes like R201 and short acronyms."""
    t = raw.lstrip("# ").strip().rstrip(":").strip()
    if t.upper() != t:
        return t
    words = t.split()
    out = []
    for i, w in enumerate(words):
        if re.match(r"^[A-Z]{0,2}\(?[A-Z]?\)?\d", w) or w.strip("()-,") in {"ALV", "PSV", "DRABC"}:
            out.append(w)
        elif i == 0 or (i == 1 and NUMBERED.match(words[0] + " x")):
            out.append(w.capitalize())
        else:
            out.append(w.lower() if w.lower() in SMALL or len(out) else w.capitalize())
    return " ".join(out)


def split_sections(pages: list[tuple[int | None, str]]) -> list[tuple[str, int | None, str]]:
    """The whole document as (section path, first page, full text), in order. Used to build lessons."""
    out: list[list] = []
    numbered: str | None = None
    current: list | None = None
    for page, text in pages:
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            first = para.splitlines()[0].strip()
            if HEADING.match(first) and len(first) < 120 and "...." not in first:
                title = tidy_heading(first)
                if NUMBERED.match(title):
                    numbered = path = title
                else:
                    path = f"{numbered} › {title}" if numbered else title
                current = [path, page, ""]
                out.append(current)
                para = "\n".join(para.splitlines()[1:]).strip()
                if not para:
                    continue
            if current is None:
                current = ["Front matter", page, ""]
                out.append(current)
            current[2] = f"{current[2]}\n\n{para}".strip()
    return [(a, b, c) for a, b, c in out]


def chunk_document(pages: list[tuple[int | None, str]], max_chars: int = 1200, overlap: int = 150) -> list[Chunk]:
    """Split into chunks on headings and paragraphs. Each chunk keeps its place in the document, e.g.
    '2.7 Road junctions › Traffic circles', so answers can cite the exact numbered section."""
    chunks: list[Chunk] = []
    section: str | None = None
    numbered: str | None = None
    buf, buf_page = "", None

    def flush():
        nonlocal buf
        text = re.sub(r"[ \t]+", " ", buf).strip()
        if len(text) > 40:
            chunks.append(Chunk(text=text, section=section, page=buf_page))
        buf = text[-overlap:] if len(text) > overlap else ""

    for page, text in pages:
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            first = para.splitlines()[0].strip()
            if HEADING.match(first) and len(first) < 120 and "...." not in first:
                flush()
                buf = ""
                title = tidy_heading(first)
                if NUMBERED.match(title):
                    numbered = section = title
                else:
                    section = f"{numbered} › {title}" if numbered else title
            if buf_page is None or not buf:
                buf_page = page
            if len(buf) + len(para) > max_chars and buf:
                flush()
                buf_page = page
            while len(para) > max_chars:
                buf += "\n" + para[:max_chars]
                para = para[max_chars:]
                flush()
            buf = f"{buf}\n{para}" if buf else para
    flush()
    return chunks


async def ingest(db: AsyncSession, path: Path, *, source_name: str | None = None, replace: bool = True) -> int:
    """Chunk and embed a document. Returns the number of chunks stored."""
    path = Path(path)
    source = source_name or path.name
    chunks = chunk_document(read_document(path))
    if not chunks:
        raise ValueError("No text found to ingest.")
    texts = [f"{c.section}\n{c.text}" if c.section else c.text for c in chunks]
    vectors, model_alias = await get_router().embed(texts)
    if replace:
        await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.source == source))
    stored = 0
    for c, vec in zip(chunks, vectors, strict=True):
        h = hashlib.sha256(f"{source}|{c.section}|{c.text}".encode()).hexdigest()
        if not replace and await db.scalar(select(KnowledgeChunk.id).where(KnowledgeChunk.content_hash == h)):
            continue
        db.add(KnowledgeChunk(source=source, section=c.section, page=c.page, text=c.text, embedding=vec,
                              embedding_model=model_alias, content_hash=h))
        stored += 1
    await db.flush()
    log.info("knowledge.ingested", source=source, chunks=stored, model=model_alias)
    return stored


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _use_pgvector(db: AsyncSession) -> bool:
    return db.bind.dialect.name == "postgresql"


async def search(db: AsyncSession, query: str, k: int | None = None) -> list[SearchHit]:
    s = get_settings()
    k = k or s.rag_top_k
    if not await db.scalar(select(func.count()).select_from(KnowledgeChunk)):
        return []
    [qvec], model_alias = await get_router().embed([query])
    if _use_pgvector(db):
        from pgvector.sqlalchemy import Vector as PGVector
        from sqlalchemy import Float, bindparam

        # "<=>" is pgvector's cosine-distance operator (uses the HNSW index from the migration)
        dist = KnowledgeChunk.embedding.op("<=>", return_type=Float)(
            bindparam("query_vec", qvec, type_=PGVector(len(qvec))))
        rows = (await db.execute(select(KnowledgeChunk, dist.label("d"))
                                 .where(KnowledgeChunk.embedding_model == model_alias)
                                 .order_by(dist).limit(k))).all()
        hits = [(c, 1 - float(d)) for c, d in rows]
    else:
        rows = (await db.execute(select(KnowledgeChunk).where(KnowledgeChunk.embedding_model == model_alias)))
        scored = [(c, _cosine(qvec, c.embedding)) for c in rows.scalars()]
        hits = sorted(scored, key=lambda x: x[1], reverse=True)[:k]
    if not hits:
        log.warning("knowledge.model_mismatch", query_model=model_alias,
                    hint="Chunks were embedded with a different model; re-run ingestion.")
    return [SearchHit(id=c.id, text=c.text, section=c.section, page=c.page, source=c.source, score=round(sc, 4))
            for c, sc in hits]
