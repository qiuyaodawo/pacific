from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.db.job_queue import PGJobQueue
from app.db.repository import SQLAlchemyTimelineRepository
from app.db.session import create_engine_and_session
from app.domain.models import MediaAsset, RetrievalQuery, SemanticChapter
from app.providers.llm.demo import DemoModelProvider
from app.providers.retrievers.pg_hierarchical_hybrid import PGHierarchicalHybridRetriever
from app.providers.retrievers.zero_vector_tree import ZeroVectorTreeRetriever

PG_URL = os.environ.get(
    "PACIFIC_TEST_PG_URL",
    "postgresql+asyncpg://pacific:pacific@127.0.0.1:5432/pacific",
)


async def _pg_available() -> bool:
    engine, _ = create_engine_and_session(PG_URL)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_postgres17_pgvector_hybrid_and_job_queue() -> None:
    if not await _pg_available():
        pytest.skip("PostgreSQL 17 is not reachable at 127.0.0.1:5432")

    engine, session_factory = create_engine_and_session(PG_URL)
    ws_id = None
    job_id = None
    try:
        repo = SQLAlchemyTimelineRepository(session_factory)
        model = DemoModelProvider(embedding_dim=768)
        hybrid = PGHierarchicalHybridRetriever(session_factory, model_provider=model)
        zero_vec = ZeroVectorTreeRetriever(session_factory)
        queue = PGJobQueue(session_factory)

        ws = await repo.create_workspace(name=f"pg17-test-{uuid4().hex[:6]}")
        ws_id = ws.id
        m1 = await repo.create_media_asset(
            MediaAsset(
                workspace_id=ws.id,
                source_type="local_file",
                source_uri="/tmp/pg17_lecture.mp4",
                content_hash=f"pg-hash-{uuid4().hex}",
                title="PG17 Lecture",
                duration_ms=60000,
                ingest_status="ready",
            )
        )

        chapters = [
            SemanticChapter(
                media_id=m1.id,
                start_ms=0,
                end_ms=30000,
                title="ICQ and early internet software",
                summary="History of ICQ and OICQ in early software engineering.",
                keywords=["ICQ", "OICQ", "internet"],
            ),
            SemanticChapter(
                media_id=m1.id,
                start_ms=30000,
                end_ms=60000,
                title="AI coding paradigm shift",
                summary="How generative AI transforms software engineering workflows.",
                keywords=["AI", "software", "engineering"],
            ),
        ]
        vecs = await model.embed_texts([f"{c.title} {c.summary}" for c in chapters])
        saved = await hybrid.index_chapters(m1.id, chapters, embeddings=vecs)
        assert saved == 2

        q = RetrievalQuery(workspace_id=ws.id, query="ICQ OICQ software", top_k=2)
        h_hits = await hybrid.search(q)
        z_hits = await zero_vec.search(q)
        assert len(h_hits) >= 1
        assert h_hits[0].title == "ICQ and early internet software"
        assert len(z_hits) >= 1

        # SKIP LOCKED queue test
        job = await queue.enqueue(
            job_type="ingest",
            idempotency_key=f"pg17-job-{uuid4().hex}",
            payload={"media_id": str(m1.id)},
        )
        assert job.id is not None
        job_id = job.id
        claimed = await queue.claim_next()
        assert claimed is not None
        completed = await queue.complete(claimed.id or 0)
        assert completed is not None and completed.status == "completed"
    finally:
        async with session_factory() as session:
            if job_id is not None:
                await session.execute(
                    text("DELETE FROM background_jobs WHERE id = :job_id"),
                    {"job_id": job_id},
                )
            if ws_id is not None:
                await session.execute(
                    text("DELETE FROM workspaces WHERE id = :ws_id"),
                    {"ws_id": ws_id},
                )
            await session.commit()
        await engine.dispose()
