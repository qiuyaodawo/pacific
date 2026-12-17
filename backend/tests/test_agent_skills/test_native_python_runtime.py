from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

from google.genai import types as genai_types

from app.domain.models import (
    RuntimeBudget,
    RuntimeRequest,
    ToolCallRequest,
    ToolSpec,
    ToolTurnResponse,
)
from app.mcp_server.tools import PacificToolbox
from app.mcp_server.vision import VisionInspector
from app.providers.llm.demo import DemoModelProvider
from app.providers.llm.google_genai import GoogleGenAIModelProvider
from app.runtimes.native_python_adapter import NativeRuntimeAdapter
from app.skills.registry import SkillRegistry
from tests.test_agent_skills.conftest import InMemoryRetriever, InMemoryTimelineRepo


def _make_native_adapter(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    provider: Any,
    tmp_path: Path,
) -> tuple[NativeRuntimeAdapter, UUID, UUID]:
    repo, ws_id, media_id = populated_repo
    retriever = InMemoryRetriever(repo)
    inspector = VisionInspector(
        repo=repo,
        model_provider=provider,
        frames_dir=tmp_path / "vision_frames",
    )
    toolbox = PacificToolbox(
        repo=repo,
        retriever=retriever,
        skill_registry=skill_registry,
        vision_inspector=inspector,
    )
    adapter = NativeRuntimeAdapter(toolbox=toolbox, model_provider=provider)
    return adapter, ws_id, media_id


async def test_native_python_fast_chat_autonomous_tool_loop(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> None:
    adapter, ws_id, media_id = _make_native_adapter(
        populated_repo, skill_registry, demo_provider, tmp_path
    )
    assert adapter.id == "native_python"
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
    assert "tool_call" in types
    assert "tool_result" in types
    assert "text_delta" in types
    assert "claim_verified" in types
    assert types[-1] == "done"

    # Every tool_call must have a matching tool_result call_id
    called_ids = [ev.payload["call_id"] for ev in events if ev.event_type == "tool_call"]
    result_ids = [ev.payload["call_id"] for ev in events if ev.event_type == "tool_result"]
    assert called_ids == result_ids

    claim_ev = next(ev for ev in events if ev.event_type == "claim_verified")
    assert claim_ev.payload["passed"] is True
    assert media_id is not None


async def test_native_python_multi_step_tool_calling_and_budget_guard(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    tmp_path: Path,
) -> None:
    class MultiStepProvider(DemoModelProvider):
        def __init__(self) -> None:
            super().__init__()
            self.turns = 0

        async def generate_with_tools(
            self,
            messages: list[dict[str, Any]],
            tools: list[ToolSpec],
            system_prompt: str | None = None,
            temperature: float = 0.2,
        ) -> ToolTurnResponse:
            self.turns += 1
            if not tools:
                return ToolTurnResponse(text="Final synthesized answer [00:05].")
            # Keep requesting tools every turn to test budget termination
            return ToolTurnResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id=f"c-{self.turns}",
                        name="timeline_search",
                        arguments={"query": "gradient descent", "top_k": 2},
                    )
                ]
            )

    provider = MultiStepProvider()
    adapter, ws_id, _ = _make_native_adapter(populated_repo, skill_registry, provider, tmp_path)

    req = RuntimeRequest(
        session_id=uuid4(),
        workspace_id=ws_id,
        user_message="Explain gradient descent",
        budget=RuntimeBudget(max_tool_calls=2),
    )
    events = [ev async for ev in adapter.stream_turn(req)]
    tool_calls = [ev for ev in events if ev.event_type == "tool_call"]
    assert len(tool_calls) == 2  # Strictly respected max_tool_calls budget
    text_ev = next(ev for ev in events if ev.event_type == "text_delta")
    assert "Final synthesized answer" in text_ev.payload["delta"]
    assert events[-1].event_type == "done"


