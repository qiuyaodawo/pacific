from __future__ import annotations

from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    ArtifactORM,
    ChatMessageORM,
    ChatSessionORM,
    KeyframeIndexORM,
    MediaAssetORM,
    SemanticChapterORM,
    TranscriptSegmentORM,
    VisualObservationORM,
    WorkspaceORM,
)
from app.domain.models import (
    ArtifactRecord,
    KeyframeInfo,
    MediaAsset,
    SemanticChapter,
    TranscriptSegment,
    VisualObservation,
    Workspace,
)


def _to_workspace(row: WorkspaceORM) -> Workspace:
    return Workspace(
        id=row.id,
        name=row.name,
        description=row.description,
        created_at=row.created_at,
    )


def _to_media(row: MediaAssetORM) -> MediaAsset:
    return MediaAsset(
        id=row.id,
        workspace_id=row.workspace_id,
        source_type=row.source_type,  # type: ignore[arg-type]
        source_uri=row.source_uri,
        content_hash=row.content_hash,
        title=row.title,
        duration_ms=row.duration_ms,
        ingest_status=row.ingest_status,  # type: ignore[arg-type]
        metadata=dict(row.metadata_json or {}),
        created_at=row.created_at,
    )


def _to_segment(row: TranscriptSegmentORM) -> TranscriptSegment:
    return TranscriptSegment(
        id=row.id,
        media_id=row.media_id,
        start_ms=row.start_ms,
        end_ms=row.end_ms,
        speaker=row.speaker,
        content=row.content,
    )


def _to_keyframe(row: KeyframeIndexORM) -> KeyframeInfo:
    return KeyframeInfo(
        id=row.id,
        media_id=row.media_id,
        timestamp_ms=row.timestamp_ms,
        thumb_path=row.thumb_path,
        dhash=row.dhash,
        scene_score=row.scene_score,
    )


def _to_chapter(row: SemanticChapterORM) -> SemanticChapter:
    return SemanticChapter(
        id=row.id,
        media_id=row.media_id,
        start_ms=row.start_ms,
        end_ms=row.end_ms,
        title=row.title,
        summary=row.summary,
        keywords=list(row.keywords or []),
    )


def _to_visual_obs(row: VisualObservationORM) -> VisualObservation:
    return VisualObservation(
        id=row.id,
        media_id=row.media_id,
        start_ms=row.start_ms,
        end_ms=row.end_ms,
        question_hash=row.question_hash,
        observation_text=row.observation_text,
        frame_paths=list(row.frame_paths or []),
    )


def _to_artifact(row: ArtifactORM) -> ArtifactRecord:
    return ArtifactRecord(
        id=row.id,
        session_id=row.session_id,
        skill_id=row.skill_id,
        renderer_type=row.renderer_type,
        version=row.version,
        content_json=dict(row.content_json or {}),
        citations_json=list(row.citations_json or []),
        verification_report=dict(row.verification_report or {}),
        created_at=row.created_at,
    )


