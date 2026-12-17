from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx

from app.domain.models import RuntimeRequest
from app.mcp_server.tools import PacificToolbox
from app.mcp_server.vision import VisionInspector
from app.providers.llm.demo import DemoModelProvider
from app.runtimes.codex_sdk_adapter import (
    CodexSDKAdapter,
    _EphemeralMCPBridge,
    _ObservedToolbox,
    discover_codex_default_model,
    discover_codex_models,
    parse_codex_jsonl_line,
)
from app.skills.registry import SkillRegistry
from tests.test_agent_skills.conftest import InMemoryRetriever, InMemoryTimelineRepo


def test_parse_codex_jsonl_line_handles_warnings_and_json() -> None:
    assert parse_codex_jsonl_line("") is None
    assert parse_codex_jsonl_line("warning: Untrusted project-local configuration") is None
    assert parse_codex_jsonl_line("{broken json") is None
    parsed = parse_codex_jsonl_line(
        '{"type":"item.completed","item":{"type":"agent_message","text":"ok","phase":"final_answer"}}'
    )
    assert parsed is not None
    assert parsed["type"] == "item.completed"


async def test_codex_adapter_unavailable_without_binary() -> None:
    adapter = CodexSDKAdapter(toolbox=None, codex_bin=None)
    with patch("app.runtimes.codex_sdk_adapter._find_codex_binary", return_value=None):
        avail, reason = adapter.is_available()
        assert avail is False
        assert reason is not None and "codex" in reason.lower()


async def test_codex_ephemeral_mcp_bridge_and_observed_toolbox(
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
    toolbox = PacificToolbox(
        repo=repo,
        retriever=retriever,
        skill_registry=skill_registry,
        vision_inspector=inspector,
    )

    queue: asyncio.Queue = asyncio.Queue()
    citations = []
    visual_obs = []
    observed = _ObservedToolbox(
        inner=toolbox,
        event_queue=queue,
        citations=citations,
        visual_observations=visual_obs,
        default_query="gradient descent",
    )

    async with _EphemeralMCPBridge(observed) as bridge:
        assert bridge.url.startswith("http://127.0.0.1:")
        # Verify the MCP HTTP endpoint is reachable while context is open
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                bridge.url,
                headers={"Accept": "application/json, text/event-stream"},
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "0.1"}}},
            )
            assert resp.status_code == 200

    # Directly verify observed toolbox emits matching tool_call / tool_result and records citations
    hits = await observed.timeline_search(str(ws_id), "gradient descent")
    assert len(hits) >= 1
    assert len(citations) >= 1

    emitted = []
    while not queue.empty():
        emitted.append(queue.get_nowait())
    assert [e.event_type for e in emitted] == ["tool_call", "tool_result"]
    assert emitted[0].payload["call_id"] == emitted[1].payload["call_id"]
    assert media_id is not None


async def test_codex_adapter_stream_turn_with_mocked_subprocess(
    populated_repo: tuple[InMemoryTimelineRepo, UUID, UUID],
    skill_registry: SkillRegistry,
    demo_provider: DemoModelProvider,
    tmp_path: Path,
) -> None:
    repo, ws_id, _ = populated_repo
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

    jsonl_lines = [
        b"warning: harmless banner\n",
        (json.dumps({"type": "thread.started", "thread_id": "t-1"}) + "\n").encode(),
        (
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {"type": "agent_message", "text": "Checking...", "phase": "commentary"},
                }
            )
            + "\n"
        ).encode(),
        (
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "type": "agent_message",
                        "text": "Gradient descent is explained at [00:05].",
                        "phase": "final_answer",
                    },
                }
            )
            + "\n"
        ).encode(),
        (
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "output_tokens": 12}})
            + "\n"
        ).encode(),
    ]

    class _FakeStream:
        def __init__(self, lines: list[bytes]) -> None:
            self._lines = list(lines)

        async def readline(self) -> bytes:
            return self._lines.pop(0) if self._lines else b""

    class _FakeStdin:
        def __init__(self) -> None:
            self.written = b""

        def write(self, data: bytes) -> None:
            self.written += data

        async def drain(self) -> None:
            return None

        def close(self) -> None:
            return None

    fake_stdin = _FakeStdin()
    fake_proc = SimpleNamespace(
        stdin=fake_stdin,
        stdout=_FakeStream(jsonl_lines),
        stderr=_FakeStream([]),
        returncode=0,
        wait=lambda: asyncio.sleep(0, result=0),
        kill=lambda: None,
    )

    captured_cmd: list[str] = []

    async def fake_create_subprocess_exec(*cmd: str, **kwargs: object) -> SimpleNamespace:
        captured_cmd.extend(cmd)
        return fake_proc

    adapter = CodexSDKAdapter(toolbox=toolbox, codex_bin="/usr/bin/codex")
    req = RuntimeRequest(
        session_id=uuid4(),
        workspace_id=ws_id,
        user_message="Where is gradient descent explained?",
        model="gpt-6.3-astra",
    )

    with patch("asyncio.create_subprocess_exec", side_effect=fake_create_subprocess_exec):
        events = [ev async for ev in adapter.stream_turn(req)]

    types = [ev.event_type for ev in events]
    assert types[0] == "route_decided"
    assert events[0].payload["model"] == "gpt-6.3-astra"
    assert types[-1] == "done"
    text_events = [ev.payload["delta"] for ev in events if ev.event_type == "text_delta"]
    # Commentary filtered out; only final_answer emitted
    assert text_events == ["Gradient descent is explained at [00:05]."]
    assert any("mcp_servers.pacific.url=" in arg for arg in captured_cmd)
    assert any("default_tools_approval_mode" in arg for arg in captured_cmd)
    assert "-m" in captured_cmd and "gpt-6.3-astra" in captured_cmd
    assert "Where is gradient descent explained?" in fake_stdin.written.decode("utf-8")


def test_discover_codex_models_and_default_from_home(tmp_path: Path) -> None:
    (tmp_path / "models_cache.json").write_text(
        json.dumps(
            {
                "models": [
                    {"slug": "hidden-m", "display_name": "Hidden", "visibility": "hide", "priority": 1},
                    {"slug": "m-second", "display_name": "Second", "visibility": "list", "priority": 5},
                    {"slug": "m-first", "display_name": "First", "visibility": "list", "priority": 1},
                ]
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "config.toml").write_text(
        'model = "m-first"\n[other]\nmodel = "ignored"\n',
        encoding="utf-8",
    )

    models = discover_codex_models(codex_home=tmp_path)
    assert [m["id"] for m in models] == ["m-first", "m-second"]
    assert [m["name"] for m in models] == ["First", "Second"]
    with patch.dict("os.environ", {"PACIFIC_CODEX_MODEL": ""}):
        assert discover_codex_default_model(codex_home=tmp_path) == "m-first"
