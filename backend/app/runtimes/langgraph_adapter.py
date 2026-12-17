from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any, TypedDict
from uuid import UUID, uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.core.protocols import ModelProvider
from app.domain.models import ClaimCitation, RuntimeRequest, UnifiedAgentEvent
from app.mcp_server.tools import PacificToolbox
from app.runtimes.verifier import ClaimVerifier

logger = logging.getLogger(__name__)

_VISUAL_CUES = (
    "frame",
    "screen",
    "slide",
    "diagram",
    "code",
    "error",
    "traceback",
    "terminal",
    "chart",
    "ui",
    "look",
    "see",
    "show",
)


def _has_visual_cue(message: str) -> bool:
    lower = message.lower()
    return any(cue in lower for cue in _VISUAL_CUES)


def _format_ms(ms: int) -> str:
    total_sec = max(0, int(ms) // 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _format_hit_context(
    hit: dict[str, Any],
    segs: list[dict[str, Any]],
    max_chars: int = 2500,
    include_media_id: bool = False,
) -> str:
    h_start = int(hit.get("start_ms", 0))
    h_end = int(hit.get("end_ms", h_start))
    header_range = f"[{_format_ms(h_start)}-{_format_ms(h_end)}]"
    if include_media_id:
        header_range = f"[media={hit.get('media_id')} {h_start}-{h_end}ms / {_format_ms(h_start)}-{_format_ms(h_end)}]"
    summary = str(hit.get("snippet") or "").strip()
    lines: list[str] = [f"{header_range} {summary}".strip()]
    used_chars = len(lines[0])
    for seg in segs:
        ts = _format_ms(int(seg.get("start_ms", h_start)))
        content = str(seg.get("content") or "").strip()
        if not content:
            continue
        line = f"  [{ts}] {content}"
        if used_chars + len(line) > max_chars:
            lines.append("  ...")
            break
        lines.append(line)
        used_chars += len(line)
    return "\n".join(lines)


class DeepSkillState(TypedDict, total=False):
    session_id: str
    workspace_id: str
    user_message: str
    skill_id: str
    selected_range: dict[str, Any] | None
    retriever_strategy: str
    hitl_confirm: bool
    thread_id: str
    max_rounds: int
    max_tool_calls: int
    max_vision_frames: int
    round_num: int
    tool_calls_used: int
    skill_data: dict[str, Any]
    plan_steps: list[str]
    hits: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    content_json: dict[str, Any]
    verification_report: dict[str, Any]
    critic_passed: bool
    artifact: dict[str, Any]
    node_events: list[dict[str, Any]]


