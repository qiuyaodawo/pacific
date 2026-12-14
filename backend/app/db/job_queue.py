from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import BackgroundJobORM
from app.domain.models import BackgroundJob

logger = logging.getLogger(__name__)

JobHandler = Callable[[BackgroundJob], Awaitable[None]]


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def compute_backoff_seconds(
    attempts: int,
    base_backoff_sec: float = 2.0,
    max_backoff_sec: float = 3600.0,
) -> float:
    """Compute bounded exponential backoff delay in seconds."""
    exponent = max(0, attempts - 1)
    delay = base_backoff_sec * (2**exponent)
    return float(min(delay, max_backoff_sec))


def _to_job(row: BackgroundJobORM) -> BackgroundJob:
    return BackgroundJob(
        id=row.id,
        job_type=row.job_type,  # type: ignore[arg-type]
        idempotency_key=row.idempotency_key,
        status=row.status,  # type: ignore[arg-type]
        attempts=row.attempts,
        max_attempts=row.max_attempts,
        payload=dict(row.payload or {}),
        last_error=row.last_error,
    )


class PGJobQueue:
    """Durable background job queue supporting PostgreSQL SKIP LOCKED and SQLite atomic claims."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def enqueue(
        self,
        job_type: Literal["ingest", "reindex", "export"],
        idempotency_key: str,
        payload: dict[str, Any] | None = None,
        max_attempts: int = 3,
        now: datetime | None = None,
    ) -> BackgroundJob:
        async with self._session_factory() as session:
            existing_stmt = select(BackgroundJobORM).where(
                BackgroundJobORM.idempotency_key == idempotency_key
            )
            existing = (await session.execute(existing_stmt)).scalars().first()
            if existing is not None:
                return _to_job(existing)

            current_time = _ensure_utc(now or _utcnow())
            row = BackgroundJobORM(
                job_type=job_type,
                idempotency_key=idempotency_key,
                status="queued",
                attempts=0,
                max_attempts=max_attempts,
                payload=dict(payload or {}),
                next_run_at=current_time,
                created_at=current_time,
                updated_at=current_time,
            )
            session.add(row)
            try:
                await session.commit()
                await session.refresh(row)
                return _to_job(row)
            except IntegrityError:
                await session.rollback()
                existing = (await session.execute(existing_stmt)).scalars().first()
                if existing is not None:
                    return _to_job(existing)
                raise

    async def get_job(self, job_id: int) -> BackgroundJob | None:
        async with self._session_factory() as session:
            row = await session.get(BackgroundJobORM, job_id)
            return _to_job(row) if row is not None else None

    async def claim_next(self, now: datetime | None = None) -> BackgroundJob | None:
        current_time = _ensure_utc(now or _utcnow())
        async with self._session_factory() as session:
            dialect_name = session.bind.dialect.name if session.bind else ""

            if dialect_name == "postgresql":
                stmt = (
                    select(BackgroundJobORM)
                    .where(
                        BackgroundJobORM.status == "queued",
                        BackgroundJobORM.next_run_at <= current_time,
                    )
                    .order_by(BackgroundJobORM.id.asc())
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
                row = (await session.execute(stmt)).scalars().first()
                if row is None:
                    return None
                row.status = "running"
                row.locked_at = current_time
                row.attempts += 1
                row.updated_at = current_time
                await session.commit()
                await session.refresh(row)
                return _to_job(row)

            # SQLite transactional atomic claim
            for _ in range(5):
                candidate_stmt = (
                    select(BackgroundJobORM.id)
                    .where(
                        BackgroundJobORM.status == "queued",
                        BackgroundJobORM.next_run_at <= current_time,
                    )
                    .order_by(BackgroundJobORM.id.asc())
                    .limit(1)
                )
                candidate_id = (await session.execute(candidate_stmt)).scalar_one_or_none()
                if candidate_id is None:
                    return None

                upd = (
                    update(BackgroundJobORM)
                    .where(
                        BackgroundJobORM.id == candidate_id,
                        BackgroundJobORM.status == "queued",
                    )
                    .values(
                        status="running",
                        locked_at=current_time,
                        attempts=BackgroundJobORM.attempts + 1,
                        updated_at=current_time,
                    )
                )
                res = await session.execute(upd)
                if res.rowcount == 1:
                    await session.commit()
                    row = await session.get(BackgroundJobORM, candidate_id)
                    return _to_job(row) if row is not None else None
                await session.rollback()
            return None

    async def complete(self, job_id: int) -> BackgroundJob | None:
        current_time = _utcnow()
        async with self._session_factory() as session:
            row = await session.get(BackgroundJobORM, job_id)
            if row is None:
                return None
            row.status = "completed"
            row.locked_at = None
            row.last_error = None
            row.updated_at = current_time
            await session.commit()
            await session.refresh(row)
            return _to_job(row)

    async def fail(
        self,
        job_id: int,
        error: str,
        now: datetime | None = None,
        base_backoff_sec: float = 2.0,
    ) -> BackgroundJob | None:
        current_time = _ensure_utc(now or _utcnow())
        async with self._session_factory() as session:
            row = await session.get(BackgroundJobORM, job_id)
            if row is None:
                return None

            row.last_error = error
            row.locked_at = None
            row.updated_at = current_time

            if row.attempts >= row.max_attempts:
                row.status = "dead_letter"
            else:
                delay = compute_backoff_seconds(row.attempts, base_backoff_sec=base_backoff_sec)
                row.status = "queued"
                row.next_run_at = current_time + timedelta(seconds=delay)

            await session.commit()
            await session.refresh(row)
            return _to_job(row)

    async def reclaim_stale_locks(
        self,
        stale_after_sec: int = 300,
        now: datetime | None = None,
    ) -> int:
        current_time = _ensure_utc(now or _utcnow())
        cutoff = current_time - timedelta(seconds=stale_after_sec)
        reclaimed = 0
        async with self._session_factory() as session:
            stmt = select(BackgroundJobORM).where(
                BackgroundJobORM.status == "running",
                BackgroundJobORM.locked_at.is_not(None),
                BackgroundJobORM.locked_at < cutoff,
            )
            rows = (await session.execute(stmt)).scalars().all()
            for row in rows:
                row.locked_at = None
                row.updated_at = current_time
                if row.attempts >= row.max_attempts:
                    row.status = "dead_letter"
                    row.last_error = row.last_error or "stale lock exceeded max_attempts"
                else:
                    row.status = "queued"
                    row.next_run_at = current_time
                reclaimed += 1
            if reclaimed > 0:
                await session.commit()
        return reclaimed


class JobWorker:
    """Async background worker polling PGJobQueue without blocking the event loop."""

    def __init__(
        self,
        queue: PGJobQueue,
        handlers: dict[str, JobHandler],
        poll_interval_sec: float = 1.0,
        stale_after_sec: int = 300,
        base_backoff_sec: float = 2.0,
    ) -> None:
        self._queue = queue
        self._handlers = handlers
        self._poll_interval_sec = poll_interval_sec
        self._stale_after_sec = stale_after_sec
        self._base_backoff_sec = base_backoff_sec

    async def run_once(self) -> bool:
        await self._queue.reclaim_stale_locks(stale_after_sec=self._stale_after_sec)
        job = await self._queue.claim_next()
        if job is None or job.id is None:
            return False

        handler = self._handlers.get(job.job_type)
        if handler is None:
            await self._queue.fail(
                job.id,
                f"No handler registered for job_type={job.job_type!r}",
                base_backoff_sec=self._base_backoff_sec,
            )
            return True

        try:
            await handler(job)
            await self._queue.complete(job.id)
        except Exception as exc:
            logger.exception("Background job %s (%s) failed: %s", job.id, job.job_type, exc)
            await self._queue.fail(
                job.id,
                str(exc),
                base_backoff_sec=self._base_backoff_sec,
            )
        return True

    async def run(self, stop_event: asyncio.Event | None = None) -> None:
        while stop_event is None or not stop_event.is_set():
            processed = await self.run_once()
            if not processed:
                await asyncio.sleep(self._poll_interval_sec)
