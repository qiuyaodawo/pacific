from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import socket
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import uvicorn

from app.domain.models import (
    ClaimCitation,
    RuntimeRequest,
    UnifiedAgentEvent,
    VisualObservation,
)
from app.mcp_server.server import create_mcp_server
from app.mcp_server.tools import PacificToolbox
from app.runtimes.verifier import ClaimVerifier

logger = logging.getLogger(__name__)


def _format_ms(ms: int) -> str:
    total_sec = max(0, int(ms) // 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _find_codex_binary() -> str | None:
    if sys.platform == "win32":
        for name in ("codex.exe", "codex.cmd", "codex"):
            found = shutil.which(name)
            if found and not found.lower().endswith(".ps1"):
                return found
    return shutil.which("codex")


def _build_codex_command(codex_bin: str, args: list[str]) -> list[str]:
    if sys.platform == "win32" and codex_bin.lower().endswith((".cmd", ".bat")):
        # Resolve npm's codex.js shim directly to avoid cmd.exe quote mangling and orphan child processes
        shim_dir = os.path.dirname(codex_bin)
        codex_js = os.path.join(shim_dir, "node_modules", "@openai", "codex", "bin", "codex.js")
        node_bin = shutil.which("node.exe") or shutil.which("node")
        if node_bin and os.path.isfile(codex_js):
            return [node_bin, codex_js, *args]
        return ["cmd.exe", "/c", codex_bin, *args]
    return [codex_bin, *args]


def _codex_home_dir() -> Path:
    env_home = os.environ.get("CODEX_HOME", "").strip()
    if env_home:
        return Path(env_home)
    return Path.home() / ".codex"


def discover_codex_models(codex_home: Path | None = None) -> list[dict[str, str]]:
    """Read visible models from Codex CLI's local models_cache.json sorted by priority."""
    home = codex_home or _codex_home_dir()
    cache_path = home / "models_cache.json"
    if not cache_path.is_file():
        return []
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    models_raw = raw.get("models")
    if not isinstance(models_raw, list):
        return []

    visible = [
        m
        for m in models_raw
        if isinstance(m, dict) and m.get("visibility") == "list" and m.get("slug")
    ]
    visible.sort(key=lambda m: int(m.get("priority", 999)))

    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in visible:
        slug = str(m["slug"]).strip()
        if not slug or slug in seen:
            continue
        seen.add(slug)
        result.append(
            {
                "id": slug,
                "name": str(m.get("display_name") or slug).strip(),
                "description": str(m.get("description") or "").strip(),
            }
        )
    return result


def discover_codex_default_model(codex_home: Path | None = None) -> str | None:
    """Read top-level `model = "..."` from ~/.codex/config.toml if present."""
    env_model = os.environ.get("PACIFIC_CODEX_MODEL", "").strip()
    if env_model:
        return env_model
    home = codex_home or _codex_home_dir()
    cfg_path = home / "config.toml"
    if not cfg_path.is_file():
        return None
    try:
        for line in cfg_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("["):
                # Stop at first section header — only inspect top-level default model
                break
            match = re.match(r'^model\s*=\s*["\']([^"\']+)["\']', stripped)
            if match:
                return match.group(1).strip()
    except OSError:
        return None
    return None


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _ObservedToolbox:
    """Transparent proxy over PacificToolbox that streams live UI events when Codex invokes MCP tools."""

    def __init__(
        self,
        inner: PacificToolbox,
        event_queue: asyncio.Queue[UnifiedAgentEvent | None],
        citations: list[ClaimCitation],
        visual_observations: list[VisualObservation],
        default_query: str,
    ) -> None:
        self._inner = inner
        self._queue = event_queue
        self._citations = citations
        self._visual_observations = visual_observations
        self._default_query = default_query

    @property
    def repo(self) -> Any:
        return self._inner.repo

    @property
    def skill_registry(self) -> Any:
        return self._inner.skill_registry

    async def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        await self._queue.put(UnifiedAgentEvent(event_type=event_type, payload=payload))  # type: ignore[arg-type]

    async def workspace_list_media(self, workspace_id: str) -> list[dict[str, Any]]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {"call_id": cid, "tool": "workspace_list_media", "args": {"workspace_id": workspace_id}},
        )
        res = await self._inner.workspace_list_media(workspace_id)
        await self._emit(
            "tool_result",
            {"call_id": cid, "tool": "workspace_list_media", "summary": f"Listed {len(res)} media assets"},
        )
        return res

    async def timeline_get_chapters(self, media_id: str) -> list[dict[str, Any]]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {"call_id": cid, "tool": "timeline_get_chapters", "args": {"media_id": media_id}},
        )
        res = await self._inner.timeline_get_chapters(media_id)
        await self._emit(
            "tool_result",
            {"call_id": cid, "tool": "timeline_get_chapters", "summary": f"Loaded {len(res)} chapters"},
        )
        return res

    async def timeline_search(
        self,
        workspace_id: str,
        query: str,
        media_ids: list[str] | None = None,
        start_ms: int | None = None,
        end_ms: int | None = None,
        top_k: int = 5,
        strategy: str | None = None,
    ) -> list[dict[str, Any]]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {
                "call_id": cid,
                "tool": "timeline_search",
                "args": {"workspace_id": workspace_id, "query": query, "top_k": top_k},
            },
        )
        hits = await self._inner.timeline_search(
            workspace_id=workspace_id,
            query=query,
            media_ids=media_ids,
            start_ms=start_ms,
            end_ms=end_ms,
            top_k=top_k,
            strategy=strategy,
        )
        for h in hits[:4]:
            try:
                mid_uuid = UUID(str(h["media_id"]))
                hs = int(h.get("start_ms") or 0)
                he = int(h.get("end_ms") or hs)
                segs = await self._inner.repo.get_transcript_range(mid_uuid, hs, he)
                if segs:
                    self._citations.append(
                        ClaimCitation(
                            media_id=mid_uuid,
                            start_ms=segs[0].start_ms,
                            end_ms=segs[-1].end_ms,
                            source="transcript",
                            evidence_text=segs[0].content,
                            claim_text=query[:80],
                        )
                    )
            except ValueError:
                pass
        await self._emit(
            "tool_result",
            {
                "call_id": cid,
                "tool": "timeline_search",
                "summary": f"Found {len(hits)} relevant timeline segments",
            },
        )
        return hits

    async def timeline_read_transcript(
        self, media_id: str, start_ms: int, end_ms: int
    ) -> list[dict[str, Any]]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {
                "call_id": cid,
                "tool": "timeline_read_transcript",
                "args": {"media_id": media_id, "start_ms": start_ms, "end_ms": end_ms},
            },
        )
        segs = await self._inner.timeline_read_transcript(media_id, start_ms, end_ms)
        if segs:
            try:
                self._citations.append(
                    ClaimCitation(
                        media_id=UUID(media_id),
                        start_ms=int(segs[0]["start_ms"]),
                        end_ms=int(segs[-1]["end_ms"]),
                        source="transcript",
                        evidence_text=str(segs[0]["content"]),
                        claim_text=self._default_query[:80],
                    )
                )
            except ValueError:
                pass
        await self._emit(
            "tool_result",
            {
                "call_id": cid,
                "tool": "timeline_read_transcript",
                "summary": f"Read {len(segs)} transcript segments ({_format_ms(start_ms)}-{_format_ms(end_ms)})",
            },
        )
        return segs

    async def vision_list_keyframes(
        self, media_id: str, start_ms: int, end_ms: int
    ) -> list[dict[str, Any]]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {
                "call_id": cid,
                "tool": "vision_list_keyframes",
                "args": {"media_id": media_id, "start_ms": start_ms, "end_ms": end_ms},
            },
        )
        res = await self._inner.vision_list_keyframes(media_id, start_ms, end_ms)
        await self._emit(
            "tool_result",
            {"call_id": cid, "tool": "vision_list_keyframes", "summary": f"Found {len(res)} keyframes"},
        )
        return res

    async def vision_inspect_frames(
        self,
        media_id: str,
        start_ms: int,
        end_ms: int,
        question: str,
        max_frames: int = 4,
    ) -> dict[str, Any]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {
                "call_id": cid,
                "tool": "vision_inspect_frames",
                "args": {
                    "media_id": media_id,
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "question": question,
                    "max_frames": max_frames,
                },
            },
        )
        try:
            vres = await self._inner.vision_inspect_frames(
                media_id=media_id,
                start_ms=start_ms,
                end_ms=end_ms,
                question=question,
                max_frames=max_frames,
            )
        except Exception as exc:
            await self._emit(
                "tool_result",
                {"call_id": cid, "tool": "vision_inspect_frames", "summary": f"Vision failed: {exc}"},
            )
            raise

        obs_text = str(vres.get("observation") or "")
        frames = list(vres.get("frames") or [])
        await self._emit(
            "frame_inspected",
            {
                "media_id": media_id,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "question": question,
                "frames": frames,
                "observation": obs_text,
            },
        )
        try:
            mid_uuid = UUID(media_id)
            self._visual_observations.append(
                VisualObservation(
                    media_id=mid_uuid,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    question_hash=question[:64],
                    observation_text=obs_text,
                    frame_paths=[str(f.get("url", "")) for f in frames],
                )
            )
            self._citations.append(
                ClaimCitation(
                    media_id=mid_uuid,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    source="vision",
                    evidence_text=obs_text[:300],
                    claim_text=question[:80],
                )
            )
        except ValueError:
            pass

        await self._emit(
            "tool_result",
            {
                "call_id": cid,
                "tool": "vision_inspect_frames",
                "summary": f"Inspected {len(frames)} frames",
            },
        )
        return vres

    async def skill_load(self, skill_id: str) -> dict[str, Any]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {"call_id": cid, "tool": "skill_load", "args": {"skill_id": skill_id}},
        )
        res = await self._inner.skill_load(skill_id)
        await self._emit(
            "tool_result",
            {"call_id": cid, "tool": "skill_load", "summary": f"Loaded skill '{skill_id}'"},
        )
        return res

    async def artifact_write_or_patch(
        self,
        session_id: str,
        skill_id: str,
        renderer_type: str,
        content_json: dict[str, Any],
        citations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        cid = f"call-{uuid4().hex[:8]}"
        await self._emit(
            "tool_call",
            {
                "call_id": cid,
                "tool": "artifact_write_or_patch",
                "args": {"skill_id": skill_id, "renderer_type": renderer_type},
            },
        )
        artifact = await self._inner.artifact_write_or_patch(
            session_id=session_id,
            skill_id=skill_id,
            renderer_type=renderer_type,
            content_json=content_json,
            citations=citations,
        )
        await self._emit(
            "tool_result",
            {
                "call_id": cid,
                "tool": "artifact_write_or_patch",
                "summary": f"Saved {renderer_type} artifact v{int(artifact.get('version', 1))} ({artifact['id']})",
            },
        )
        await self._emit(
            "artifact_patch",
            {
                "artifact_id": str(artifact["id"]),
                "skill_id": skill_id,
                "renderer_type": renderer_type,
                "version": int(artifact.get("version", 1)),
                "content_json": artifact["content_json"],
                "citations": artifact.get("citations_json", []),
            },
        )
        return artifact

    async def claim_verify_deterministic(
        self, media_id: str, claims: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return await self._inner.claim_verify_deterministic(media_id, claims)


class _EphemeralMCPBridge:
    """Runs an in-process localhost Streamable HTTP MCP server for one Codex CLI turn."""

    def __init__(self, toolbox: Any) -> None:
        self._toolbox = toolbox
        self._port = _pick_free_port()
        self._server: uvicorn.Server | None = None
        self._task: asyncio.Task[None] | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._port}/mcp"

    async def __aenter__(self) -> _EphemeralMCPBridge:
        mcp = create_mcp_server(self._toolbox, name="pacific")
        app = mcp.streamable_http_app(
            streamable_http_path="/mcp",
            stateless_http=True,
            host="127.0.0.1",
        )
        config = uvicorn.Config(
            app=app,
            host="127.0.0.1",
            port=self._port,
            log_level="error",
            access_log=False,
        )
        self._server = uvicorn.Server(config)
        # Never install signal handlers inside an already-running FastAPI event loop
        self._server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        self._task = asyncio.create_task(self._server.serve())
        for _ in range(100):
            if self._server.started:
                return self
            if self._task.done():
                exc = self._task.exception()
                raise RuntimeError(f"Ephemeral Pacific MCP server failed to start: {exc}")
            await asyncio.sleep(0.03)
        raise RuntimeError("Timed out waiting for ephemeral Pacific MCP server to start.")

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=3.0)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
            except Exception:
                pass


