from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from app.core.protocols import TimelineRepository
from app.db.job_queue import JobWorker, PGJobQueue
from app.db.repository import SQLAlchemyTimelineRepository
from app.db.session import create_engine_and_session, init_sqlite_schema
from app.domain.models import (
    ArtifactRecord,
    BackgroundJob,
    RetrievalQuery,
    SemanticChapter,
    VisualObservation,
)
from app.ingest.pipeline import IngestPipeline
from app.providers.asr.demo_asr import DemoASRProvider
from app.providers.asr.native_subtitle import parse_json3, parse_srt, parse_vtt
from app.providers.retrievers.pg_hierarchical_hybrid import PGHierarchicalHybridRetriever
from app.providers.retrievers.zero_vector_tree import ZeroVectorTreeRetriever
from app.providers.storage.local_fs import LocalFSStorageProvider


class DeterministicFakeModelProvider:
    """Deterministic 768-dim ModelProvider for zero-cost integration testing."""

    id: str = "fake_model"

    def _embed_one(self, text: str) -> list[float]:
        lower = text.lower()
        vec = [0.0] * 768
        # Semantic axis 0: architecture / database / vector
        if any(w in lower for w in ("architecture", "database", "vector", "pgvector", "schema")):
            vec[0] = 1.0
        # Semantic axis 1: cooking / recipe / kitchen
        if any(w in lower for w in ("cooking", "recipe", "kitchen", "pasta")):
            vec[1] = 1.0
        # Semantic axis 2: machine learning / neural / transformer
        if any(w in lower for w in ("neural", "transformer", "attention", "model")):
            vec[2] = 1.0
        vec[3] = 0.1
        return vec

    async def generate_text(
        self, prompt: str, system_prompt: str | None = None, temperature: float = 0.2
    ) -> str:
        return "ok"

    async def generate_structured(
        self, prompt: str, schema: dict[str, Any], system_prompt: str | None = None
    ) -> dict[str, Any]:
        return {}

    async def inspect_images(
        self, image_paths: list[Path], question: str, timestamps_ms: list[int] | None = None
    ) -> str:
        return "observed"

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]


async def _create_tiny_mp4(path: Path, duration_sec: int = 3) -> None:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration_sec}:size=160x120:rate=10",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration_sec}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed to create test video: {stderr.decode()}")


def test_native_subtitle_parsers() -> None:
    mid = uuid4()
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.500\n<c>Hello</c> Pacific\n"
    srt = "1\n00:00:01,000 --> 00:00:03,500\nHello <i>SRT</i>\n"
    json3 = '{"events":[{"tStartMs":1000,"dDurationMs":2500,"segs":[{"utf8":"Hello JSON3"}]}]}'

    assert parse_vtt(vtt, mid)[0].content == "Hello Pacific"
    assert parse_srt(srt, mid)[0].content == "Hello SRT"
    assert parse_json3(json3, mid)[0].content == "Hello JSON3"
    assert parse_vtt(vtt, mid)[0].start_ms == 1000
    assert parse_vtt(vtt, mid)[0].end_ms == 3500


