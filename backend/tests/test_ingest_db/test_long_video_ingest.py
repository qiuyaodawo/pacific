from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from google.genai import errors
from hypothesis import given, settings
from hypothesis import strategies as st

from app.db.repository import SQLAlchemyTimelineRepository
from app.db.session import create_engine_and_session, init_sqlite_schema
from app.domain.models import KeyframeInfo, TranscriptSegment
from app.ingest.chapter_segmenter import (
    adaptive_fallback_chapter_ms,
    build_timestamped_outline,
    normalize_semantic_chapters,
    segment_chapters_semantic,
)
from app.ingest.media_probe import MediaProbeResult
from app.ingest.pipeline import IngestPipeline
from app.providers.asr.google_genai_asr import (
    ChunkPlan,
    GoogleGenAIASRError,
    GoogleGenAIASRProvider,
    WordToken,
    bucket_words_to_segments,
    merge_overlapping_word_chunks,
    plan_audio_chunks,
)
from app.providers.llm.google_genai import GoogleGenAIModelProvider
from app.providers.storage.local_fs import LocalFSStorageProvider


@given(
    duration_ms=st.integers(min_value=1_000, max_value=14_400_000),
    chunk_ms=st.integers(min_value=30_000, max_value=900_000),
    overlap_ms=st.integers(min_value=0, max_value=15_000),
)
@settings(max_examples=60)
def test_plan_audio_chunks_full_coverage_and_overlap_invariant(
    duration_ms: int,
    chunk_ms: int,
    overlap_ms: int,
) -> None:
    plans = plan_audio_chunks(duration_ms=duration_ms, chunk_ms=chunk_ms, overlap_ms=overlap_ms)
    assert len(plans) >= 1
    assert plans[0].offset_ms == 0
    assert plans[-1].end_ms == duration_ms
    for i, plan in enumerate(plans):
        assert plan.index == i
        assert plan.duration_ms > 0
        if i > 0:
            prev = plans[i - 1]
            assert plan.offset_ms == prev.offset_ms + chunk_ms
            expected_overlap = min(overlap_ms, chunk_ms // 2)
            assert prev.end_ms - plan.offset_ms == expected_overlap


def test_plan_audio_chunks_100_minute_video() -> None:
    # 100 minutes = 6,000,000 ms -> 9 overlapping chunks (12m stride + 5s overlap)
    plans = plan_audio_chunks(duration_ms=100 * 60 * 1000)
    assert len(plans) == 9
    assert plans[0].offset_ms == 0
    assert plans[0].end_ms == 12 * 60 * 1000 + 5_000
    assert plans[1].offset_ms == 12 * 60 * 1000
    assert plans[-1].end_ms == 100 * 60 * 1000


def test_merge_overlapping_word_chunks_stitches_and_deduplicates_boundary() -> None:
    media_id = uuid4()
    plan0 = ChunkPlan(index=0, offset_ms=0, duration_ms=125_000)  # [0, 125s]
    plan1 = ChunkPlan(index=1, offset_ms=120_000, duration_ms=125_000)  # [120s, 245s]

    # Overlap window is [120s, 125s]. Sentence crosses 120s and ends at 122.4s.
    # Slight timestamp jitter causes "hello world" to repeat right around handoff.
    words0 = [
        WordToken("First", 118_000, 118_500),
        WordToken("part", 118_600, 119_200),
        WordToken("ends", 119_500, 120_200),
        WordToken("here.", 120_300, 122_400),
        WordToken("Next", 122_800, 123_200),
        WordToken("topic", 123_300, 124_000),
    ]
    words1 = [
        WordToken("ends", 119_600, 120_300),
        WordToken("here.", 120_400, 122_350),
        WordToken("Next", 122_700, 123_150),
        WordToken("topic", 123_250, 123_950),
        WordToken("continues.", 124_100, 125_000),
    ]

    merged = merge_overlapping_word_chunks([(plan1, words1), (plan0, words0)])
    texts = [w.text for w in merged]
    assert texts == ["First", "part", "ends", "here.", "Next", "topic", "continues."]

    segments = bucket_words_to_segments(merged, media_id=media_id)
    assert len(segments) == 2
    assert segments[0].content == "First part ends here."
    assert segments[1].content == "Next topic continues."


def test_merge_overlapping_word_chunks_dedups_repeated_phrase_without_punctuation() -> None:
    plan0 = ChunkPlan(index=0, offset_ms=0, duration_ms=65_000)
    plan1 = ChunkPlan(index=1, offset_ms=60_000, duration_ms=65_000)

    # No punctuation in [60s, 65s]; handoff at midpoint 62.5s.
    # "distributed consensus" appears just before 62.5s in chunk 0 and just after 62.5s in chunk 1 due to jitter.
    words0 = [
        WordToken("we", 60_500, 60_800),
        WordToken("study", 61_000, 61_400),
        WordToken("distributed", 61_500, 61_900),
        WordToken("consensus", 62_000, 62_450),
    ]
    words1 = [
        WordToken("distributed", 62_550, 62_900),
        WordToken("consensus", 63_000, 63_400),
        WordToken("algorithms", 63_500, 64_100),
    ]

    merged = merge_overlapping_word_chunks([(plan0, words0), (plan1, words1)])
    assert [w.text for w in merged] == ["we", "study", "distributed", "consensus", "algorithms"]


def _make_word_resp(words: list[tuple[str, float, float]]) -> SimpleNamespace:
    anns = [
        SimpleNamespace(
            type="word_info",
            text=text,
            start_offset=f"{start:.3f}s",
            end_offset=f"{end:.3f}s",
        )
        for text, start, end in words
    ]
    return SimpleNamespace(steps=[SimpleNamespace(content=[SimpleNamespace(annotations=anns)])])


@pytest.mark.asyncio
async def test_google_genai_asr_parallel_retry_and_cloud_cleanup(tmp_path: Path) -> None:
    media_id = uuid4()
    fake_audio = tmp_path / "lecture.mp4"
    fake_audio.write_bytes(b"fake")

    plans = [
        ChunkPlan(index=i, offset_ms=i * 60_000, duration_ms=65_000 if i < 5 else 60_000)
        for i in range(6)
    ]
    fake_chunks = [(p, tmp_path / f"chunk_{p.index}.mp3") for p in plans]
    for _, p in fake_chunks:
        p.write_bytes(b"mp3")

    lock = threading.Lock()
    active_calls = 0
    max_observed_concurrency = 0
    uploaded_names: list[str] = []
    deleted_names: list[str] = []
    chunk1_attempts = 0

    def fake_upload(file: str) -> SimpleNamespace:
        with lock:
            idx = len(uploaded_names)
            name = f"files/tmp-{Path(file).stem}-{idx}"
            uploaded_names.append(name)
        return SimpleNamespace(name=name, uri=f"https://files/{name}", mime_type="audio/mpeg")

    def fake_delete(name: str) -> None:
        with lock:
            deleted_names.append(name)

    def fake_create(**kwargs: object) -> SimpleNamespace:
        nonlocal active_calls, max_observed_concurrency, chunk1_attempts
        uri = str(kwargs["input"][0]["uri"])  # type: ignore[index]
        with lock:
            active_calls += 1
            max_observed_concurrency = max(max_observed_concurrency, active_calls)
        try:
            time.sleep(0.04)
            if "chunk_1" in uri:
                with lock:
                    chunk1_attempts += 1
                    attempt_now = chunk1_attempts
                if attempt_now == 1:
                    raise errors.APIError(429, {"error": {"message": "Rate limited"}})
            chunk_idx = int(uri.split("chunk_")[1].split("-")[0])
            return _make_word_resp([(f"chunk{chunk_idx}.", 10.0, 11.0)])
        finally:
            with lock:
                active_calls -= 1

    mock_client = MagicMock()
    mock_client.files.upload.side_effect = fake_upload
    mock_client.files.delete.side_effect = fake_delete
    mock_client.interactions.create.side_effect = fake_create

    provider = GoogleGenAIASRProvider(
        api_key="test-key",
        max_concurrency=3,
        max_retries=2,
        base_delay=0.01,
    )

    with (
        patch("app.providers.asr.google_genai_asr.probe_duration_ms", return_value=360_000),
        patch.object(provider, "_create_client", return_value=mock_client),
        patch.object(provider, "_split_audio_chunks", return_value=fake_chunks),
    ):
        segs = await provider.transcribe(fake_audio, media_id=media_id)

    assert len(segs) == 6
    assert [s.content for s in segs] == [f"chunk{i}." for i in range(6)]
    assert 2 <= max_observed_concurrency <= 3
    assert chunk1_attempts == 2
    # Every uploaded cloud file (including failed retry attempt) was cleaned up!
    assert len(uploaded_names) == 7
    assert sorted(deleted_names) == sorted(uploaded_names)


@pytest.mark.asyncio
async def test_google_genai_asr_fatal_402_does_not_retry_and_still_cleans_cloud_file(
    tmp_path: Path,
) -> None:
    fake_audio = tmp_path / "short.mp3"
    fake_audio.write_bytes(b"mp3")

    deleted: list[str] = []
    mock_client = MagicMock()
    mock_client.files.upload.return_value = SimpleNamespace(
        name="files/temp-402",
        uri="https://files/temp-402",
        mime_type="audio/mpeg",
    )
    mock_client.files.delete.side_effect = lambda name: deleted.append(name)
    mock_client.interactions.create.side_effect = errors.APIError(
        402, {"error": {"message": "Payment required"}}
    )

    provider = GoogleGenAIASRProvider(api_key="test-key", max_retries=3, base_delay=0.01)

    with (
        patch("app.providers.asr.google_genai_asr.probe_duration_ms", return_value=30_000),
        patch.object(provider, "_create_client", return_value=mock_client),
    ):
        with pytest.raises(GoogleGenAIASRError, match="billing/auth"):
            await provider.transcribe(fake_audio, media_id=uuid4())

    assert mock_client.interactions.create.call_count == 1
    assert deleted == ["files/temp-402"]


@pytest.mark.asyncio
async def test_semantic_topic_segmentation_uses_natural_llm_boundaries() -> None:
    media_id = uuid4()
    duration_ms = 20 * 60 * 1000  # 20 min
    segments = [
        TranscriptSegment(media_id=media_id, start_ms=0, end_ms=180_000, content="课程开场介绍背景。"),
        TranscriptSegment(media_id=media_id, start_ms=180_000, end_ms=840_000, content="深入讲解分布式一致性与Raft。"),
        TranscriptSegment(media_id=media_id, start_ms=840_000, end_ms=duration_ms, content="课堂总结与作业说明。"),
    ]

    class FakeTopicLLM:
        id = "fake_gemini"

        async def generate_structured(
            self, prompt: str, schema: dict, system_prompt: str | None = None
        ) -> dict:
            assert "Transcript:" in prompt
            return {
                "chapters": [
                    {
                        "start_ms": 0,
                        "end_ms": 182_000,  # slightly off 180_000 -> should snap to 180_000
                        "title": "课程开场与背景",
                        "summary": "介绍本节课的宏观背景。",
                        "keywords": ["背景", "开场"],
                    },
                    {
                        "start_ms": 182_000,
                        "end_ms": 838_000,  # slightly off 840_000 -> should snap to 840_000
                        "title": "分布式一致性与 Raft",
                        "summary": "详细拆解 Raft 算法核心机制。",
                        "keywords": ["Raft", "分布式一致性"],
                    },
                    {
                        "start_ms": 838_000,
                        "end_ms": duration_ms,
                        "title": "总结与作业",
                        "summary": "总结课程要点并布置实验作业。",
                        "keywords": ["总结", "作业"],
                    },
                ]
            }

    chapters = await segment_chapters_semantic(
        media_id=media_id,
        segments=segments,
        duration_ms=duration_ms,
        model_provider=FakeTopicLLM(),  # type: ignore[arg-type]
    )

    assert len(chapters) == 3
    assert [c.title for c in chapters] == ["课程开场与背景", "分布式一致性与 Raft", "总结与作业"]
    assert (chapters[0].start_ms, chapters[0].end_ms) == (0, 180_000)
    assert (chapters[1].start_ms, chapters[1].end_ms) == (180_000, 840_000)
    assert (chapters[2].start_ms, chapters[2].end_ms) == (840_000, duration_ms)


@given(
    duration_ms=st.integers(min_value=60_000, max_value=3_600_000),
    raw_spans=st.lists(
        st.tuples(
            st.integers(min_value=-10_000, max_value=3_700_000),
            st.integers(min_value=-10_000, max_value=3_700_000),
        ),
        min_size=1,
        max_size=12,
    ),
)
@settings(max_examples=60)
def test_normalize_semantic_chapters_always_contiguous_or_empty(
    duration_ms: int,
    raw_spans: list[tuple[int, int]],
) -> None:
    media_id = uuid4()
    raw_items = [
        {"start_ms": s, "end_ms": e, "title": f"Topic {i}", "summary": f"Summary {i}"}
        for i, (s, e) in enumerate(raw_spans)
    ]
    normalized = normalize_semantic_chapters(
        raw_items=raw_items,
        media_id=media_id,
        segments=[],
        duration_ms=duration_ms,
    )
    if not normalized:
        return
    assert normalized[0].start_ms == 0
    assert normalized[-1].end_ms == duration_ms
    for i, ch in enumerate(normalized):
        assert ch.start_ms < ch.end_ms
        if i > 0:
            assert normalized[i - 1].end_ms == ch.start_ms


def test_adaptive_fallback_chapter_ms_and_outline_budget() -> None:
    assert adaptive_fallback_chapter_ms(5 * 60 * 1000) == 120_000
    assert adaptive_fallback_chapter_ms(100 * 60 * 1000) == 300_000

    media_id = uuid4()
    segs = [
        TranscriptSegment(
            media_id=media_id,
            start_ms=i * 30_000,
            end_ms=(i + 1) * 30_000,
            content="测试内容" * 100,
        )
        for i in range(40)
    ]
    outline = build_timestamped_outline(segs, duration_ms=40 * 30_000, max_total_chars=8_000)
    assert len(outline.splitlines()) == 40
    assert "[0ms-30000ms | 00:00-00:30]" in outline


@pytest.mark.asyncio
async def test_google_genai_embed_texts_batches_large_inputs() -> None:
    provider = GoogleGenAIModelProvider(
        api_key="test-key",
        embedding_dim=768,
        embed_batch_size=50,
    )
    batch_sizes: list[int] = []

    def fake_embed_content(model: str, contents: list[object], config: object) -> SimpleNamespace:
        from google.genai import types as genai_types

        assert all(isinstance(c, genai_types.Content) for c in contents)
        batch_sizes.append(len(contents))
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[float(i)] * 4) for i in range(len(contents))]
        )

    mock_client = MagicMock()
    mock_client.models.embed_content.side_effect = fake_embed_content
    provider._client = mock_client

    vectors = await provider.embed_texts([f"chapter {i}" for i in range(120)])
    assert batch_sizes == [50, 50, 20]
    assert len(vectors) == 120


