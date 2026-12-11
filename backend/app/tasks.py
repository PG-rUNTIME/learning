"""Background jobs.

With REDIS_URL set, jobs go to Redis and are run by the separate worker process
(`arq app.tasks.WorkerSettings`), which survives API restarts and retries failures.
Without Redis (development), jobs run in-process as asyncio tasks.
"""

from __future__ import annotations

import asyncio
from typing import Any

import structlog

from app.core.config import get_settings

log = structlog.get_logger(__name__)
_pool = None
_inflight: set[asyncio.Task] = set()


async def handle_whatsapp_message(ctx: dict | None, message: dict[str, Any], contact_name: str | None = None):
    from app.channels.whatsapp.handler import process_message

    await process_message(message, contact_name)


async def poll_pending_payments(ctx: dict | None) -> int:
    """Safety net in case a Paynow callback never arrives."""
    from datetime import timedelta

    from sqlalchemy import select

    from app.db.base import utcnow
    from app.db.models import Payment
    from app.db.session import session_scope
    from app.services import payments

    done = 0
    async with session_scope() as db:
        rows = (await db.execute(select(Payment).where(
            Payment.status == "sent", Payment.created_at > utcnow() - timedelta(hours=2)))).scalars().all()
        for p in rows:
            try:
                await payments.refresh_status(db, p)
                done += 1
            except Exception as exc:  # noqa: BLE001
                log.warning("payments.poll_failed", ref=p.reference, error=str(exc)[:200])
    return done


JOBS = {"handle_whatsapp_message": handle_whatsapp_message, "poll_pending_payments": poll_pending_payments}


async def enqueue(name: str, *args, job_id: str | None = None, **kwargs) -> None:
    global _pool
    s = get_settings()
    if s.redis_url:
        from arq import create_pool
        from arq.connections import RedisSettings

        if _pool is None:
            _pool = await create_pool(RedisSettings.from_dsn(s.redis_url))
        await _pool.enqueue_job(name, *args, _job_id=job_id, **kwargs)
        return

    async def _run():
        try:
            await JOBS[name](None, *args, **kwargs)
        except Exception:  # noqa: BLE001
            log.exception("task.failed", task=name)

    task = asyncio.create_task(_run())
    _inflight.add(task)
    task.add_done_callback(_inflight.discard)


async def drain() -> None:
    """Wait for in-process jobs (used on shutdown and in tests)."""
    while _inflight:
        await asyncio.gather(*list(_inflight), return_exceptions=True)


async def _startup(ctx):
    from app.core.logging import configure_logging

    s = get_settings()
    configure_logging(s.log_level, s.log_json)


def _worker_settings():
    from arq import cron
    from arq.connections import RedisSettings

    s = get_settings()

    class WorkerSettings:
        functions = list(JOBS.values())
        cron_jobs = [cron(poll_pending_payments, minute=set(range(0, 60, 2)))]
        redis_settings = RedisSettings.from_dsn(s.redis_url or "redis://localhost:6379")
        on_startup = _startup
        max_jobs = 50
        job_timeout = 120
        max_tries = 3

    return WorkerSettings


def __getattr__(name):  # lazy so importing this module doesn't need Redis settings
    if name == "WorkerSettings":
        return _worker_settings()
    raise AttributeError(name)