@pytest.mark.asyncio
async def test_sqlite_ingest_idempotency_and_crud(tmp_path: Path) -> None:
    db_path = tmp_path / "test.db"
    engine, session_factory = create_engine_and_session(f"sqlite+aiosqlite:///{db_path}")
    await init_sqlite_schema(engine)

    try:
        repo = SQLAlchemyTimelineRepository(session_factory)
        assert isinstance(repo, TimelineRepository)

        ws = await repo.create_workspace(name="Test WS", description="SQLite E2E")
        assert (await repo.get_workspace(ws.id)) is not None
        assert len(await repo.list_workspaces()) == 1

        video_path = tmp_path / "architecture_demo.mp4"
        await _create_tiny_mp4(video_path, duration_sec=3)

        storage = LocalFSStorageProvider(tmp_path / "storage")
        model = DeterministicFakeModelProvider()
        retriever = PGHierarchicalHybridRetriever(session_factory, model_provider=model)
        pipeline = IngestPipeline(
            repo=repo,
            storage=storage,
            asr_provider=DemoASRProvider(segment_duration_ms=1500),
            retriever=retriever,
            model_provider=model,
        )

        # First ingest
        media1 = await pipeline.ingest_local_file(
            workspace_id=ws.id,
            file_path=video_path,
            title="Architecture Demo",
        )
        assert media1.ingest_status == "ready"
        assert media1.duration_ms >= 2500

        segs = await repo.get_transcript_range(media1.id, 0, media1.duration_ms)
        kfs = await repo.list_keyframes(media1.id)
        chapters = await repo.get_chapters(media1.id)
        assert len(segs) >= 1
        assert len(kfs) >= 1
        assert len(chapters) >= 1
        assert chapters[0].start_ms == 0
        assert chapters[-1].end_ms == media1.duration_ms

        # Second ingest with same file -> content_hash idempotency
        media2 = await pipeline.ingest_local_file(
            workspace_id=ws.id,
            file_path=video_path,
            title="Architecture Demo Duplicate",
        )
        assert media2.id == media1.id
        assert await repo.count_transcript_segments(media1.id) == len(segs)

        # VisualObservation cache + Session + Message + Artifact CRUD
        obs = await repo.save_visual_observation(
            VisualObservation(
                media_id=media1.id,
                start_ms=0,
                end_ms=2000,
                question_hash="qhash123",
                observation_text="Shows test pattern",
                frame_paths=[kfs[0].thumb_path],
            )
        )
        cached = await repo.get_cached_visual_observation(media1.id, 0, 2000, "qhash123")
        assert cached is not None
        assert cached.id == obs.id

        sess = await repo.create_session(workspace_id=ws.id, title="Session 1")
        await repo.append_message(sess["id"], role="user", content="Summarize")
        art = await repo.save_artifact(
            ArtifactRecord(
                session_id=sess["id"],
                skill_id="video_summary",
                renderer_type="structured_report",
                content_json={"summary": "ok"},
            )
        )
        detail = await repo.get_session_with_messages(sess["id"])
        assert detail is not None
        assert len(detail["messages"]) == 1
        assert len(detail["artifacts"]) == 1
        assert (await repo.get_artifact(art.id)) is not None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_multi_video_workspace_retrieval_hybrid_vs_zero_vector(tmp_path: Path) -> None:
    db_path = tmp_path / "retrieval.db"
    engine, session_factory = create_engine_and_session(f"sqlite+aiosqlite:///{db_path}")
    await init_sqlite_schema(engine)

    try:
        repo = SQLAlchemyTimelineRepository(session_factory)
        ws = await repo.create_workspace(name="Multi-Video WS")
        model = DeterministicFakeModelProvider()
        hybrid = PGHierarchicalHybridRetriever(session_factory, model_provider=model)
        zero_vec = ZeroVectorTreeRetriever(session_factory)

        from app.domain.models import MediaAsset

        m1 = await repo.create_media_asset(
            MediaAsset(
                workspace_id=ws.id,
                source_type="local_file",
                source_uri="/tmp/v1.mp4",
                content_hash="hash_v1",
                title="Database Internals",
                duration_ms=60_000,
                ingest_status="ready",
            )
        )
        m2 = await repo.create_media_asset(
            MediaAsset(
                workspace_id=ws.id,
                source_type="local_file",
                source_uri="/tmp/v2.mp4",
                content_hash="hash_v2",
                title="Pasta Cooking",
                duration_ms=60_000,
                ingest_status="ready",
            )
        )

        ch1 = [
            SemanticChapter(
                media_id=m1.id,
                start_ms=0,
                end_ms=60_000,
                title="Pgvector Schema",
                summary="Designing vector indexes for semantic search",
                keywords=["pgvector", "schema"],
            )
        ]
        ch2 = [
            SemanticChapter(
                media_id=m2.id,
                start_ms=0,
                end_ms=60_000,
                title="Boiling Pasta",
                summary="Kitchen recipe for fresh pasta",
                keywords=["pasta", "kitchen"],
            )
        ]

        await hybrid.index_chapters(m1.id, ch1)
        await hybrid.index_chapters(m2.id, ch2)

        # Query uses "architecture" (semantically aligned with m1 via axis 0, zero lexical overlap)
        q = RetrievalQuery(workspace_id=ws.id, query="architecture", top_k=2)
        hybrid_hits = await hybrid.search(q)
        zero_hits = await zero_vec.search(q)

        assert len(hybrid_hits) == 2
        assert hybrid_hits[0].media_id == m1.id
        assert hybrid_hits[0].strategy == "pg_hierarchical_hybrid"

        # Zero-vector has no lexical overlap for "architecture", so scores are 0.0
        assert all(h.score == 0.0 for h in zero_hits)
        assert zero_hits[0].strategy == "zero_vector_tree"
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_pg_job_queue_and_worker_lifecycle(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    engine, session_factory = create_engine_and_session(f"sqlite+aiosqlite:///{db_path}")
    await init_sqlite_schema(engine)

    try:
        queue = PGJobQueue(session_factory)
        j1 = await queue.enqueue("ingest", idempotency_key="same-key", payload={"a": 1})
        j2 = await queue.enqueue("ingest", idempotency_key="same-key", payload={"a": 2})
        assert j1.id == j2.id

        # Worker processes a job
        processed_ids: list[int] = []

        async def _handle_ingest(job: BackgroundJob) -> None:
            assert job.id is not None
            processed_ids.append(job.id)

        worker = JobWorker(queue=queue, handlers={"ingest": _handle_ingest}, poll_interval_sec=0.05)
        did_work = await worker.run_once()
        assert did_work is True
        assert processed_ids == [j1.id]
        done_job = await queue.get_job(j1.id)  # type: ignore[arg-type]
        assert done_job is not None and done_job.status == "completed"

        # Stale lock reclamation
        t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)
        stale_job = await queue.enqueue(
            "reindex", idempotency_key="stale-key", max_attempts=3, now=t0
        )
        claimed = await queue.claim_next(now=t0)
        assert claimed is not None and claimed.id == stale_job.id
        reclaimed = await queue.reclaim_stale_locks(
            stale_after_sec=60, now=t0 + timedelta(seconds=120)
        )
        assert reclaimed == 1
        requeued = await queue.get_job(stale_job.id)  # type: ignore[arg-type]
        assert requeued is not None and requeued.status == "queued"
    finally:
        await engine.dispose()
