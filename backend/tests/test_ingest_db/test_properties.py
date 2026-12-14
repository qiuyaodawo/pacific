from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.db.job_queue import PGJobQueue, compute_backoff_seconds
from app.db.session import create_engine_and_session, init_sqlite_schema
from app.domain.models import TranscriptSegment
from app.ingest.chapter_segmenter import segment_chapters_deterministic
from app.ingest.frame_extractor import (
    CandidateFrame,
    deduplicate_dhash_frames,
    dhash_hamming_distance,
)
from app.providers.retrievers.pg_hierarchical_hybrid import rrf_fuse


@st.composite
def transcript_segments_strategy(draw: st.DrawFn, duration_ms: int) -> list[TranscriptSegment]:
    media_id = uuid4()
    count = draw(st.integers(min_value=0, max_value=25))
    segs: list[TranscriptSegment] = []
    for i in range(count):
        s = draw(st.integers(min_value=0, max_value=max(0, duration_ms - 1)))
        e = draw(st.integers(min_value=s, max_value=duration_ms))
        segs.append(
            TranscriptSegment(
                media_id=media_id,
                start_ms=s,
                end_ms=e,
                content=f"Segment {i} topic alpha beta",
            )
        )
    return segs


@given(data=st.data(), duration_ms=st.integers(min_value=1000, max_value=1_200_000))
@settings(max_examples=50)
def test_chapter_segmenter_monotonic_and_full_coverage(
    data: st.DrawFn,
    duration_ms: int,
) -> None:
    media_id = uuid4()
    segments = data.draw(transcript_segments_strategy(duration_ms))
    chapters = segment_chapters_deterministic(
        media_id=media_id,
        segments=segments,
        duration_ms=duration_ms,
        target_chapter_ms=60_000,
        min_chapter_ms=10_000,
    )

    assert len(chapters) >= 1
    assert chapters[0].start_ms == 0
    assert chapters[-1].end_ms == duration_ms
    for idx, ch in enumerate(chapters):
        assert ch.start_ms < ch.end_ms
        if idx > 0:
            assert chapters[idx - 1].end_ms == ch.start_ms


@given(
    lists=st.lists(
        st.lists(
            st.tuples(
                st.integers(min_value=1, max_value=50),
                st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
            ),
            max_size=20,
        ),
        min_size=1,
        max_size=4,
    ),
    k=st.integers(min_value=1, max_value=100),
)
@settings(max_examples=60)
def test_rrf_fuse_determinism_and_score_bounds(
    lists: list[list[tuple[int, float]]],
    k: int,
) -> None:
    res1 = rrf_fuse(lists, k=k)
    res2 = rrf_fuse(lists, k=k)
    assert res1 == res2

    non_empty_count = sum(1 for lst in lists if lst)
    max_possible = non_empty_count / (k + 1)

    seen_ids: set[int] = set()
    for idx, (item_id, score) in enumerate(res1):
        assert item_id not in seen_ids
        seen_ids.add(item_id)
        assert 0.0 < score <= max_possible + 1e-12
        if idx > 0:
            assert res1[idx - 1][1] >= score


@given(
    hashes=st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=600_000),
            st.integers(min_value=0, max_value=(1 << 64) - 1),
        ),
        max_size=30,
    ),
    threshold=st.integers(min_value=0, max_value=16),
)
@settings(max_examples=50)
def test_dhash_dedup_invariants(
    hashes: list[tuple[int, int]],
    threshold: int,
) -> None:
    candidates = [
        CandidateFrame(
            timestamp_ms=ts,
            dhash_hex=f"{val:016x}",
            scene_score=0.5,
            path=Path(f"frame_{idx}.jpg"),
        )
        for idx, (ts, val) in enumerate(hashes)
    ]
    kept = deduplicate_dhash_frames(candidates, dhash_threshold=threshold)

    if not candidates:
        assert kept == []
        return

    # First earliest frame is always kept
    earliest = min(candidates, key=lambda c: c.timestamp_ms)
    assert kept[0].timestamp_ms == earliest.timestamp_ms

    # Idempotency
    assert deduplicate_dhash_frames(kept, dhash_threshold=threshold) == kept

    # Adjacent kept frames exceed threshold
    for i in range(1, len(kept)):
        assert dhash_hamming_distance(kept[i - 1].dhash_hex, kept[i].dhash_hex) > threshold


@given(
    attempts=st.integers(min_value=1, max_value=20),
    base=st.floats(min_value=0.5, max_value=10.0, allow_nan=False, allow_infinity=False),
)
def test_exponential_backoff_monotonic_and_bounded(attempts: int, base: float) -> None:
    d1 = compute_backoff_seconds(attempts, base_backoff_sec=base, max_backoff_sec=3600.0)
    d2 = compute_backoff_seconds(attempts + 1, base_backoff_sec=base, max_backoff_sec=3600.0)
    assert base <= d1 <= 3600.0
    assert d1 <= d2 <= 3600.0


@given(max_attempts=st.integers(min_value=1, max_value=4))
@settings(max_examples=8, deadline=None)
@pytest.mark.asyncio
async def test_job_queue_retry_to_dead_letter_invariant(
    tmp_path_factory: pytest.TempPathFactory,
    max_attempts: int,
) -> None:
    db_path = tmp_path_factory.mktemp("jq_prop") / "prop.db"
    engine, session_factory = create_engine_and_session(f"sqlite+aiosqlite:///{db_path}")
    await init_sqlite_schema(engine)
    try:
        queue = PGJobQueue(session_factory)
        now = datetime(2026, 12, 1, 0, 0, 0, tzinfo=UTC)
        job = await queue.enqueue(
            job_type="ingest",
            idempotency_key=f"prop-{uuid4()}",
            payload={"x": 1},
            max_attempts=max_attempts,
            now=now,
        )
        assert job.id is not None

        for attempt_idx in range(1, max_attempts + 1):
            claimed = await queue.claim_next(now=now)
            assert claimed is not None
            assert claimed.attempts == attempt_idx
            assert claimed.status == "running"

            failed = await queue.fail(job.id, error="boom", now=now, base_backoff_sec=2.0)
            assert failed is not None
            if attempt_idx < max_attempts:
                assert failed.status == "queued"
                # Cannot claim before backoff expires
                assert await queue.claim_next(now=now) is None
                now = now + timedelta(seconds=compute_backoff_seconds(attempt_idx) + 1)
            else:
                assert failed.status == "dead_letter"
                assert await queue.claim_next(now=now + timedelta(days=1)) is None
    finally:
        await engine.dispose()
