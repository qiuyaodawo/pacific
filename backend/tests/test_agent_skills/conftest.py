from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

import pytest

from app.domain.models import (
    ArtifactRecord,
    KeyframeInfo,
    MediaAsset,
    RetrievalHit,
    RetrievalQuery,
    SemanticChapter,
    TranscriptSegment,
    VisualObservation,
    Workspace,
)
from app.providers.llm.demo import DemoModelProvider
from app.skills.registry import SkillRegistry


class InMemoryTimelineRepo:
    """In-memory TimelineRepository implementation for unit & property tests."""

    def __init__(self) -> None:
        self.workspaces: dict[UUID, Workspace] = {}
        self.media: dict[UUID, MediaAsset] = {}
        self.chapters: dict[UUID, list[SemanticChapter]] = {}
        self.transcripts: dict[UUID, list[TranscriptSegment]] = {}
        self.keyframes: dict[UUID, list[KeyframeInfo]] = {}
        self.visual_obs: list[VisualObservation] = []
        self.artifacts: list[ArtifactRecord] = []

    async def list_media(self, workspace_id: UUID) -> list[MediaAsset]:
        return [m for m in self.media.values() if m.workspace_id == workspace_id]

    async def get_media(self, media_id: UUID) -> MediaAsset | None:
        return self.media.get(media_id)

    async def get_chapters(self, media_id: UUID) -> list[SemanticChapter]:
        return list(self.chapters.get(media_id, []))

    async def get_transcript_range(
        self, media_id: UUID, start_ms: int, end_ms: int
    ) -> list[TranscriptSegment]:
        segs = self.transcripts.get(media_id, [])
        return [s for s in segs if s.end_ms >= start_ms and s.start_ms <= end_ms]

    async def list_keyframes(
        self, media_id: UUID, start_ms: int | None = None, end_ms: int | None = None
    ) -> list[KeyframeInfo]:
        kfs = self.keyframes.get(media_id, [])
        out = []
        for kf in kfs:
            if start_ms is not None and kf.timestamp_ms < start_ms:
                continue
            if end_ms is not None and kf.timestamp_ms > end_ms:
                continue
            out.append(kf)
        return out

    async def get_cached_visual_observation(
        self, media_id: UUID, start_ms: int, end_ms: int, question_hash: str
    ) -> VisualObservation | None:
        for obs in self.visual_obs:
            if (
                obs.media_id == media_id
                and obs.start_ms == start_ms
                and obs.end_ms == end_ms
                and obs.question_hash == question_hash
            ):
                return obs
        return None

    async def save_visual_observation(self, obs: VisualObservation) -> VisualObservation:
        obs.id = len(self.visual_obs) + 1
        self.visual_obs.append(obs)
        return obs

    async def list_visual_observations(self, media_id: UUID) -> list[VisualObservation]:
        return [o for o in self.visual_obs if o.media_id == media_id]

    async def save_artifact(self, artifact: ArtifactRecord) -> ArtifactRecord:
        self.artifacts.append(artifact)
        return artifact

    async def get_workspace(self, workspace_id: UUID) -> Workspace | None:
        return self.workspaces.get(workspace_id)


class InMemoryRetriever:
    id: str = "pg_hierarchical_hybrid"
    name: str = "In-Memory Test Retriever"
    description: str = "Test retriever"

    def __init__(self, repo: InMemoryTimelineRepo) -> None:
        self.repo = repo

    async def index_chapters(
        self,
        media_id: UUID,
        chapters: list[SemanticChapter],
        embeddings: list[list[float]] | None = None,
    ) -> int:
        self.repo.chapters[media_id] = list(chapters)
        return len(chapters)

    async def search(self, query: RetrievalQuery) -> list[RetrievalHit]:
        hits: list[RetrievalHit] = []
        assets = await self.repo.list_media(query.workspace_id)
        for asset in assets:
            if query.media_ids and asset.id not in query.media_ids:
                continue
            for ch in self.repo.chapters.get(asset.id, []):
                if query.start_ms is not None and ch.end_ms < query.start_ms:
                    continue
                if query.end_ms is not None and ch.start_ms > query.end_ms:
                    continue
                hits.append(
                    RetrievalHit(
                        media_id=asset.id,
                        media_title=asset.title,
                        chapter_id=ch.id,
                        start_ms=ch.start_ms,
                        end_ms=ch.end_ms,
                        title=ch.title,
                        summary=ch.summary,
                        snippet=ch.summary,
                        score=0.9,
                        strategy=self.id,
                    )
                )
        return hits[: query.top_k]


@pytest.fixture
def skills_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "skills"


@pytest.fixture
def skill_registry(skills_dir: Path) -> SkillRegistry:
    return SkillRegistry(skills_dir=skills_dir)


@pytest.fixture
def demo_provider() -> DemoModelProvider:
    return DemoModelProvider()


@pytest.fixture
def populated_repo() -> tuple[InMemoryTimelineRepo, UUID, UUID]:
    repo = InMemoryTimelineRepo()
    ws_id = uuid4()
    media_id = uuid4()
    repo.workspaces[ws_id] = Workspace(id=ws_id, name="Test Workspace")
    repo.media[media_id] = MediaAsset(
        id=media_id,
        workspace_id=ws_id,
        source_type="local_file",
        source_uri="/tmp/lecture.mp4",
        content_hash="abc123",
        title="Gradient Descent Lecture",
        duration_ms=60_000,
        ingest_status="ready",
        metadata={"l2_summary": "Overview of gradient descent optimization."},
    )
    repo.chapters[media_id] = [
        SemanticChapter(
            id=1,
            media_id=media_id,
            start_ms=0,
            end_ms=30_000,
            title="Introduction to Loss Functions",
            summary="Explains MSE loss and learning rate.",
            keywords=["loss", "mse", "gradient"],
        ),
        SemanticChapter(
            id=2,
            media_id=media_id,
            start_ms=30_000,
            end_ms=60_000,
            title="Convergence and Step Size",
            summary="Discusses step size and saddle points.",
            keywords=["convergence", "step size"],
        ),
    ]
    repo.transcripts[media_id] = [
        TranscriptSegment(
            id=1,
            media_id=media_id,
            start_ms=1_000,
            end_ms=10_000,
            speaker="Instructor",
            content="Gradient descent minimizes the mean squared error loss function.",
        ),
        TranscriptSegment(
            id=2,
            media_id=media_id,
            start_ms=32_000,
            end_ms=45_000,
            speaker="Instructor",
            content="Choosing a proper learning rate ensures smooth convergence.",
        ),
    ]
    repo.keyframes[media_id] = [
        KeyframeInfo(
            id=1,
            media_id=media_id,
            timestamp_ms=5_000,
            thumb_path="keyframes/kf_5000.jpg",
            scene_score=0.75,
        )
    ]
    return repo, ws_id, media_id