class LangGraphAdapter:
    """Dual-Track AgentRuntimeAdapter built on LangGraph StateGraph + checkpointer."""

    id: str = "langgraph"
    name: str = "LangGraph Dual-Track Runtime"

    def __init__(
        self,
        toolbox: PacificToolbox,
        model_provider: ModelProvider,
        checkpointer: Any | None = None,
        verifier: ClaimVerifier | None = None,
    ) -> None:
        self.toolbox = toolbox
        self.model_provider = model_provider
        self.checkpointer = checkpointer or MemorySaver()
        self.verifier = verifier or ClaimVerifier()
        self._graph = self._build_deep_skill_graph()

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def _build_deep_skill_graph(self) -> Any:
        builder = StateGraph(DeepSkillState)

        async def load_skill_node(state: DeepSkillState) -> dict[str, Any]:
            call_id = f"call-{uuid4().hex[:8]}"
            skill_data = await self.toolbox.skill_load(state["skill_id"])
            events = [
                {
                    "event_type": "tool_call",
                    "payload": {
                        "call_id": call_id,
                        "tool": "skill_load",
                        "args": {"skill_id": state["skill_id"]},
                    },
                },
                {
                    "event_type": "tool_result",
                    "payload": {
                        "call_id": call_id,
                        "tool": "skill_load",
                        "summary": f"Loaded skill '{state['skill_id']}'",
                    },
                },
            ]
            return {"skill_data": skill_data, "node_events": events}

        async def plan_node(state: DeepSkillState) -> dict[str, Any]:
            manifest = state["skill_data"].get("manifest", {})
            plan_steps = [
                f"List workspace media for scope '{manifest.get('scope', 'single_or_workspace')}'",
                "Search timeline chapters & read L0 transcripts",
                f"Inspect visual frames (vision_mode={manifest.get('vision_mode', 'on_demand')})",
                f"Generate & verify '{manifest.get('artifact_renderer', 'structured_report')}' artifact",
            ]
            if state.get("hitl_confirm"):
                approved = interrupt(
                    {
                        "plan_steps": plan_steps,
                        "thread_id": state["thread_id"],
                    }
                )
                if isinstance(approved, list) and approved:
                    plan_steps = [str(s) for s in approved]

            events = [
                {
                    "event_type": "plan_updated",
                    "payload": {
                        "plan_steps": plan_steps,
                        "awaiting_confirmation": False,
                        "thread_id": state["thread_id"],
                    },
                }
            ]
            return {"plan_steps": plan_steps, "node_events": events}

        async def execute_node(state: DeepSkillState) -> dict[str, Any]:
            round_num = state.get("round_num", 0) + 1
            tool_calls = state.get("tool_calls_used", 0)
            max_calls = state.get("max_tool_calls", 16)
            events: list[dict[str, Any]] = []

            selected = state.get("selected_range")
            media_ids = [selected["media_id"]] if selected else None
            start_ms = selected["start_ms"] if selected else None
            end_ms = selected["end_ms"] if selected else None

            hits: list[dict[str, Any]] = []
            if tool_calls < max_calls:
                cid = f"call-{uuid4().hex[:8]}"
                events.append(
                    {
                        "event_type": "tool_call",
                        "payload": {
                            "call_id": cid,
                            "tool": "timeline_search",
                            "args": {
                                "workspace_id": state["workspace_id"],
                                "query": state["user_message"],
                            },
                        },
                    }
                )
                hits = await self.toolbox.timeline_search(
                    workspace_id=state["workspace_id"],
                    query=state["user_message"],
                    media_ids=media_ids,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    top_k=5,
                    strategy=state.get("retriever_strategy"),
                )
                tool_calls += 1
                events.append(
                    {
                        "event_type": "tool_result",
                        "payload": {
                            "call_id": cid,
                            "tool": "timeline_search",
                            "summary": f"Retrieved {len(hits)} timeline hits",
                        },
                    }
                )

            if not hits and tool_calls < max_calls:
                media_list = await self.toolbox.workspace_list_media(state["workspace_id"])
                for m in media_list[:3]:
                    hits.append(
                        {
                            "media_id": m["id"],
                            "media_title": m["title"],
                            "start_ms": 0,
                            "end_ms": min(m.get("duration_ms", 0), 30000),
                            "title": m["title"],
                            "summary": m.get("summary", ""),
                            "snippet": "",
                        }
                    )

            transcript_snippets: list[str] = []
            citations: list[dict[str, Any]] = []

            for hit in hits[:3]:
                if tool_calls >= max_calls:
                    break
                mid = str(hit["media_id"])
                h_start = int(hit.get("start_ms", 0))
                h_end = int(hit.get("end_ms", h_start))
                segs = await self.toolbox.timeline_read_transcript(mid, h_start, h_end)
                tool_calls += 1
                if segs:
                    first = segs[0]
                    transcript_snippets.append(
                        _format_hit_context(hit, segs, max_chars=2500, include_media_id=True)
                    )
                    citations.append(
                        {
                            "media_id": mid,
                            "start_ms": int(first["start_ms"]),
                            "end_ms": int(segs[-1]["end_ms"]),
                            "source": "transcript",
                            "evidence_text": first["content"],
                            "claim_text": hit.get("title") or state["user_message"][:80],
                        }
                    )

            manifest = state["skill_data"].get("manifest", {})
            vision_mode = manifest.get("vision_mode", "on_demand")
            should_inspect_vision = (
                vision_mode == "high"
                or selected is not None
                or _has_visual_cue(state["user_message"])
            )
            vision_notes: list[str] = []

            if should_inspect_vision and tool_calls < max_calls and (selected or hits):
                target_mid = str(selected["media_id"]) if selected else str(hits[0]["media_id"])
                v_start = int(selected["start_ms"]) if selected else int(hits[0].get("start_ms", 0))
                v_end = int(selected["end_ms"]) if selected else int(hits[0].get("end_ms", v_start))
                vcid = f"call-{uuid4().hex[:8]}"
                events.append(
                    {
                        "event_type": "tool_call",
                        "payload": {
                            "call_id": vcid,
                            "tool": "vision_inspect_frames",
                            "args": {
                                "media_id": target_mid,
                                "start_ms": v_start,
                                "end_ms": v_end,
                                "question": state["user_message"],
                            },
                        },
                    }
                )
                try:
                    vres = await self.toolbox.vision_inspect_frames(
                        media_id=target_mid,
                        start_ms=v_start,
                        end_ms=v_end,
                        question=state["user_message"],
                        max_frames=min(4, state.get("max_vision_frames", 6)),
                    )
                    tool_calls += 1
                    vision_notes.append(vres["observation"])
                    events.append(
                        {
                            "event_type": "frame_inspected",
                            "payload": {
                                "media_id": target_mid,
                                "start_ms": v_start,
                                "end_ms": v_end,
                                "question": state["user_message"],
                                "frames": vres["frames"],
                                "observation": vres["observation"],
                            },
                        }
                    )
                    events.append(
                        {
                            "event_type": "tool_result",
                            "payload": {
                                "call_id": vcid,
                                "tool": "vision_inspect_frames",
                                "summary": f"Inspected {len(vres['frames'])} frames (cached={vres['cached']})",
                            },
                        }
                    )
                except (RuntimeError, ValueError) as exc:
                    events.append(
                        {
                            "event_type": "tool_result",
                            "payload": {
                                "call_id": vcid,
                                "tool": "vision_inspect_frames",
                                "summary": f"Vision skipped: {exc}",
                            },
                        }
                    )

            context_prompt = (
                f"User request: {state['user_message']}\n"
                f"Skill instructions:\n{state['skill_data'].get('instructions', '')}\n\n"
                "Transcript evidence:\n" + ("\n".join(transcript_snippets) or "None") + "\n\n"
                "Visual evidence:\n" + ("\n".join(vision_notes) or "None")
            )
            output_schema = state["skill_data"].get("output_schema", {})
            content_json = await self.model_provider.generate_structured(
                prompt=context_prompt,
                schema=output_schema,
                system_prompt=f"Produce valid JSON matching schema for skill {state['skill_id']}.",
            )

            return {
                "round_num": round_num,
                "tool_calls_used": tool_calls,
                "hits": hits,
                "citations": citations,
                "content_json": content_json,
                "node_events": events,
            }

        async def verify_claims_node(state: DeepSkillState) -> dict[str, Any]:
            parsed_claims = [ClaimCitation.model_validate(c) for c in state.get("citations", [])]
            report = await self.verifier.verify_claims(self.toolbox.repo, parsed_claims)
            report_dict = report.model_dump(mode="json")
            events = [{"event_type": "claim_verified", "payload": report_dict}]
            return {"verification_report": report_dict, "node_events": events}

        async def critic_check_node(state: DeepSkillState) -> dict[str, Any]:
            report = state.get("verification_report", {})
            passed = bool(report.get("passed", True)) and bool(state.get("content_json"))
            return {"critic_passed": passed, "node_events": []}

        def route_after_critic(state: DeepSkillState) -> str:
            if (
                not state.get("critic_passed", True)
                and state.get("round_num", 1) < state.get("max_rounds", 2)
            ):
                return "execute"
            return "emit_artifact"

        async def emit_artifact_node(state: DeepSkillState) -> dict[str, Any]:
            manifest = state["skill_data"].get("manifest", {})
            renderer_type = manifest.get("artifact_renderer", "structured_report")
            cid = f"call-{uuid4().hex[:8]}"
            artifact = await self.toolbox.artifact_write_or_patch(
                session_id=state["session_id"],
                skill_id=state["skill_id"],
                renderer_type=renderer_type,
                content_json=state["content_json"],
                citations=state.get("citations", []),
            )
            events = [
                {
                    "event_type": "tool_call",
                    "payload": {
                        "call_id": cid,
                        "tool": "artifact_write_or_patch",
                        "args": {"skill_id": state["skill_id"], "renderer_type": renderer_type},
                    },
                },
                {
                    "event_type": "tool_result",
                    "payload": {
                        "call_id": cid,
                        "tool": "artifact_write_or_patch",
                        "summary": f"Saved {renderer_type} artifact v{int(artifact.get('version', 1))} ({artifact['id']})",
                    },
                },
                {
                    "event_type": "artifact_patch",
                    "payload": {
                        "artifact_id": str(artifact["id"]),
                        "skill_id": state["skill_id"],
                        "renderer_type": renderer_type,
                        "version": int(artifact.get("version", 1)),
                        "content_json": artifact["content_json"],
                        "citations": artifact.get("citations_json", []),
                    },
                },
                {
                    "event_type": "text_delta",
                    "payload": {
                        "delta": f"Generated {renderer_type} artifact (v{artifact.get('version', 1)}) for '{state['skill_id']}'."
                    },
                },
                {
                    "event_type": "checkpoint_saved",
                    "payload": {"thread_id": state["thread_id"], "stage": "completed"},
                },
            ]
            return {"artifact": artifact, "node_events": events}

        builder.add_node("load_skill", load_skill_node)
        builder.add_node("plan", plan_node)
        builder.add_node("execute", execute_node)
        builder.add_node("verify_claims", verify_claims_node)
        builder.add_node("critic_check", critic_check_node)
        builder.add_node("emit_artifact", emit_artifact_node)

        builder.add_edge(START, "load_skill")
        builder.add_edge("load_skill", "plan")
        builder.add_edge("plan", "execute")
        builder.add_edge("execute", "verify_claims")
        builder.add_edge("verify_claims", "critic_check")
        builder.add_conditional_edges(
            "critic_check",
            route_after_critic,
            {"execute": "execute", "emit_artifact": "emit_artifact"},
        )
        builder.add_edge("emit_artifact", END)

        return builder.compile(checkpointer=self.checkpointer)

    async def _run_fast_chat(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        yield UnifiedAgentEvent(
            event_type="route_decided",
            payload={
                "track": "fast_chat",
                "reason": "Direct grounded Q&A without skill workflow",
            },
        )

        call_id = f"call-{uuid4().hex[:8]}"
        sel = req.selected_range
        yield UnifiedAgentEvent(
            event_type="tool_call",
            payload={
                "call_id": call_id,
                "tool": "timeline_search",
                "args": {"workspace_id": str(req.workspace_id), "query": req.user_message},
            },
        )
        hits = await self.toolbox.timeline_search(
            workspace_id=str(req.workspace_id),
            query=req.user_message,
            media_ids=[str(sel.media_id)] if sel else None,
            start_ms=sel.start_ms if sel else None,
            end_ms=sel.end_ms if sel else None,
            top_k=5,
            strategy=req.retriever_strategy,
        )
        yield UnifiedAgentEvent(
            event_type="tool_result",
            payload={
                "call_id": call_id,
                "tool": "timeline_search",
                "summary": f"Found {len(hits)} relevant timeline segments",
            },
        )

        vision_note = ""
        if (sel is not None or _has_visual_cue(req.user_message)) and (sel is not None or hits):
            target_mid = str(sel.media_id) if sel else str(hits[0]["media_id"])
            v_start = sel.start_ms if sel else int(hits[0].get("start_ms", 0))
            v_end = sel.end_ms if sel else int(hits[0].get("end_ms", v_start))
            vcid = f"call-{uuid4().hex[:8]}"
            yield UnifiedAgentEvent(
                event_type="tool_call",
                payload={
                    "call_id": vcid,
                    "tool": "vision_inspect_frames",
                    "args": {
                        "media_id": target_mid,
                        "start_ms": v_start,
                        "end_ms": v_end,
                        "question": req.user_message,
                    },
                },
            )
            try:
                vres = await self.toolbox.vision_inspect_frames(
                    media_id=target_mid,
                    start_ms=v_start,
                    end_ms=v_end,
                    question=req.user_message,
                    max_frames=min(4, req.budget.max_vision_frames_per_call),
                )
                vision_note = vres["observation"]
                yield UnifiedAgentEvent(
                    event_type="frame_inspected",
                    payload={
                        "media_id": target_mid,
                        "start_ms": v_start,
                        "end_ms": v_end,
                        "question": req.user_message,
                        "frames": vres["frames"],
                        "observation": vision_note,
                    },
                )
                yield UnifiedAgentEvent(
                    event_type="tool_result",
                    payload={
                        "call_id": vcid,
                        "tool": "vision_inspect_frames",
                        "summary": f"Inspected {len(vres['frames'])} frames",
                    },
                )
            except (RuntimeError, ValueError) as exc:
                yield UnifiedAgentEvent(
                    event_type="tool_result",
                    payload={
                        "call_id": vcid,
                        "tool": "vision_inspect_frames",
                        "summary": f"Vision skipped: {exc}",
                    },
                )

        citations: list[ClaimCitation] = []
        snippets: list[str] = []
        for hit in hits[:4]:
            mid = str(hit["media_id"])
            h_start = int(hit.get("start_ms", 0))
            h_end = int(hit.get("end_ms", h_start))
            segs = await self.toolbox.timeline_read_transcript(mid, h_start, h_end)
            if segs:
                snippets.append(_format_hit_context(hit, segs, max_chars=2500))
                citations.append(
                    ClaimCitation(
                        media_id=UUID(mid),
                        start_ms=int(segs[0]["start_ms"]),
                        end_ms=int(segs[-1]["end_ms"]),
                        source="transcript",
                        evidence_text=segs[0]["content"],
                        claim_text=hit.get("title") or req.user_message[:80],
                    )
                )

        prompt = (
            f"Question: {req.user_message}\n\n"
            f"Grounded transcript segments (with timestamps):\n"
            f"{chr(10).join(snippets) or 'None'}\n\n"
            f"Visual context: {vision_note or 'None'}"
        )
        answer = await self.model_provider.generate_text(
            prompt=prompt,
            system_prompt=(
                "Answer concisely in the same language as the user's question using only the "
                "grounded video evidence above. Always cite exact timestamps in [mm:ss] or [hh:mm:ss] format."
            ),
        )
        yield UnifiedAgentEvent(event_type="text_delta", payload={"delta": answer})

        report = await self.verifier.verify_claims(self.toolbox.repo, citations)
        yield UnifiedAgentEvent(
            event_type="claim_verified",
            payload=report.model_dump(mode="json"),
        )
        yield UnifiedAgentEvent(
            event_type="done",
            payload={
                "session_id": str(req.session_id),
                "message_id": str(uuid4()),
                "usage": {"input_tokens": len(prompt) // 4, "output_tokens": len(answer) // 4},
            },
        )

    async def _stream_graph_run(
        self,
        graph_input: Any,
        thread_id: str,
        session_id: UUID,
    ) -> AsyncIterator[UnifiedAgentEvent]:
        config = {"configurable": {"thread_id": thread_id}}
        async for update in self._graph.astream(graph_input, config=config, stream_mode="updates"):
            if not isinstance(update, dict):
                continue
            for node_name, node_out in update.items():
                if node_name == "__interrupt__":
                    continue
                if isinstance(node_out, dict):
                    for ev in node_out.get("node_events", []):
                        yield UnifiedAgentEvent(
                            event_type=ev["event_type"],
                            payload=ev["payload"],
                        )

        snapshot = await self._graph.aget_state(config)
        if snapshot.next:
            interrupts = getattr(snapshot, "tasks", ()) or ()
            plan_steps: list[str] = []
            for task in interrupts:
                for intr in getattr(task, "interrupts", ()) or ():
                    val = getattr(intr, "value", {}) or {}
                    if isinstance(val, dict) and "plan_steps" in val:
                        plan_steps = list(val["plan_steps"])
            yield UnifiedAgentEvent(
                event_type="plan_updated",
                payload={
                    "plan_steps": plan_steps,
                    "awaiting_confirmation": True,
                    "thread_id": thread_id,
                },
            )
            yield UnifiedAgentEvent(
                event_type="checkpoint_saved",
                payload={"thread_id": thread_id, "stage": "plan_confirmation"},
            )

        yield UnifiedAgentEvent(
            event_type="done",
            payload={
                "session_id": str(session_id),
                "message_id": str(uuid4()),
                "usage": {"input_tokens": 0, "output_tokens": 0},
            },
        )

    async def stream_turn(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        if not req.skill_id:
            async for ev in self._run_fast_chat(req):
                yield ev
            return

        yield UnifiedAgentEvent(
            event_type="route_decided",
            payload={
                "track": "deep_skill_graph",
                "reason": f"Executing declarative skill '{req.skill_id}'",
            },
        )
        thread_id = f"thread-{req.session_id}-{uuid4().hex[:8]}"
        initial_state: DeepSkillState = {
            "session_id": str(req.session_id),
            "workspace_id": str(req.workspace_id),
            "user_message": req.user_message,
            "skill_id": req.skill_id,
            "selected_range": (
                {
                    "media_id": str(req.selected_range.media_id),
                    "start_ms": req.selected_range.start_ms,
                    "end_ms": req.selected_range.end_ms,
                }
                if req.selected_range
                else None
            ),
            "retriever_strategy": req.retriever_strategy,
            "hitl_confirm": req.hitl_confirm,
            "thread_id": thread_id,
            "max_rounds": min(req.budget.max_rounds, 2),
            "max_tool_calls": req.budget.max_tool_calls,
            "max_vision_frames": req.budget.max_vision_frames_per_call,
            "round_num": 0,
            "tool_calls_used": 0,
        }
        async for ev in self._stream_graph_run(initial_state, thread_id, req.session_id):
            yield ev

    async def resume(
        self, thread_id: str, session_id: UUID, approved_plan: list[str] | None = None
    ) -> AsyncIterator[UnifiedAgentEvent]:
        async for ev in self._stream_graph_run(
            Command(resume=approved_plan or []), thread_id, session_id
        ):
            yield ev
