from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class Workspace(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    description: str | None = None
    created_at: datetime | None = None


class MediaAsset(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    workspace_id: UUID
    source_type: Literal["local_file", "url"]
    source_uri: str
    content_hash: str
    title: str
    duration_ms: int = 0
    ingest_status: Literal["pending", "parsing", "ready", "failed"] = "pending"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class TranscriptSegment(BaseModel):
    id: int | None = None
    media_id: UUID
    start_ms: int
    end_ms: int
    speaker: str | None = None
    content: str


class KeyframeInfo(BaseModel):
    id: int | None = None
    media_id: UUID
    timestamp_ms: int
    thumb_path: str
    dhash: str = ""
    scene_score: float = 0.0


class SemanticChapter(BaseModel):
    id: int | None = None
    media_id: UUID
    start_ms: int
    end_ms: int
    title: str
    summary: str
    keywords: list[str] = Field(default_factory=list)


class VisualObservation(BaseModel):
    id: int | None = None
    media_id: UUID
    start_ms: int
    end_ms: int
    question_hash: str
    observation_text: str
    frame_paths: list[str] = Field(default_factory=list)


class RetrievalQuery(BaseModel):
    workspace_id: UUID
    query: str
    media_ids: list[UUID] | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    top_k: int = 5


class RetrievalHit(BaseModel):
    media_id: UUID
    media_title: str = ""
    chapter_id: int | None = None
    start_ms: int
    end_ms: int
    title: str
    summary: str
    snippet: str = ""
    score: float = 0.0
    strategy: str = "pg_hierarchical_hybrid"


class ClaimCitation(BaseModel):
    media_id: UUID
    start_ms: int
    end_ms: int
    source: Literal["transcript", "vision", "both"] = "transcript"
    evidence_text: str
    claim_text: str


class ClaimVerificationReport(BaseModel):
    passed: bool
    total_claims: int
    verified_claims: int
    issues: list[str] = Field(default_factory=list)


class SkillManifest(BaseModel):
    id: str
    name: str
    version: str = "1.0.0"
    description: str = ""
    scope: Literal["single", "workspace", "single_or_workspace"] = "single_or_workspace"
    default_track: Literal["fast_chat", "deep_skill_graph"] = "deep_skill_graph"
    vision_mode: Literal["low", "on_demand", "high"] = "on_demand"
    allowed_tools: list[str] = Field(default_factory=list)
    artifact_renderer: Literal[
        "structured_report", "study_deck", "comparison_matrix", "markdown"
    ] = "structured_report"
    critic_checklist: list[str] = Field(default_factory=list)
    exporters: list[str] = Field(default_factory=lambda: ["markdown_with_frames", "json_export"])


class SkillDefinition(BaseModel):
    manifest: SkillManifest
    instructions: str
    output_schema: dict[str, Any] = Field(default_factory=dict)


class ArtifactRecord(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    session_id: UUID
    skill_id: str
    renderer_type: str
    version: int = 1
    content_json: dict[str, Any] = Field(default_factory=dict)
    citations_json: list[dict[str, Any]] = Field(default_factory=list)
    verification_report: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class RuntimeBudget(BaseModel):
    max_rounds: int = 2
    max_tool_calls: int = 16
    max_vision_frames_per_call: int = 6
    max_duration_sec: int = 180


class SelectedRange(BaseModel):
    media_id: UUID
    start_ms: int
    end_ms: int


class RuntimeRequest(BaseModel):
    session_id: UUID
    workspace_id: UUID
    user_message: str
    skill_id: str | None = None
    selected_range: SelectedRange | None = None
    retriever_strategy: str = "pg_hierarchical_hybrid"
    model: str | None = None
    hitl_confirm: bool = False
    budget: RuntimeBudget = Field(default_factory=RuntimeBudget)


EventType = Literal[
    "route_decided",
    "plan_updated",
    "tool_call",
    "tool_result",
    "frame_inspected",
    "claim_verified",
    "text_delta",
    "artifact_patch",
    "checkpoint_saved",
    "error",
    "done",
]


class UnifiedAgentEvent(BaseModel):
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)


class ToolSpec(BaseModel):
    """Provider-agnostic tool definition for native Function Calling loops."""

    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class ToolCallRequest(BaseModel):
    """Normalized model tool-call invocation independent of vendor SDKs."""

    call_id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolTurnResponse(BaseModel):
    """Single model turn output: either final text, tool_calls to execute, or both."""

    text: str = ""
    tool_calls: list[ToolCallRequest] = Field(default_factory=list)
    provider_meta: Any = Field(default=None, exclude=True)


class BackgroundJob(BaseModel):
    id: int | None = None
    job_type: Literal["ingest", "reindex", "export"]
    idempotency_key: str
    status: Literal["queued", "running", "completed", "dead_letter"] = "queued"
    attempts: int = 0
    max_attempts: int = 3
    payload: dict[str, Any] = Field(default_factory=dict)
    last_error: str | None = None
