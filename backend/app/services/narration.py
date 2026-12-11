"""Voiceover for the lessons.

`llb narrate-course` records every scene's narration with a text-to-speech model and saves it as an MP3 next
to the lessons (content/audio/<lesson>/<hash>.mp3). Each scene in the lesson file gets "audio" and
"duration", so the player can time its animation to the voice. Files are named by a hash of the voice and
text, so re-running only records scenes whose words changed.

Gemini is used by default (TTS_MODEL, TTS_VOICE). Audio is recorded once and served as static files, so
learners playing lessons costs nothing.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx
import structlog

from app.services.course_builder import CONTENT_DIR

log = structlog.get_logger()

TTS_MODEL = os.getenv("TTS_MODEL", "gemini-3.8-flash-tts")
TTS_VOICE = os.getenv("TTS_VOICE", "Achird")
# The voice itself sets the tone. Style instructions in the text get read out or slow the voice down.
STYLE = ""


async def synthesize(text: str, *, model: str = TTS_MODEL, voice: str = TTS_VOICE) -> bytes:
    """Returns WAV audio."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Set GEMINI_API_KEY to record narration.")
    body = {"contents": [{"parts": [{"text": STYLE + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    async with httpx.AsyncClient(timeout=120) as client:
        for attempt in range(6):
            try:
                r = await client.post(url, headers={"x-goog-api-key": key}, json=body)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise httpx.HTTPStatusError(str(r.status_code), request=r.request, response=r)
                r.raise_for_status()
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                data = base64.b64decode(part["data"])
                if not data.startswith(b"RIFF"):  # raw 24 kHz 16-bit mono PCM: add a WAV header
                    data = _wav_header(len(data)) + data
                return data
            except (httpx.HTTPError, KeyError, IndexError) as exc:
                if attempt == 5:
                    raise
                wait = min(60, 4 * 2 ** attempt)
                log.info("tts.retry", attempt=attempt + 1, wait=wait, error=str(exc)[:120])
                await asyncio.sleep(wait)
    raise RuntimeError("unreachable")


def _wav_header(n: int, rate: int = 24000) -> bytes:
    import struct

    return (b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", n))


def _encode(wav: bytes, target: Path) -> tuple[Path, float]:
    """WAV -> MP3 (48 kbps mono) if ffmpeg is available, else keeps the WAV. Returns (file, seconds)."""
    import wave

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(wav)
        tmp = Path(f.name)
    with wave.open(str(tmp)) as w:
        seconds = w.getnframes() / w.getframerate()
    if shutil.which("ffmpeg"):
        out = target.with_suffix(".mp3")
        trim = "silenceremove=start_periods=1:start_threshold=-45dB"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-af",
                        f"{trim},areverse,{trim},areverse,atempo=1.06,apad=pad_dur=0.35", "-ac", "1", "-b:a", "48k",
                        str(out)], check=True)
        tmp.unlink()
        seconds = _duration(out)
    else:
        out = target.with_suffix(".wav")
        shutil.move(tmp, out)
    return out, round(seconds, 2)


async def narrate_lesson(path: Path, audio_root: Path, sem: asyncio.Semaphore) -> int:
    lesson = json.loads(path.read_text())
    recorded = 0

    async def clip(s: dict, text_key: str, audio_key: str, duration_key: str):
        nonlocal recorded
        text = (s.get(text_key) or "").strip()
        if not text:
            return
        h = hashlib.sha1(f"{TTS_MODEL}|{TTS_VOICE}|{text}".encode()).hexdigest()[:12]
        rel = f"{lesson['id']}/{h}"
        existing = next((p for p in (audio_root / lesson["id"]).glob(f"{h}.*")), None) \
            if (audio_root / lesson["id"]).exists() else None
        if existing and s.get(audio_key, "").endswith(existing.name) and s.get(duration_key):
            return
        if existing is None:
            async with sem:
                wav = await synthesize(text)
            (audio_root / lesson["id"]).mkdir(parents=True, exist_ok=True)
            existing, seconds = await asyncio.to_thread(_encode, wav, audio_root / rel)
            recorded += 1
        else:
            seconds = s.get(duration_key) or _duration(existing)
        s[audio_key] = f"lessons/{lesson['id']}/{existing.name}"
        s[duration_key] = seconds

    async def scene(s: dict):
        await clip(s, "narration", "audio", "duration")
        await clip(s, "reveal_narration", "reveal_audio", "reveal_duration")  # answers to in-video questions

    await asyncio.gather(*(scene(s) for s in lesson["scenes"]))
    lesson["voice"] = {"model": TTS_MODEL, "voice": TTS_VOICE}
    path.write_text(json.dumps(lesson, indent=1, ensure_ascii=False))
    return recorded


def _duration(f: Path) -> float:
    if shutil.which("ffprobe"):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                             capture_output=True, text=True).stdout.strip()
        if out:
            return round(float(out), 2)
    return 6.0


async def narrate_course(lessons_dir: Path | None = None, audio_root: Path | None = None, *,
                         only: list[str] | None = None, concurrency: int = 3, prune: bool = True) -> int:
    lessons_dir = lessons_dir or CONTENT_DIR / "lessons"
    audio_root = audio_root or CONTENT_DIR / "audio"
    sem = asyncio.Semaphore(concurrency)
    files = [p for p in sorted(lessons_dir.glob("*.json")) if not only or p.stem in only]
    counts = await asyncio.gather(*(narrate_lesson(p, audio_root, sem) for p in files))
    if prune and not only:  # delete clips no lesson uses any more (old wording)
        used = {Path(sc[k]).name for p in lessons_dir.glob("*.json") for sc in json.loads(p.read_text())["scenes"]
                for k in ("audio", "reveal_audio") if sc.get(k)}
        for f in audio_root.rglob("*.*"):
            if f.name not in used:
                f.unlink()
    return sum(counts)