async def test_native_python_deep_skill_schema_repair_and_hitl_resume(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    tmp_path: Path,
) -> None:
    class RepairingDemoProvider(DemoModelProvider):
        def __init__(self) -> None:
            super().__init__()
            self.structured_calls = 0

        async def generate_structured(
            self,
            prompt: str,
            schema: dict[str, Any],
            system_prompt: str | None = None,
        ) -> dict[str, Any]:
            self.structured_calls += 1
            if self.structured_calls == 1:
                # Deliberately return invalid schema on first try to verify self-repair
                return {"broken": True}
            return await super().generate_structured(prompt, schema, system_prompt)

    provider = RepairingDemoProvider()
    adapter, ws_id, _ = _make_native_adapter(populated_repo, skill_registry, provider, tmp_path)
    session_id = uuid4()

    # 1. Direct deep_skill with automatic schema self-repair
    req_direct = RuntimeRequest(
        session_id=session_id,
        workspace_id=ws_id,
        user_message="Create study notes",
        skill_id="course-study-notes",
        hitl_confirm=False,
    )
    events = [ev async for ev in adapter.stream_turn(req_direct)]
    types = [ev.event_type for ev in events]
    assert events[0].payload["track"] == "deep_skill"
    assert "artifact_patch" in types
    assert "claim_verified" in types
    assert types[-1] == "done"
    assert provider.structured_calls == 2  # Initial invalid + 1 self-repair

    # Every tool_call (including artifact_write_or_patch) has a matching tool_result
    called_ids = [ev.payload["call_id"] for ev in events if ev.event_type == "tool_call"]
    result_ids = [ev.payload["call_id"] for ev in events if ev.event_type == "tool_result"]
    assert called_ids == result_ids

    # 2. HITL pause + resume
    req_hitl = RuntimeRequest(
        session_id=session_id,
        workspace_id=ws_id,
        user_message="Create study notes with approval",
        skill_id="course-study-notes",
        hitl_confirm=True,
    )
    paused = [ev async for ev in adapter.stream_turn(req_hitl)]
    plan_ev = next(
        ev
        for ev in paused
        if ev.event_type == "plan_updated" and ev.payload.get("awaiting_confirmation")
    )
    thread_id = plan_ev.payload["thread_id"]
    assert thread_id

    resumed = [
        ev
        async for ev in adapter.resume(
            thread_id=thread_id,
            session_id=session_id,
            approved_plan=["Custom Step 1", "Custom Step 2"],
        )
    ]
    resumed_types = [ev.event_type for ev in resumed]
    assert "artifact_patch" in resumed_types
    assert "claim_verified" in resumed_types
    assert resumed_types[-1] == "done"


async def test_google_genai_generate_with_tools_preserves_provider_meta() -> None:
    provider = GoogleGenAIModelProvider(api_key="test-key", max_retries=1, base_delay=0.01)

    raw_model_content = genai_types.Content(
        role="model",
        parts=[
            genai_types.Part.from_function_call(
                name="timeline_search",
                args={"query": "Raft consensus", "top_k": 3},
            )
        ],
    )
    first_resp = SimpleNamespace(candidates=[SimpleNamespace(content=raw_model_content)], text="")
    second_resp = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=genai_types.Content(
                    role="model",
                    parts=[genai_types.Part.from_text(text="Raft is covered at [05:10].")],
                )
            )
        ],
        text="Raft is covered at [05:10].",
    )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [first_resp, second_resp]
    provider._client = mock_client

    tools = [
        ToolSpec(
            name="timeline_search",
            description="Search timeline",
            parameters={"type": "object", "properties": {"query": {"type": "string"}}},
        )
    ]
    messages: list[dict[str, Any]] = [{"role": "user", "content": "Where is Raft discussed?"}]
    turn1 = await provider.generate_with_tools(messages=messages, tools=tools, system_prompt="sys")
    assert len(turn1.tool_calls) == 1
    assert turn1.tool_calls[0].name == "timeline_search"
    assert turn1.provider_meta is raw_model_content

    # Feed opaque provider_meta + tool response back into turn 2
    messages.append(
        {
            "role": "assistant",
            "text": turn1.text,
            "tool_calls": turn1.tool_calls,
            "provider_meta": turn1.provider_meta,
        }
    )
    messages.append(
        {
            "role": "tool",
            "tool_results": [{"name": "timeline_search", "response": {"hits": [{"start_ms": 310000}]}}],
        }
    )
    turn2 = await provider.generate_with_tools(messages=messages, tools=tools, system_prompt="sys")
    assert turn2.text == "Raft is covered at [05:10]."
    assert turn2.tool_calls == []

    # Verify turn 2 passed raw_model_content verbatim (preserving any thought_signature)
    second_call_kwargs = mock_client.models.generate_content.call_args_list[1].kwargs
    assert second_call_kwargs["contents"][1] is raw_model_content
    assert second_call_kwargs["config"].automatic_function_calling.disable is True