def parse_codex_jsonl_line(line: str) -> dict[str, Any] | None:
    """Parse a single JSONL line from `codex exec --json`, ignoring non-JSON warnings."""
    stripped = line.strip()
    if not stripped or not stripped.startswith("{"):
        return None
    try:
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _build_codex_prompt(req: RuntimeRequest) -> str:
    sel = req.selected_range
    range_block = ""
    if sel is not None:
        range_block = (
            f"- Selected video segment: media_id={sel.media_id}, "
            f"start_ms={sel.start_ms} ({_format_ms(sel.start_ms)}), "
            f"end_ms={sel.end_ms} ({_format_ms(sel.end_ms)})\n"
        )

    if req.skill_id:
        return (
            "You are Pacific, a grounded video research assistant running via Codex with the `pacific` MCP server.\n"
            f"- workspace_id: {req.workspace_id}\n"
            f"- session_id: {req.session_id}\n"
            f"- retriever_strategy: {req.retriever_strategy}\n"
            f"- skill_id: {req.skill_id}\n"
            f"{range_block}\n"
            "Instructions:\n"
            "1. Use ONLY the `pacific` MCP tools (do NOT run shell commands or inspect local files).\n"
            f"2. Call `skill_load(skill_id=\"{req.skill_id}\")` first to read its instructions and output schema.\n"
            "3. Call `workspace_list_media`, `timeline_search`, `timeline_read_transcript`, and (when helpful or when vision_mode is high) `vision_inspect_frames` to gather grounded evidence.\n"
            "4. Call `artifact_write_or_patch` with the schema-compliant JSON artifact and grounded citations.\n"
            "5. Respond concisely in the user's language summarizing the generated artifact with exact `[mm:ss]` / `[hh:mm:ss]` timestamps.\n\n"
            f"User request:\n{req.user_message}"
        )

    return (
        "You are Pacific, a grounded video research assistant running via Codex with the `pacific` MCP server.\n"
        f"- workspace_id: {req.workspace_id}\n"
        f"- session_id: {req.session_id}\n"
        f"- retriever_strategy: {req.retriever_strategy}\n"
        f"{range_block}\n"
        "Instructions:\n"
        "1. Use ONLY the `pacific` MCP tools (do NOT run shell commands or inspect local files).\n"
        "2. Start by calling `timeline_search` (and `workspace_list_media` / `timeline_get_chapters` if needed), then call `timeline_read_transcript` on relevant segment(s) to read exact verbatim quotes.\n"
        "3. Call `vision_inspect_frames` when the user asks about slides, code, UI, diagrams, or visual details on screen.\n"
        "4. Answer concisely in the same language as the user's question, grounded strictly in tool evidence, and cite exact timestamps in `[mm:ss]` or `[hh:mm:ss]` format.\n\n"
        f"User question:\n{req.user_message}"
    )


