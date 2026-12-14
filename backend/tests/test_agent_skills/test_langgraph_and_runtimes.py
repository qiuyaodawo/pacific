from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from app.domain.models import RuntimeRequest
from app.mcp_server.tools import PacificToolbox
from app.mcp_server.vision import VisionInspector
from app.providers.llm.demo import DemoModelProvider
from app.runtimes.claude_sdk_adapter import ClaudeSDKAdapter
from app.runtimes.codex_sdk_adapter import CodexSDKAdapter
from app.runtimes.langgraph_adapter import LangGraphAdapter
from app.runtimes.vercel_bridge import VercelAIBridgeAdapter
from app.skills.registry import SkillRegistry
from tests.test_agent_skills.conftest import InMemoryRetriever, InMemoryTimelineRepo


def _make_adapter(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> tuple[LangGraphAdapter, UUID, UUID]:
    repo, ws_id, media_id = populated_repo
    retriever = InMemoryRetriever(repo)
    inspector = VisionInspector(
        repo=repo,
        model_provider=demo_provider,
        frames_dir=tmp_path / "vision_frames",
    )
    toolbox = PacificToolbox(
        repo=repo,
        retriever=retriever,
        skill_registry=skill_registry,
        vision_inspector=inspector,
    )
    adapter = LangGraphAdapter(toolbox=toolbox, model_provider=demo_provider)
    return adapter, ws_id, media_id


async def test_langgraph_fast_chat_flow(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> None:
    adapter, ws_id, _ = _make_adapter(populated_repo, skill_registry, demo_provider, tmp_path)
    assert adapter.is_available() == (True, None)

    req = RuntimeRequest(
        session_id=uuid4(),
        workspace_id=ws_id,
        user_message="What does gradient descent minimize?",
    )
    events = [ev async for ev in adapter.stream_turn(req)]
    types = [ev.event_type for ev in events]

    assert types[0] == "route_decided"
    assert events[0].payload["track"] == "fast_chat"
    assert "text_delta" in types
    assert "claim_verified" in types
    assert types[-1] == "done"

    claim_ev = next(ev for ev in events if ev.event_type == "claim_verified")
    assert claim_ev.payload["passed"] is True


async def test_langgraph_deep_skill_graph_and_hitl_resume(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> None:
    adapter, ws_id, _ = _make_adapter(populated_repo, skill_registry, demo_provider, tmp_path)
    session_id = uuid4()

    # 1. Direct deep_skill_graph without HITL pause
    req_direct = RuntimeRequest(
        session_id=session_id,
        workspace_id=ws_id,
        user_message="Create study notes for this lecture",
        skill_id="course-study-notes",
        hitl_confirm=False,
    )
    events = [ev async for ev in adapter.stream_turn(req_direct)]
    types = [ev.event_type for ev in events]
    assert events[0].payload["track"] == "deep_skill_graph"
    assert "artifact_patch" in types
    assert "claim_verified" in types
    assert types[-1] == "done"

    # 2. HITL pause + resume
    req_hitl = RuntimeRequest(
        session_id=session_id,
        workspace_id=ws_id,
        user_message="Create study notes with confirmation",
        skill_id="course-study-notes",
        hitl_confirm=True,
    )
    paused_events = [ev async for ev in adapter.stream_turn(req_hitl)]
    plan_ev = next(
        ev
        for ev in paused_events
        if ev.event_type == "plan_updated" and ev.payload.get("awaiting_confirmation")
    )
    thread_id = plan_ev.payload["thread_id"]
    assert thread_id
    assert any(ev.event_type == "checkpoint_saved" for ev in paused_events)

    resumed_events = [
        ev
        async for ev in adapter.resume(
            thread_id=thread_id,
            session_id=session_id,
            approved_plan=["Approved Step 1", "Approved Step 2"],
        )
    ]
    resumed_types = [ev.event_type for ev in resumed_events]
    assert "artifact_patch" in resumed_types
    assert "claim_verified" in resumed_types
    assert resumed_types[-1] == "done"


async def test_optional_runtime_adapters_probe_cleanly() -> None:
    req = RuntimeRequest(
        session_id=uuid4(),
        workspace_id=uuid4(),
        user_message="hello",
    )
    for adapter in (ClaudeSDKAdapter(), CodexSDKAdapter(), VercelAIBridgeAdapter(bridge_url="")):
        avail, reason = adapter.is_available()
        if not avail:
            assert reason is not None
            events = [ev async for ev in adapter.stream_turn(req)]
            assert events[0].event_type == "error"
            assert events[-1].event_type == "done"
