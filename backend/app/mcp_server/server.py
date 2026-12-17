from __future__ import annotations

from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # pragma: no cover - fallback for mcp<2
    from mcp.server.fastmcp import FastMCP  # type: ignore[no-redef]

from app.mcp_server.tools import PacificToolbox

try:
    from mcp.types import ToolAnnotations
except ImportError:  # pragma: no cover
    ToolAnnotations = None  # type: ignore[assignment,misc]

_READ_ONLY_ANNOTATIONS = (
    ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
    if ToolAnnotations is not None
    else None
)
_WRITE_ARTIFACT_ANNOTATIONS = (
    ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
    if ToolAnnotations is not None
    else None
)


def create_mcp_server(toolbox: PacificToolbox, name: str = "pacific-video-agent") -> FastMCP:
    """Create an MCPServer / FastMCP instance exposing all 9 standard Pacific tools."""
    mcp = FastMCP(name)

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def workspace_list_media(workspace_id: str) -> list[dict[str, Any]]:
        """List media assets in workspace with id, title, duration_ms, ingest_status, and L2 summary."""
        return await toolbox.workspace_list_media(workspace_id)

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def timeline_get_chapters(media_id: str) -> list[dict[str, Any]]:
        """Return L1 semantic chapters for a media asset."""
        return await toolbox.timeline_get_chapters(media_id)

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def timeline_search(
        workspace_id: str,
        query: str,
        media_ids: list[str] | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        top_k: int = 5,
        strategy: str | None = None,
    ) -> list[dict[str, Any]]:
        """Run active RetrieverProvider and return ranked RetrievalHit items."""
        return await toolbox.timeline_search(
            workspace_id=workspace_id,
            query=query,
            media_ids=media_ids,
            start_ms=start_ms,
            end_ms=end_ms,
            top_k=top_k,
            strategy=strategy,
        )

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def timeline_read_transcript(
        media_id: str, start_ms: int, end_ms: int
    ) -> list[dict[str, Any]]:
        """Return L0 TranscriptSegment items overlapping [start_ms, end_ms]."""
        return await toolbox.timeline_read_transcript(media_id, start_ms, end_ms)

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def vision_list_keyframes(
        media_id: str, start_ms: int, end_ms: int
    ) -> list[dict[str, Any]]:
        """Return indexed keyframes in [start_ms, end_ms]."""
        return await toolbox.vision_list_keyframes(media_id, start_ms, end_ms)

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def vision_inspect_frames(
        media_id: str,
        start_ms: int,
        end_ms: int,
        question: str,
        max_frames: int = 4,
    ) -> dict[str, Any]:
        """Inspect up to 6 HD frames in [start_ms, end_ms] via VLM with observation caching."""
        return await toolbox.vision_inspect_frames(
            media_id=media_id,
            start_ms=start_ms,
            end_ms=end_ms,
            question=question,
            max_frames=max_frames,
        )

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def skill_load(skill_id: str) -> dict[str, Any]:
        """Load skill manifest, SKILL.md instructions, and output schema."""
        return await toolbox.skill_load(skill_id)

    @mcp.tool(annotations=_WRITE_ARTIFACT_ANNOTATIONS)
    async def artifact_write_or_patch(
        session_id: str,
        skill_id: str,
        renderer_type: str,
        content_json: dict[str, Any],
        citations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Validate and persist a versioned ArtifactRecord."""
        return await toolbox.artifact_write_or_patch(
            session_id=session_id,
            skill_id=skill_id,
            renderer_type=renderer_type,
            content_json=content_json,
            citations=citations,
        )

    @mcp.tool(annotations=_READ_ONLY_ANNOTATIONS)
    async def claim_verify_deterministic(
        media_id: str, claims: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Verify every claim's media_id, timestamp bounds, and transcript/vision evidence overlap."""
        return await toolbox.claim_verify_deterministic(media_id, claims)

    return mcp
