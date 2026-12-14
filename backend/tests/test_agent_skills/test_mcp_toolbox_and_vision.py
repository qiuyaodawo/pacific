from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from PIL import Image

from app.mcp_server.server import create_mcp_server
from app.mcp_server.tools import PacificToolbox
from app.mcp_server.vision import VisionInspector
from app.providers.llm.demo import DemoModelProvider
from app.skills.registry import SkillRegistry
from tests.test_agent_skills.conftest import InMemoryRetriever, InMemoryTimelineRepo


async def test_pacific_toolbox_all_9_tools_and_vision_caching(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> None:
    repo, ws_id, media_id = populated_repo
    retriever = InMemoryRetriever(repo)
    inspector = VisionInspector(
        repo=repo,
        model_provider=demo_provider,
        frames_dir=tmp_path / "vision_frames",
    )

    async def fake_extract(source_uri: str, timestamp_ms: int, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (320, 180), color=(10, 40, 90)).save(output_path, format="JPEG")
        return output_path

    inspector._extract_frame_ffmpeg = AsyncMock(side_effect=fake_extract)  # type: ignore[method-assign]

    toolbox = PacificToolbox(
        repo=repo,
        retriever=retriever,
        skill_registry=skill_registry,
        vision_inspector=inspector,
    )

    # 1. workspace_list_media
    media_list = await toolbox.workspace_list_media(str(ws_id))
    assert len(media_list) == 1
    assert media_list[0]["title"] == "Gradient Descent Lecture"

    # 2. timeline_get_chapters
    chapters = await toolbox.timeline_get_chapters(str(media_id))
    assert len(chapters) == 2

    # 3. timeline_search
    hits = await toolbox.timeline_search(str(ws_id), "loss")
    assert len(hits) >= 1

    # 4. timeline_read_transcript
    segs = await toolbox.timeline_read_transcript(str(media_id), 0, 15_000)
    assert len(segs) == 1

    # 5. vision_list_keyframes
    kfs = await toolbox.vision_list_keyframes(str(media_id), 0, 10_000)
    assert len(kfs) == 1
    assert kfs[0]["timestamp_ms"] == 5_000

    # 6. vision_inspect_frames (cache miss -> caps max_frames at 6 -> cache hit)
    res1 = await toolbox.vision_inspect_frames(
        str(media_id), 0, 20_000, "What formula is shown?", max_frames=10
    )
    assert res1["cached"] is False
    assert len(res1["frames"]) == 6
    assert "320x180" in res1["observation"]
    assert inspector._extract_frame_ffmpeg.call_count == 6

    res2 = await toolbox.vision_inspect_frames(
        str(media_id), 0, 20_000, "What formula is shown?", max_frames=10
    )
    assert res2["cached"] is True
    assert res2["observation"] == res1["observation"]
    assert inspector._extract_frame_ffmpeg.call_count == 6

    # 7. skill_load
    loaded_skill = await toolbox.skill_load("course-study-notes")
    assert loaded_skill["manifest"]["id"] == "course-study-notes"

    # 8. artifact_write_or_patch
    valid_content = await demo_provider.generate_structured(
        "gradient descent", loaded_skill["output_schema"]
    )
    saved_artifact = await toolbox.artifact_write_or_patch(
        session_id=str(uuid4()),
        skill_id="course-study-notes",
        renderer_type="study_deck",
        content_json=valid_content,
        citations=[],
    )
    assert saved_artifact["version"] == 1

    # 9. claim_verify_deterministic
    verify_res = await toolbox.claim_verify_deterministic(
        str(media_id),
        [
            {
                "media_id": str(media_id),
                "start_ms": 1_000,
                "end_ms": 10_000,
                "source": "transcript",
                "evidence_text": "mean squared error",
                "claim_text": "Gradient descent minimizes MSE.",
            }
        ],
    )
    assert verify_res["passed"] is True
    assert verify_res["verified_claims"] == 1

    # FastMCP server wiring
    mcp = create_mcp_server(toolbox)
    tools = await mcp.list_tools()
    tool_names = {t.name for t in tools}
    assert tool_names == {
        "workspace_list_media",
        "timeline_get_chapters",
        "timeline_search",
        "timeline_read_transcript",
        "vision_list_keyframes",
        "vision_inspect_frames",
        "skill_load",
        "artifact_write_or_patch",
        "claim_verify_deterministic",
    }
