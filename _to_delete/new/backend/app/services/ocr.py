"""Turn a scanned PDF (like the highway code booklet) into text using a vision AI model."""

from __future__ import annotations

import base64
import io
from pathlib import Path

import structlog

from app.llm import LLMUnavailableError, get_router

log = structlog.get_logger(__name__)

PROMPT = """Transcribe this scanned page from Zimbabwe's Highway Code exactly as written.
- The scan may show two booklet pages side by side: transcribe the left page fully, then the right page.
- Keep headings on their own line, starting with '## '.
- For road-sign pictures, write a short description in brackets, e.g. [Sign: red triangle with a child].
- Ignore page furniture such as advert footers. Do not summarise or add anything."""


def _halves(jpeg: bytes) -> list[bytes]:
    """Split a two-page booklet spread into left and right halves."""
    from PIL import Image

    img = Image.open(io.BytesIO(jpeg))
    w, h = img.size
    out = []
    for box in ((0, 0, w // 2, h), (w // 2, 0, w, h)):
        buf = io.BytesIO()
        img.crop(box).save(buf, format="JPEG", quality=85)
        out.append(buf.getvalue())
    return out


async def _transcribe(image: bytes) -> str:
    b64 = base64.b64encode(image).decode()
    res = await get_router().complete("ocr", [{"role": "user", "content": [
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
    ]}], max_tokens=4000, temperature=0)
    return res.text.strip()


def render_pages(pdf_path: Path, scale: float = 2.0) -> list[bytes]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    images = []
    for i in range(len(pdf)):
        bitmap = pdf[i].render(scale=scale)
        buf = io.BytesIO()
        bitmap.to_pil().convert("RGB").save(buf, format="JPEG", quality=85)
        images.append(buf.getvalue())
    return images


async def ocr_pdf(pdf_path: Path, out_path: Path, *, first: int = 1, last: int | None = None) -> int:
    """Write '<!-- page N -->'-separated text to out_path. Resumable: existing pages are kept."""
    pages = render_pages(pdf_path)
    last = last or len(pages)
    done: dict[int, str] = {}
    if out_path.exists():
        import re

        parts = re.split(r"<!--\s*page\s+(\d+)\s*-->", out_path.read_text(encoding="utf-8"))
        done = {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    failed = []
    for n in range(first, last + 1):
        if n in done:
            continue
        try:
            text = await _transcribe(pages[n - 1])
        except LLMUnavailableError:
            # Some providers' filters block a whole spread; halves usually go through.
            try:
                text = "\n\n".join([await _transcribe(half) for half in _halves(pages[n - 1])])
            except LLMUnavailableError as exc:
                log.warning("ocr.page_failed", page=n, error=str(exc)[:200])
                failed.append(n)
                continue
        done[n] = text
        log.info("ocr.page_done", page=n, chars=len(text))
        out_path.write_text("\n\n".join(f"<!-- page {k} -->\n{v}" for k, v in sorted(done.items())) + "\n",
                            encoding="utf-8")
    if failed:
        log.warning("ocr.pages_skipped", pages=failed,
                    hint="Re-run to retry them, try another model in the 'ocr' role, or type them in.")
    return len(done)