class SQLAlchemyTimelineRepository:
    """Async SQLAlchemy 2.0 repository supporting PostgreSQL 17 and SQLite."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    # --- Workspaces ---

    async def create_workspace(
        self,
        name: str,
        description: str | None = None,
        workspace_id: UUID | None = None,
    ) -> Workspace:
        async with self._session_factory() as session:
            row = WorkspaceORM(
                id=workspace_id or uuid4(),
                name=name,
                description=description,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_workspace(row)

    async def get_workspace(self, workspace_id: UUID) -> Workspace | None:
        async with self._session_factory() as session:
            row = await session.get(WorkspaceORM, workspace_id)
            return _to_workspace(row) if row is not None else None

    async def list_workspaces(self) -> list[Workspace]:
        async with self._session_factory() as session:
            stmt = select(WorkspaceORM).order_by(WorkspaceORM.created_at.desc())
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_workspace(r) for r in rows]

    # --- Media Assets ---

    async def create_media_asset(self, asset: MediaAsset) -> MediaAsset:
        async with self._session_factory() as session:
            row = MediaAssetORM(
                id=asset.id,
                workspace_id=asset.workspace_id,
                source_type=asset.source_type,
                source_uri=asset.source_uri,
                content_hash=asset.content_hash,
                title=asset.title,
                duration_ms=asset.duration_ms,
                ingest_status=asset.ingest_status,
                metadata_json=dict(asset.metadata),
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_media(row)

    async def get_media(self, media_id: UUID) -> MediaAsset | None:
        async with self._session_factory() as session:
            row = await session.get(MediaAssetORM, media_id)
            return _to_media(row) if row is not None else None

    async def get_media_by_hash(
        self, workspace_id: UUID, content_hash: str
    ) -> MediaAsset | None:
        async with self._session_factory() as session:
            stmt = select(MediaAssetORM).where(
                MediaAssetORM.workspace_id == workspace_id,
                MediaAssetORM.content_hash == content_hash,
            )
            row = (await session.execute(stmt)).scalars().first()
            return _to_media(row) if row is not None else None

    async def list_media(self, workspace_id: UUID) -> list[MediaAsset]:
        async with self._session_factory() as session:
            stmt = (
                select(MediaAssetORM)
                .where(MediaAssetORM.workspace_id == workspace_id)
                .order_by(MediaAssetORM.created_at.desc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_media(r) for r in rows]

    async def update_media_status(
        self,
        media_id: UUID,
        status: Literal["pending", "parsing", "ready", "failed"],
        duration_ms: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> MediaAsset | None:
        async with self._session_factory() as session:
            row = await session.get(MediaAssetORM, media_id)
            if row is None:
                return None
            row.ingest_status = status
            if duration_ms is not None:
                row.duration_ms = duration_ms
            if metadata is not None:
                merged = dict(row.metadata_json or {})
                merged.update(metadata)
                row.metadata_json = merged
            await session.commit()
            await session.refresh(row)
            return _to_media(row)

    # --- Transcript Segments (L0) ---

    async def save_transcript_segments(
        self,
        media_id: UUID,
        segments: list[TranscriptSegment],
        replace: bool = True,
    ) -> list[TranscriptSegment]:
        async with self._session_factory() as session:
            if replace:
                await session.execute(
                    delete(TranscriptSegmentORM).where(TranscriptSegmentORM.media_id == media_id)
                )
            rows = [
                TranscriptSegmentORM(
                    media_id=media_id,
                    start_ms=seg.start_ms,
                    end_ms=seg.end_ms,
                    speaker=seg.speaker,
                    content=seg.content,
                )
                for seg in segments
            ]
            session.add_all(rows)
            await session.flush()

            dialect_name = session.bind.dialect.name if session.bind else ""
            if dialect_name == "postgresql" and rows:
                await session.execute(
                    update(TranscriptSegmentORM)
                    .where(TranscriptSegmentORM.media_id == media_id)
                    .values(
                        search_tsv=func.to_tsvector("simple", TranscriptSegmentORM.content)
                    )
                )

            await session.commit()
            for r in rows:
                await session.refresh(r)
            return [_to_segment(r) for r in rows]

    async def get_transcript_range(
        self, media_id: UUID, start_ms: int, end_ms: int
    ) -> list[TranscriptSegment]:
        async with self._session_factory() as session:
            stmt = (
                select(TranscriptSegmentORM)
                .where(
                    TranscriptSegmentORM.media_id == media_id,
                    TranscriptSegmentORM.end_ms >= start_ms,
                    TranscriptSegmentORM.start_ms <= end_ms,
                )
                .order_by(TranscriptSegmentORM.start_ms.asc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_segment(r) for r in rows]

    async def count_transcript_segments(self, media_id: UUID) -> int:
        async with self._session_factory() as session:
            stmt = (
                select(func.count())
                .select_from(TranscriptSegmentORM)
                .where(TranscriptSegmentORM.media_id == media_id)
            )
            return int((await session.execute(stmt)).scalar_one())

    # --- Keyframes ---

    async def save_keyframes(
        self,
        media_id: UUID,
        keyframes: list[KeyframeInfo],
        replace: bool = True,
    ) -> list[KeyframeInfo]:
        async with self._session_factory() as session:
            if replace:
                await session.execute(
                    delete(KeyframeIndexORM).where(KeyframeIndexORM.media_id == media_id)
                )
            rows = [
                KeyframeIndexORM(
                    media_id=media_id,
                    timestamp_ms=kf.timestamp_ms,
                    thumb_path=kf.thumb_path,
                    dhash=kf.dhash,
                    scene_score=kf.scene_score,
                )
                for kf in keyframes
            ]
            session.add_all(rows)
            await session.commit()
            for r in rows:
                await session.refresh(r)
            return [_to_keyframe(r) for r in rows]

    async def list_keyframes(
        self,
        media_id: UUID,
        start_ms: int | None = None,
        end_ms: int | None = None,
    ) -> list[KeyframeInfo]:
        async with self._session_factory() as session:
            stmt = select(KeyframeIndexORM).where(KeyframeIndexORM.media_id == media_id)
            if start_ms is not None:
                stmt = stmt.where(KeyframeIndexORM.timestamp_ms >= start_ms)
            if end_ms is not None:
                stmt = stmt.where(KeyframeIndexORM.timestamp_ms <= end_ms)
            stmt = stmt.order_by(KeyframeIndexORM.timestamp_ms.asc())
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_keyframe(r) for r in rows]

    # --- Semantic Chapters (L1) ---

    async def save_chapters(
        self,
        media_id: UUID,
        chapters: list[SemanticChapter],
        embeddings: list[list[float]] | None = None,
        replace: bool = True,
    ) -> list[SemanticChapter]:
        if embeddings is not None and len(embeddings) != len(chapters):
            raise ValueError(
                f"embeddings length ({len(embeddings)}) must match chapters length ({len(chapters)})"
            )
        async with self._session_factory() as session:
            if replace:
                await session.execute(
                    delete(SemanticChapterORM).where(SemanticChapterORM.media_id == media_id)
                )
            rows: list[SemanticChapterORM] = []
            for idx, ch in enumerate(chapters):
                emb = embeddings[idx] if embeddings is not None else None
                rows.append(
                    SemanticChapterORM(
                        media_id=media_id,
                        start_ms=ch.start_ms,
                        end_ms=ch.end_ms,
                        title=ch.title,
                        summary=ch.summary,
                        keywords=list(ch.keywords),
                        embedding=emb,
                    )
                )
            session.add_all(rows)
            await session.flush()

            dialect_name = session.bind.dialect.name if session.bind else ""
            if dialect_name == "postgresql" and rows:
                await session.execute(
                    update(SemanticChapterORM)
                    .where(SemanticChapterORM.media_id == media_id)
                    .values(
                        search_tsv=func.to_tsvector(
                            "simple",
                            SemanticChapterORM.title + " " + SemanticChapterORM.summary,
                        )
                    )
                )

            await session.commit()
            for r in rows:
                await session.refresh(r)
            return [_to_chapter(r) for r in rows]

    async def get_chapters(self, media_id: UUID) -> list[SemanticChapter]:
        async with self._session_factory() as session:
            stmt = (
                select(SemanticChapterORM)
                .where(SemanticChapterORM.media_id == media_id)
                .order_by(SemanticChapterORM.start_ms.asc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_chapter(r) for r in rows]

    # --- Visual Observations ---

    async def get_cached_visual_observation(
        self,
        media_id: UUID,
        start_ms: int,
        end_ms: int,
        question_hash: str,
    ) -> VisualObservation | None:
        async with self._session_factory() as session:
            stmt = select(VisualObservationORM).where(
                VisualObservationORM.media_id == media_id,
                VisualObservationORM.start_ms == start_ms,
                VisualObservationORM.end_ms == end_ms,
                VisualObservationORM.question_hash == question_hash,
            )
            row = (await session.execute(stmt)).scalars().first()
            return _to_visual_obs(row) if row is not None else None

    async def save_visual_observation(self, obs: VisualObservation) -> VisualObservation:
        async with self._session_factory() as session:
            row = VisualObservationORM(
                media_id=obs.media_id,
                start_ms=obs.start_ms,
                end_ms=obs.end_ms,
                question_hash=obs.question_hash,
                observation_text=obs.observation_text,
                frame_paths=list(obs.frame_paths),
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_visual_obs(row)

    # --- Chat Sessions & Messages ---

    async def create_session(
        self,
        workspace_id: UUID,
        title: str | None = None,
        runtime_adapter: str = "native_python",
        retriever_strategy: str = "pg_hierarchical_hybrid",
        session_id: UUID | None = None,
    ) -> dict[str, Any]:
        async with self._session_factory() as session:
            row = ChatSessionORM(
                id=session_id or uuid4(),
                workspace_id=workspace_id,
                title=title,
                runtime_adapter=runtime_adapter,
                retriever_strategy=retriever_strategy,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return {
                "id": row.id,
                "workspace_id": row.workspace_id,
                "title": row.title,
                "runtime_adapter": row.runtime_adapter,
                "retriever_strategy": row.retriever_strategy,
                "created_at": row.created_at,
            }

    async def list_sessions(self, workspace_id: UUID) -> list[dict[str, Any]]:
        async with self._session_factory() as session:
            stmt = (
                select(ChatSessionORM)
                .where(ChatSessionORM.workspace_id == workspace_id)
                .order_by(ChatSessionORM.created_at.desc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [
                {
                    "id": r.id,
                    "workspace_id": r.workspace_id,
                    "title": r.title,
                    "runtime_adapter": r.runtime_adapter,
                    "retriever_strategy": r.retriever_strategy,
                    "created_at": r.created_at,
                }
                for r in rows
            ]

    async def get_session_with_messages(self, session_id: UUID) -> dict[str, Any] | None:
        async with self._session_factory() as session:
            row = await session.get(ChatSessionORM, session_id)
            if row is None:
                return None
            msg_stmt = (
                select(ChatMessageORM)
                .where(ChatMessageORM.session_id == session_id)
                .order_by(ChatMessageORM.created_at.asc())
            )
            msgs = (await session.execute(msg_stmt)).scalars().all()
            art_stmt = (
                select(ArtifactORM)
                .where(ArtifactORM.session_id == session_id)
                .order_by(ArtifactORM.created_at.asc(), ArtifactORM.version.asc())
            )
            arts = (await session.execute(art_stmt)).scalars().all()
            return {
                "id": row.id,
                "workspace_id": row.workspace_id,
                "title": row.title,
                "runtime_adapter": row.runtime_adapter,
                "retriever_strategy": row.retriever_strategy,
                "created_at": row.created_at,
                "messages": [
                    {
                        "id": m.id,
                        "session_id": m.session_id,
                        "role": m.role,
                        "content": m.content,
                        "events_json": list(m.events_json or []),
                        "created_at": m.created_at,
                    }
                    for m in msgs
                ],
                "artifacts": [_to_artifact(a) for a in arts],
            }

    async def append_message(
        self,
        session_id: UUID,
        role: str,
        content: str,
        events_json: list[dict[str, Any]] | None = None,
        message_id: UUID | None = None,
    ) -> dict[str, Any]:
        async with self._session_factory() as session:
            row = ChatMessageORM(
                id=message_id or uuid4(),
                session_id=session_id,
                role=role,
                content=content,
                events_json=list(events_json or []),
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return {
                "id": row.id,
                "session_id": row.session_id,
                "role": row.role,
                "content": row.content,
                "events_json": list(row.events_json or []),
                "created_at": row.created_at,
            }

    # --- Artifacts ---

    async def save_artifact(self, artifact: ArtifactRecord) -> ArtifactRecord:
        async with self._session_factory() as session:
            max_ver_stmt = select(func.coalesce(func.max(ArtifactORM.version), 0)).where(
                ArtifactORM.session_id == artifact.session_id,
                ArtifactORM.skill_id == artifact.skill_id,
            )
            current_max = int((await session.execute(max_ver_stmt)).scalar_one())
            next_version = max(artifact.version, current_max + 1)

            row = ArtifactORM(
                id=artifact.id,
                session_id=artifact.session_id,
                skill_id=artifact.skill_id,
                renderer_type=artifact.renderer_type,
                version=next_version,
                content_json=dict(artifact.content_json),
                citations_json=list(artifact.citations_json),
                verification_report=dict(artifact.verification_report),
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return _to_artifact(row)

    async def list_artifacts(self, session_id: UUID) -> list[ArtifactRecord]:
        async with self._session_factory() as session:
            stmt = (
                select(ArtifactORM)
                .where(ArtifactORM.session_id == session_id)
                .order_by(ArtifactORM.created_at.asc(), ArtifactORM.version.asc())
            )
            rows = (await session.execute(stmt)).scalars().all()
            return [_to_artifact(r) for r in rows]

    async def get_artifact(self, artifact_id: UUID) -> ArtifactRecord | None:
        async with self._session_factory() as session:
            row = await session.get(ArtifactORM, artifact_id)
            return _to_artifact(row) if row is not None else None
