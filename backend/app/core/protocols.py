from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

from app.domain.models import (
    ArtifactRecord,
    KeyframeInfo,
    MediaAsset,
    RetrievalHit,
    RetrievalQuery,
    RuntimeRequest,
    SemanticChapter,
    ToolSpec,
    ToolTurnResponse,
    TranscriptSegment,
    UnifiedAgentEvent,
    VisualObservation,
    Workspace,
)


@runtime_checkable
class StorageProvider(Protocol):
    async def save_bytes(self, relative_path: str, data: bytes) -> str: ...
    async def resolve_path(self, relative_path: str) -> Path: ...
    async def read_bytes(self, relative_path: str) -> bytes: ...


@runtime_checkable
class ASRProvider(Protocol):
    id: str

    async def transcribe(self, audio_path: Path, media_id: UUID) -> list[TranscriptSegment]: ...


@runtime_checkable
class ModelProvider(Protocol):
    id: str

    async def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> str: ...

    async def generate_structured(
        self,
        prompt: str,
        schema: dict[str, Any],
        system_prompt: str | None = None,
    ) -> dict[str, Any]: ...

    async def inspect_images(
        self,
        image_paths: list[Path],
        question: str,
        timestamps_ms: list[int] | None = None,
    ) -> str: ...

    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> ToolTurnResponse: ...


@runtime_checkable
class RetrieverProvider(Protocol):
    id: str
    name: str
    description: str

    async def index_chapters(
        self,
        media_id: UUID,
        chapters: list[SemanticChapter],
        embeddings: list[list[float]] | None = None,
    ) -> int: ...

    async def search(self, query: RetrievalQuery) -> list[RetrievalHit]: ...


@runtime_checkable
class AgentRuntimeAdapter(Protocol):
    id: str
    name: str

    def is_available(self) -> tuple[bool, str | None]: ...

    async def stream_turn(
        self, req: RuntimeRequest
    ) -> AsyncIterator[UnifiedAgentEvent]: ...

    async def resume(
        self, thread_id: str, session_id: UUID, approved_plan: list[str] | None = None
    ) -> AsyncIterator[UnifiedAgentEvent]: ...


@runtime_checkable
class ExporterPlugin(Protocol):
    id: str
    name: str
    mime_type: str

    def export(
        self, artifact: ArtifactRecord, media_map: dict[UUID, MediaAsset] | None = None
    ) -> tuple[str, str]: ...


@runtime_checkable
class TimelineRepository(Protocol):
    async def list_media(self, workspace_id: UUID) -> list[MediaAsset]: ...
    async def get_media(self, media_id: UUID) -> MediaAsset | None: ...
    async def get_chapters(self, media_id: UUID) -> list[SemanticChapter]: ...
    async def get_transcript_range(
        self, media_id: UUID, start_ms: int, end_ms: int
    ) -> list[TranscriptSegment]: ...
    async def list_keyframes(
        self, media_id: UUID, start_ms: int | None = None, end_ms: int | None = None
    ) -> list[KeyframeInfo]: ...
    async def get_cached_visual_observation(
        self, media_id: UUID, start_ms: int, end_ms: int, question_hash: str
    ) -> VisualObservation | None: ...
    async def save_visual_observation(self, obs: VisualObservation) -> VisualObservation: ...
    async def save_artifact(self, artifact: ArtifactRecord) -> ArtifactRecord: ...
    async def get_workspace(self, workspace_id: UUID) -> Workspace | None: ...