@pytest.mark.asyncio
async def test_ingest_pipeline_runs_asr_and_keyframes_in_parallel_and_checkpoints_partial_success(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "parallel.db"
    engine, session_factory = create_engine_and_session(f"sqlite+aiosqlite:///{db_path}")
    await init_sqlite_schema(engine)
    try:
        repo = SQLAlchemyTimelineRepository(session_factory)
        storage = LocalFSStorageProvider(tmp_path / "storage")
        ws = await repo.create_workspace(name="parallel-ws")

        fake_video = tmp_path / "clip.mp4"
        fake_video.write_bytes(b"fake-video-content")
        probe_res = MediaProbeResult(
            duration_ms=120_000,
            width=1280,
            height=720,
            has_audio=True,
            has_video=True,
            codec="h264",
            file_size=18,
            content_hash="abc123parallel",
        )

        asr_started = asyncio.Event()
        kf_started = asyncio.Event()
        both_overlapped = False

        class ParallelASR:
            id = "parallel_asr"

            async def transcribe(self, audio_path: Path, media_id: UUID) -> list[TranscriptSegment]:
                nonlocal both_overlapped
                asr_started.set()
                await asyncio.wait_for(kf_started.wait(), timeout=2.0)
                both_overlapped = True
                return [
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=0,
                        end_ms=60_000,
                        content="Parallel ASR finished.",
                    )
                ]

        async def fake_extract_keyframes(
            media_path: Path,
            media_id: UUID,
            output_dir: Path,
            duration_ms: int,
            storage: object,
        ) -> list[KeyframeInfo]:
            kf_started.set()
            await asyncio.wait_for(asr_started.wait(), timeout=2.0)
            return [
                KeyframeInfo(
                    media_id=media_id,
                    timestamp_ms=5_000,
                    thumb_path="keyframes/test/frame_00001.jpg",
                    dhash="0000000000000000",
                    scene_score=0.5,
                )
            ]

        pipeline = IngestPipeline(
            repo=repo,
            storage=storage,
            asr_provider=ParallelASR(),  # type: ignore[arg-type]
            retriever=None,
            model_provider=None,
        )

        with (
            patch("app.ingest.pipeline.probe_media", return_value=probe_res),
            patch("app.ingest.pipeline.extract_keyframes", side_effect=fake_extract_keyframes),
        ):
            asset = await pipeline.ingest_local_file(workspace_id=ws.id, file_path=fake_video)

        assert both_overlapped is True
        assert asset.ingest_status == "ready"
        assert set(asset.metadata["stages_completed"]) == {"keyframes", "transcript", "chapters"}

        # Also verify partial checkpoint survival: if ASR fails while keyframes succeed,
        # keyframes stage is persisted and skipped on the retry!
        fake_video2 = tmp_path / "clip2.mp4"
        fake_video2.write_bytes(b"fake-video-2")
        probe_res2 = MediaProbeResult(
            duration_ms=90_000,
            width=1280,
            height=720,
            has_audio=True,
            has_video=True,
            codec="h264",
            file_size=12,
            content_hash="abc456partial",
        )
        kf_calls = 0
        asr_attempts = 0

        class FlakyASR:
            id = "flaky_asr"

            async def transcribe(self, audio_path: Path, media_id: UUID) -> list[TranscriptSegment]:
                nonlocal asr_attempts
                asr_attempts += 1
                if asr_attempts == 1:
                    raise RuntimeError("transient ASR outage")
                return [
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=0,
                        end_ms=45_000,
                        content="Recovered transcript.",
                    )
                ]

        async def counting_keyframes(
            media_path: Path,
            media_id: UUID,
            output_dir: Path,
            duration_ms: int,
            storage: object,
        ) -> list[KeyframeInfo]:
            nonlocal kf_calls
            kf_calls += 1
            return [
                KeyframeInfo(
                    media_id=media_id,
                    timestamp_ms=3_000,
                    thumb_path="keyframes/test2/frame_00001.jpg",
                    dhash="0000000000000000",
                    scene_score=0.5,
                )
            ]

        pipeline2 = IngestPipeline(
            repo=repo,
            storage=storage,
            asr_provider=FlakyASR(),  # type: ignore[arg-type]
            retriever=None,
            model_provider=None,
        )

        with (
            patch("app.ingest.pipeline.probe_media", return_value=probe_res2),
            patch("app.ingest.pipeline.extract_keyframes", side_effect=counting_keyframes),
        ):
            with pytest.raises(RuntimeError, match="transient ASR outage"):
                await pipeline2.ingest_local_file(workspace_id=ws.id, file_path=fake_video2)
            assert kf_calls == 1

            recovered = await pipeline2.ingest_local_file(workspace_id=ws.id, file_path=fake_video2)
            assert recovered.ingest_status == "ready"
            assert kf_calls == 1  # Keyframes checkpoint survived and was NOT re-extracted!
            assert asr_attempts == 2
    finally:
        await engine.dispose()
