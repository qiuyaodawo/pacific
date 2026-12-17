from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from app.core.protocols import ASRProvider, ModelProvider, RetrieverProvider, StorageProvider
from app.db.repository import SQLAlchemyTimelineRepository
from app.domain.models import MediaAsset, TranscriptSegment
from app.ingest.chapter_segmenter import segment_chapters_semantic
from app.ingest.frame_extractor import extract_keyframes
from app.ingest.media_probe import probe_media
from app.ingest.url_fetcher import UrlFetcher
from app.providers.asr.native_subtitle import parse_subtitle_file


class IngestPipeline:
    """Idempotent, stage-checkpointed media ingestion pipeline."""

    def __init__(
        self,
        repo: SQLAlchemyTimelineRepository,
        storage: StorageProvider,
        asr_provider: ASRProvider,
        retriever: RetrieverProvider | None = None,
        model_provider: ModelProvider | None = None,
    ) -> None:
        self._repo = repo
        self._storage = storage
        self._asr = asr_provider
        self._retriever = retriever
        self._model = model_provider

    async def ingest_local_file(
        self,
        workspace_id: UUID,
        file_path: Path,
        title: str | None = None,
        subtitle_path: Path | None = None,
        media_id: UUID | None = None,
        source_type: str = "local_file",
        source_uri: str | None = None,
    ) -> MediaAsset:
        probe = await probe_media(file_path)
        existing = await self._repo.get_media_by_hash(workspace_id, probe.content_hash)
        if existing is not None and existing.ingest_status == "ready":
            return existing

        probe_meta: dict[str, Any] = {
            "width": probe.width,
            "height": probe.height,
            "has_audio": probe.has_audio,
            "has_video": probe.has_video,
            "codec": probe.codec,
            "file_size": probe.file_size,
        }

        if existing is not None:
            asset = await self._repo.update_media_status(
                existing.id,
                "parsing",
                duration_ms=probe.duration_ms,
                metadata=probe_meta,
            )
            assert asset is not None
        else:
            asset = await self._repo.create_media_asset(
                MediaAsset(
                    id=media_id or uuid4(),
                    workspace_id=workspace_id,
                    source_type="url" if source_type == "url" else "local_file",
                    source_uri=source_uri or str(file_path.resolve()),
                    content_hash=probe.content_hash,
                    title=title or file_path.stem,
                    duration_ms=probe.duration_ms,
                    ingest_status="parsing",
                    metadata={**probe_meta, "stages_completed": []},
                )
            )

        stages_completed: list[str] = list(asset.metadata.get("stages_completed", []))
        try:
            # Stage 1 (Transcript L0) & Stage 2 (Keyframes) are independent — run in parallel!
            need_transcript = "transcript" not in stages_completed
            need_keyframes = "keyframes" not in stages_completed and probe.has_video

            async def _run_transcript() -> list[TranscriptSegment]:
                if subtitle_path is not None and subtitle_path.exists():
                    return parse_subtitle_file(subtitle_path, asset.id)
                return await self._asr.transcribe(file_path, asset.id)

            async def _run_keyframes() -> list[Any]:
                kf_dir = await self._storage.resolve_path(f"keyframes/{asset.id}")
                return await extract_keyframes(
                    media_path=file_path,
                    media_id=asset.id,
                    output_dir=kf_dir,
                    duration_ms=probe.duration_ms,
                    storage=self._storage,
                )

            segments: list[TranscriptSegment]
            if need_transcript and need_keyframes:
                transcript_res, keyframes_res = await asyncio.gather(
                    _run_transcript(),
                    _run_keyframes(),
                    return_exceptions=True,
                )
                first_error: BaseException | None = None

                if isinstance(keyframes_res, BaseException):
                    first_error = keyframes_res
                else:
                    await self._repo.save_keyframes(asset.id, keyframes_res)
                    stages_completed.append("keyframes")
                    await self._repo.update_media_status(
                        asset.id,
                        "parsing",
                        metadata={
                            "stages_completed": list(stages_completed),
                            "keyframe_count": len(keyframes_res),
                        },
                    )

                if isinstance(transcript_res, BaseException):
                    first_error = transcript_res
                else:
                    segments = await self._repo.save_transcript_segments(asset.id, transcript_res)
                    stages_completed.append("transcript")
                    await self._repo.update_media_status(
                        asset.id,
                        "parsing",
                        metadata={
                            "stages_completed": list(stages_completed),
                            "transcript_count": len(segments),
                        },
                    )

                if first_error is not None:
                    raise first_error
            else:
                if need_transcript:
                    segments = await _run_transcript()
                    segments = await self._repo.save_transcript_segments(asset.id, segments)
                    stages_completed.append("transcript")
                    await self._repo.update_media_status(
                        asset.id,
                        "parsing",
                        metadata={
                            "stages_completed": list(stages_completed),
                            "transcript_count": len(segments),
                        },
                    )
                else:
                    segments = await self._repo.get_transcript_range(
                        asset.id, 0, max(1, probe.duration_ms)
                    )

                if need_keyframes:
                    keyframes = await _run_keyframes()
                    await self._repo.save_keyframes(asset.id, keyframes)
                    stages_completed.append("keyframes")
                    await self._repo.update_media_status(
                        asset.id,
                        "parsing",
                        metadata={
                            "stages_completed": list(stages_completed),
                            "keyframe_count": len(keyframes),
                        },
                    )

            # Stage 3: Semantic Chapters (L1) + 768-dim Embeddings
            if "chapters" not in stages_completed:
                chapters = await segment_chapters_semantic(
                    media_id=asset.id,
                    segments=segments,
                    duration_ms=probe.duration_ms,
                    model_provider=self._model,
                )
                embeddings: list[list[float]] | None = None
                if self._model is not None and chapters:
                    texts = [
                        f"{ch.title}\n{ch.summary}\n{' '.join(ch.keywords)}".strip()
                        for ch in chapters
                    ]
                    embeddings = await self._model.embed_texts(texts)

                if self._retriever is not None:
                    await self._retriever.index_chapters(
                        asset.id, chapters, embeddings=embeddings
                    )
                else:
                    await self._repo.save_chapters(asset.id, chapters, embeddings=embeddings)

                stages_completed.append("chapters")
                await self._repo.update_media_status(
                    asset.id,
                    "parsing",
                    metadata={"stages_completed": stages_completed, "chapter_count": len(chapters)},
                )

            ready_asset = await self._repo.update_media_status(
                asset.id,
                "ready",
                duration_ms=probe.duration_ms,
                metadata={"stages_completed": stages_completed},
            )
            assert ready_asset is not None
            return ready_asset
        except Exception as exc:
            await self._repo.update_media_status(
                asset.id,
                "failed",
                metadata={"error": str(exc), "stages_completed": stages_completed},
            )
            raise

    async def ingest_url(
        self,
        workspace_id: UUID,
        url: str,
        title: str | None = None,
    ) -> MediaAsset:
        downloads_root = await self._storage.resolve_path("downloads")
        fetcher = UrlFetcher(downloads_root)
        fetched = await fetcher.fetch(url=url, subdir=str(workspace_id), title_override=title)
        return await self.ingest_local_file(
            workspace_id=workspace_id,
            file_path=fetched.media_path,
            title=fetched.title,
            subtitle_path=fetched.subtitle_path,
            source_type="url",
            source_uri=fetched.webpage_url,
        )