class CodexSDKAdapter:
    """AgentRuntimeAdapter powered by local OpenAI Codex CLI (`codex exec --json`)
    using your ChatGPT Plus/Pro OAuth login (or OPENAI_API_KEY), wired live to Pacific's MCP tools."""

    id: str = "codex_sdk"
    name: str = "Codex CLI (ChatGPT / OpenAI)"

    def __init__(
        self,
        toolbox: PacificToolbox | None = None,
        verifier: ClaimVerifier | None = None,
        model: str | None = None,
        codex_bin: str | None = None,
        timeout_sec: float = 180.0,
    ) -> None:
        self.toolbox = toolbox
        self.verifier = verifier or ClaimVerifier()
        self.model = model or os.environ.get("PACIFIC_CODEX_MODEL", "").strip() or None
        self._codex_bin_override = codex_bin
        self.timeout_sec = timeout_sec

    def _resolve_codex_bin(self) -> str | None:
        if self._codex_bin_override:
            return self._codex_bin_override
        return _find_codex_binary()

    def is_available(self) -> tuple[bool, str | None]:
        codex_bin = self._resolve_codex_bin()
        if not codex_bin:
            return (
                False,
                "Codex CLI ('codex') is not installed. Run: npm i -g @openai/codex && codex login",
            )
        if self.toolbox is None:
            return False, "PacificToolbox is not wired into CodexSDKAdapter."
        return True, None

    def build_mcp_server(self) -> object | None:
        if self.toolbox is None:
            return None
        return create_mcp_server(self.toolbox, name="pacific-codex-mcp")

    def list_models(self) -> list[dict[str, str]]:
        return discover_codex_models()

    def default_model(self) -> str | None:
        return self.model or discover_codex_default_model()

    async def stream_turn(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        available, reason = self.is_available()
        if not available:
            yield UnifiedAgentEvent(
                event_type="error",
                payload={"message": reason or "Codex CLI unavailable.", "recoverable": False},
            )
            yield UnifiedAgentEvent(
                event_type="done",
                payload={
                    "session_id": str(req.session_id),
                    "message_id": str(uuid4()),
                    "usage": {"input_tokens": 0, "output_tokens": 0},
                },
            )
            return

        codex_bin = self._resolve_codex_bin()
        assert codex_bin is not None
        assert self.toolbox is not None

        chosen_model = (req.model or "").strip() or self.model or None

        track = "deep_skill" if req.skill_id else "fast_chat"
        yield UnifiedAgentEvent(
            event_type="route_decided",
            payload={
                "track": track,
                "skill_id": req.skill_id,
                "model": chosen_model,
                "reason": (
                    f"Codex CLI ({chosen_model}) with Pacific MCP tools"
                    if chosen_model
                    else "Codex CLI runtime with Pacific MCP tools"
                ),
            },
        )

        event_queue: asyncio.Queue[UnifiedAgentEvent | None] = asyncio.Queue()
        citations: list[ClaimCitation] = []
        visual_observations: list[VisualObservation] = []
        observed_toolbox = _ObservedToolbox(
            inner=self.toolbox,
            event_queue=event_queue,
            citations=citations,
            visual_observations=visual_observations,
            default_query=req.user_message,
        )

        usage: dict[str, int] = {"input_tokens": 0, "output_tokens": 0}
        emitted_text = False
        prompt_text = _build_codex_prompt(req)

        async with _EphemeralMCPBridge(observed_toolbox) as bridge:
            cli_args = [
                "exec",
                "--json",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--ignore-user-config",
                "-c",
                'approval_policy="never"',
                "-c",
                f'mcp_servers.pacific.url="{bridge.url}"',
                "-c",
                'mcp_servers.pacific.default_tools_approval_mode="approve"',
            ]
            if chosen_model:
                cli_args.extend(["-m", chosen_model])
            cli_args.append("-")

            cmd = _build_codex_command(codex_bin, cli_args)
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            assert proc.stdin is not None
            assert proc.stdout is not None
            assert proc.stderr is not None

            proc.stdin.write(prompt_text.encode("utf-8"))
            await proc.stdin.drain()
            proc.stdin.close()

            stderr_lines: list[str] = []

            async def _drain_stderr() -> None:
                while True:
                    raw = await proc.stderr.readline()  # type: ignore[union-attr]
                    if not raw:
                        break
                    stderr_lines.append(raw.decode("utf-8", errors="replace").rstrip())

            async def _read_codex_stdout() -> None:
                nonlocal emitted_text
                try:
                    while True:
                        raw = await proc.stdout.readline()  # type: ignore[union-attr]
                        if not raw:
                            break
                        evt = parse_codex_jsonl_line(raw.decode("utf-8", errors="replace"))
                        if evt is None:
                            continue
                        etype = evt.get("type")
                        if etype == "item.completed":
                            item = evt.get("item") or {}
                            if item.get("type") == "agent_message":
                                phase = str(item.get("phase") or "")
                                text = str(item.get("text") or "").strip()
                                if text and phase != "commentary":
                                    prefix = "\n\n" if emitted_text else ""
                                    emitted_text = True
                                    await event_queue.put(
                                        UnifiedAgentEvent(
                                            event_type="text_delta",
                                            payload={"delta": f"{prefix}{text}"},
                                        )
                                    )
                        elif etype == "turn.completed":
                            raw_usage = evt.get("usage") or {}
                            usage["input_tokens"] = int(raw_usage.get("input_tokens") or 0)
                            usage["output_tokens"] = int(raw_usage.get("output_tokens") or 0)
                        elif etype in ("error", "turn.failed"):
                            err_msg = str(
                                evt.get("message")
                                or (evt.get("error") or {}).get("message")
                                or "Codex CLI turn failed."
                            )
                            await event_queue.put(
                                UnifiedAgentEvent(
                                    event_type="error",
                                    payload={"message": err_msg, "recoverable": True},
                                )
                            )
                finally:
                    await proc.wait()
                    if proc.returncode and proc.returncode != 0 and not emitted_text:
                        tail = "\n".join(stderr_lines[-8:]).strip()
                        await event_queue.put(
                            UnifiedAgentEvent(
                                event_type="error",
                                payload={
                                    "message": (
                                        f"Codex CLI exited with code {proc.returncode}. "
                                        f"{tail or 'Ensure you are logged in with `codex login`.'}"
                                    ),
                                    "recoverable": True,
                                },
                            )
                        )
                    await event_queue.put(None)

            stderr_task = asyncio.create_task(_drain_stderr())
            stdout_task = asyncio.create_task(_read_codex_stdout())

            try:
                while True:
                    ev = await asyncio.wait_for(event_queue.get(), timeout=self.timeout_sec)
                    if ev is None:
                        break
                    yield ev
            except asyncio.TimeoutError:
                proc.kill()
                yield UnifiedAgentEvent(
                    event_type="error",
                    payload={
                        "message": f"Codex CLI timed out after {int(self.timeout_sec)}s.",
                        "recoverable": True,
                    },
                )
            finally:
                if proc.returncode is None:
                    proc.kill()
                await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)

        # Deterministic claim verification over all transcript & vision citations collected via MCP
        dedup_citations: list[ClaimCitation] = []
        seen_keys: set[tuple[UUID, int, int, str]] = set()
        for c in citations:
            key = (c.media_id, c.start_ms, c.end_ms, c.source)
            if key not in seen_keys:
                seen_keys.add(key)
                dedup_citations.append(c)

        if dedup_citations:
            report = await self.verifier.verify_claims(
                self.toolbox.repo,
                dedup_citations,
                visual_observations=visual_observations,
            )
            yield UnifiedAgentEvent(
                event_type="claim_verified",
                payload=report.model_dump(mode="json"),
            )

        yield UnifiedAgentEvent(
            event_type="done",
            payload={
                "session_id": str(req.session_id),
                "message_id": str(uuid4()),
                "usage": usage,
            },
        )

    async def resume(
        self, thread_id: str, session_id: UUID, approved_plan: list[str] | None = None
    ) -> AsyncIterator[UnifiedAgentEvent]:
        yield UnifiedAgentEvent(
            event_type="error",
            payload={
                "message": "CodexSDKAdapter runs autonomously via Codex CLI and does not require HITL checkpoint resume.",
                "recoverable": False,
            },
        )
        yield UnifiedAgentEvent(
            event_type="done",
            payload={"session_id": str(session_id), "message_id": str(uuid4())},
        )
