from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from app.core.protocols import ModelProvider
from app.domain.models import (
    ClaimCitation,
    RuntimeRequest,
    ToolSpec,
    UnifiedAgentEvent,
    VisualObservation,
)
from app.mcp_server.tools import PacificToolbox
from app.runtimes.verifier import ClaimVerifier

logger = logging.getLogger(__name__)

_VISUAL_CUES = (
    "slide",
    "screen",
    "diagram",
    "chart",
    "graph",
    "code",
    "terminal",
    "error",
    "traceback",
    "equation",
    "formula",
    "ui",
    "button",
    "frame",
    "ppt",
    "板书",
    "画面",
    "截图",
    "代码",
    "图表",
    "公式",
    "报错",
    "终端",
)


def _has_visual_cue(text: str) -> bool:
    lowered = text.lower()
    return any(cue in lowered for cue in _VISUAL_CUES)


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
        header_range = (
            f"[media={hit.get('media_id')} {h_start}-{h_end}ms / "
            f"{_format_ms(h_start)}-{_format_ms(h_end)}]"
        )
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


def _build_research_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="workspace_list_media",
            description=(
                "List all videos/media assets in the current workspace with their media_id, title, "
                "duration_ms, and ingest_status."
            ),
            parameters={
                "type": "object",
                "properties": {},
            },
        ),
        ToolSpec(
            name="timeline_get_chapters",
            description=(
                "List all semantic topic chapters (start_ms, end_ms, title, summary, keywords) "
                "for a given media_id."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "media_id": {"type": "string", "description": "UUID of the target media asset"},
                },
                "required": ["media_id"],
            },
        ),
        ToolSpec(
            name="timeline_search",
            description=(
                "Search across workspace video chapters and transcripts using hybrid semantic + keyword "
                "retrieval. Returns ranked timeline segments with media_id, start_ms, end_ms, and snippet."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Natural language search query"},
                    "media_id": {
                        "type": "string",
                        "description": "Optional single media_id to restrict search",
                    },
                    "start_ms": {"type": "integer", "description": "Optional range start in ms"},
                    "end_ms": {"type": "integer", "description": "Optional range end in ms"},
                    "top_k": {"type": "integer", "description": "Number of hits to return (1-8)"},
                },
                "required": ["query"],
            },
        ),
        ToolSpec(
            name="timeline_read_transcript",
            description=(
                "Read exact verbatim timestamped transcript lines for a media_id within [start_ms, end_ms]. "
                "Use this after timeline_search or timeline_get_chapters to inspect exact spoken quotes."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "media_id": {"type": "string", "description": "UUID of the target media asset"},
                    "start_ms": {"type": "integer", "description": "Start timestamp in milliseconds"},
                    "end_ms": {"type": "integer", "description": "End timestamp in milliseconds"},
                },
                "required": ["media_id", "start_ms", "end_ms"],
            },
        ),
        ToolSpec(
            name="vision_inspect_frames",
            description=(
                "Extract and visually inspect video frames in [start_ms, end_ms] using a VLM. "
                "Call this when the user asks about slides, diagrams, code, terminal errors, UI, or on-screen text."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "media_id": {"type": "string", "description": "UUID of the target media asset"},
                    "start_ms": {"type": "integer", "description": "Start timestamp in milliseconds"},
                    "end_ms": {"type": "integer", "description": "End timestamp in milliseconds"},
                    "question": {
                        "type": "string",
                        "description": "Specific visual question about what appears on screen",
                    },
                    "max_frames": {
                        "type": "integer",
                        "description": "Maximum frames to inspect (1-4)",
                    },
                },
                "required": ["media_id", "start_ms", "end_ms", "question"],
            },
        ),
    ]


@dataclass
class _PausedSkillRun:
    thread_id: str
    req: RuntimeRequest
    skill_data: dict[str, Any]
    plan_steps: list[str] = field(default_factory=list)
    max_rounds: int = 2
    max_tool_calls: int = 8
    max_vision_frames: int = 4


class NativeRuntimeAdapter:
    """Zero-framework, provider-agnostic pure Python AgentRuntimeAdapter.

    - fast_chat: bounded autonomous Function Calling (ReAct) loop over PacificToolbox
      using ModelProvider.generate_with_tools, followed by deterministic ClaimVerifier.
    - deep_skill: explicit pure-Python async pipeline (load_skill -> plan -> [HITL pause] ->
      execute/verify/critic loop with schema self-repair -> emit_artifact).
    """

    id: str = "native_python"
    name: str = "Native Python Runtime"

    def __init__(
        self,
        toolbox: PacificToolbox,
        model_provider: ModelProvider,
        verifier: ClaimVerifier | None = None,
        max_chat_steps: int = 6,
    ) -> None:
        self.toolbox = toolbox
        self.model_provider = model_provider
        self.verifier = verifier or ClaimVerifier()
        self.max_chat_steps = max(2, max_chat_steps)
        self._checkpoints: dict[str, _PausedSkillRun] = {}

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    async def _execute_research_tool(
        self,
        name: str,
        args: dict[str, Any],
        req: RuntimeRequest,
        citations: list[ClaimCitation],
        visual_observations: list[VisualObservation],
    ) -> tuple[dict[str, Any], str, list[UnifiedAgentEvent]]:
        """Execute one toolbox call and return (response_dict, human_summary, extra_events)."""
        extra_events: list[UnifiedAgentEvent] = []

        if name == "workspace_list_media":
            media_list = await self.toolbox.workspace_list_media(str(req.workspace_id))
            compact = [
                {
                    "media_id": str(m.get("id")),
                    "title": m.get("title"),
                    "duration_ms": m.get("duration_ms"),
                    "duration": _format_ms(int(m.get("duration_ms") or 0)),
                    "ingest_status": m.get("ingest_status"),
                }
                for m in media_list
            ]
            return {"media": compact}, f"Listed {len(compact)} media assets", extra_events

        if name == "timeline_get_chapters":
            media_id = str(args.get("media_id") or "")
            if not media_id:
                return {"error": "media_id is required"}, "Missing media_id", extra_events
            chapters = await self.toolbox.timeline_get_chapters(media_id)
            compact = [
                {
                    "start_ms": c.get("start_ms"),
                    "end_ms": c.get("end_ms"),
                    "range": f"{_format_ms(int(c.get('start_ms') or 0))}-{_format_ms(int(c.get('end_ms') or 0))}",
                    "title": c.get("title"),
                    "summary": c.get("summary"),
                    "keywords": c.get("keywords", []),
                }
                for c in chapters
            ]
            return {"chapters": compact}, f"Loaded {len(compact)} semantic chapters", extra_events

        if name == "timeline_search":
            query = str(args.get("query") or req.user_message)
            sel = req.selected_range
            media_id_arg = args.get("media_id")
            media_ids = (
                [str(media_id_arg)]
                if media_id_arg
                else ([str(sel.media_id)] if sel is not None else None)
            )
            start_ms = (
                int(args["start_ms"])
                if args.get("start_ms") is not None
                else (sel.start_ms if sel is not None else None)
            )
            end_ms = (
                int(args["end_ms"])
                if args.get("end_ms") is not None
                else (sel.end_ms if sel is not None else None)
            )
            top_k = max(1, min(8, int(args.get("top_k") or 5)))
            hits = await self.toolbox.timeline_search(
                workspace_id=str(req.workspace_id),
                query=query,
                media_ids=media_ids,
                start_ms=start_ms,
                end_ms=end_ms,
                top_k=top_k,
                strategy=req.retriever_strategy,
            )
            compact = []
            for h in hits:
                hs = int(h.get("start_ms") or 0)
                he = int(h.get("end_ms") or hs)
                compact.append(
                    {
                        "media_id": str(h.get("media_id")),
                        "start_ms": hs,
                        "end_ms": he,
                        "range": f"{_format_ms(hs)}-{_format_ms(he)}",
                        "score": round(float(h.get("score") or 0.0), 4),
                        "snippet": str(h.get("snippet") or "")[:360],
                    }
                )
                try:
                    mid_uuid = UUID(str(h["media_id"]))
                    segs = await self.toolbox.repo.get_transcript_range(mid_uuid, hs, he)
                    if segs:
                        citations.append(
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
            return (
                {"hits": compact},
                f"Found {len(compact)} relevant timeline segments",
                extra_events,
            )

        if name == "timeline_read_transcript":
            media_id = str(args.get("media_id") or "")
            start_ms = int(args.get("start_ms") or 0)
            end_ms = int(args.get("end_ms") or start_ms + 60_000)
            if not media_id:
                return {"error": "media_id is required"}, "Missing media_id", extra_events
            segs = await self.toolbox.timeline_read_transcript(media_id, start_ms, end_ms)
            lines: list[str] = []
            used = 0
            for seg in segs:
                line = f"[{_format_ms(int(seg['start_ms']))}] {seg['content']}"
                if used + len(line) > 3500:
                    lines.append("...")
                    break
                lines.append(line)
                used += len(line)
            if segs:
                try:
                    citations.append(
                        ClaimCitation(
                            media_id=UUID(media_id),
                            start_ms=int(segs[0]["start_ms"]),
                            end_ms=int(segs[-1]["end_ms"]),
                            source="transcript",
                            evidence_text=str(segs[0]["content"]),
                            claim_text=req.user_message[:80],
                        )
                    )
                except ValueError:
                    pass
            return (
                {
                    "media_id": media_id,
                    "range": f"{_format_ms(start_ms)}-{_format_ms(end_ms)}",
                    "segment_count": len(segs),
                    "transcript": "\n".join(lines),
                },
                f"Read {len(segs)} transcript segments ({_format_ms(start_ms)}-{_format_ms(end_ms)})",
                extra_events,
            )

        if name == "vision_inspect_frames":
            media_id = str(args.get("media_id") or "")
            start_ms = int(args.get("start_ms") or 0)
            end_ms = int(args.get("end_ms") or start_ms)
            question = str(args.get("question") or req.user_message)
            max_frames = max(
                1,
                min(
                    int(args.get("max_frames") or 4),
                    req.budget.max_vision_frames_per_call,
                ),
            )
            if not media_id:
                return {"error": "media_id is required"}, "Missing media_id", extra_events
            try:
                vres = await self.toolbox.vision_inspect_frames(
                    media_id=media_id,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    question=question,
                    max_frames=max_frames,
                )
            except (RuntimeError, ValueError) as exc:
                return {"error": str(exc)}, f"Vision skipped: {exc}", extra_events

            extra_events.append(
                UnifiedAgentEvent(
                    event_type="frame_inspected",
                    payload={
                        "media_id": media_id,
                        "start_ms": start_ms,
                        "end_ms": end_ms,
                        "question": question,
                        "frames": vres["frames"],
                        "observation": vres["observation"],
                    },
                )
            )
            try:
                mid_uuid = UUID(media_id)
                obs_text = str(vres["observation"])
                visual_observations.append(
                    VisualObservation(
                        media_id=mid_uuid,
                        start_ms=start_ms,
                        end_ms=end_ms,
                        question_hash=question[:64],
                        observation_text=obs_text,
                        frame_paths=[str(f.get("url", "")) for f in vres.get("frames", [])],
                    )
                )
                citations.append(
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
            return (
                {
                    "media_id": media_id,
                    "range": f"{_format_ms(start_ms)}-{_format_ms(end_ms)}",
                    "frames_count": len(vres["frames"]),
                    "observation": vres["observation"],
                },
                f"Inspected {len(vres['frames'])} frames",
                extra_events,
            )

        return {"error": f"Unknown tool '{name}'"}, f"Unknown tool '{name}'", extra_events

    async def _run_fast_chat_fallback(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        """Deterministic fallback when a custom ModelProvider does not implement generate_with_tools."""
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
            f"{chr(10).join(snippets) or 'None'}"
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

    async def _run_fast_chat(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        yield UnifiedAgentEvent(
            event_type="route_decided",
            payload={
                "track": "fast_chat",
                "reason": "Native Python autonomous tool-calling Q&A",
            },
        )

        if not hasattr(self.model_provider, "generate_with_tools"):
            async for ev in self._run_fast_chat_fallback(req):
                yield ev
            return

        tools = _build_research_tools()
        sel = req.selected_range
        range_hint = ""
        if sel is not None:
            range_hint = (
                f"\nUser pinned video segment: media_id={sel.media_id}, "
                f"start_ms={sel.start_ms} ({_format_ms(sel.start_ms)}), "
                f"end_ms={sel.end_ms} ({_format_ms(sel.end_ms)}). "
                "Inspect this exact segment first (read its transcript and inspect frames if helpful)."
            )

        system_prompt = (
            "You are Pacific, a grounded video research assistant.\n"
            "Use the provided tools to locate relevant segments, read verbatim transcripts, and "
            "inspect frames on demand when visual details (slides, code, charts, errors, UI) matter.\n"
            "Rules:\n"
            "1. Always ground claims in retrieved tool outputs; never fabricate timestamps or quotes.\n"
            "2. After timeline_search locates relevant chapters/ranges, call timeline_read_transcript "
            "on the most relevant range(s) to get exact spoken details and timestamps.\n"
            "3. Answer concisely in the same language as the user's question, citing exact timestamps "
            "in [mm:ss] or [hh:mm:ss] format."
        )

        messages: list[dict[str, Any]] = [
            {"role": "user", "content": f"{req.user_message}{range_hint}".strip()}
        ]
        citations: list[ClaimCitation] = []
        visual_observations: list[VisualObservation] = []
        tool_calls_used = 0
        max_tool_calls = max(1, req.budget.max_tool_calls)
        final_answer = ""

        for _step in range(self.max_chat_steps):
            available_tools = tools if tool_calls_used < max_tool_calls else []
            try:
                turn = await self.model_provider.generate_with_tools(
                    messages=messages,
                    tools=available_tools,
                    system_prompt=system_prompt,
                    temperature=0.2,
                )
            except NotImplementedError:
                async for ev in self._run_fast_chat_fallback(req):
                    yield ev
                return

            if not turn.tool_calls:
                final_answer = turn.text
                break

            executed_calls = []
            tool_result_records: list[dict[str, Any]] = []
            for tc in turn.tool_calls:
                if tool_calls_used >= max_tool_calls:
                    break
                tool_calls_used += 1
                executed_calls.append(tc)
                yield UnifiedAgentEvent(
                    event_type="tool_call",
                    payload={
                        "call_id": tc.call_id,
                        "tool": tc.name,
                        "args": tc.arguments,
                    },
                )
                response_dict, summary, extra_events = await self._execute_research_tool(
                    name=tc.name,
                    args=tc.arguments,
                    req=req,
                    citations=citations,
                    visual_observations=visual_observations,
                )
                for extra in extra_events:
                    yield extra
                yield UnifiedAgentEvent(
                    event_type="tool_result",
                    payload={
                        "call_id": tc.call_id,
                        "tool": tc.name,
                        "summary": summary,
                    },
                )
                tool_result_records.append(
                    {
                        "call_id": tc.call_id,
                        "name": tc.name,
                        "response": response_dict,
                    }
                )

            messages.append(
                {
                    "role": "assistant",
                    "text": turn.text,
                    "tool_calls": executed_calls,
                    "provider_meta": turn.provider_meta,
                }
            )
            messages.append({"role": "tool", "tool_results": tool_result_records})

        # If model exhausted max_steps without a final text turn, synthesize from collected tool outputs
        if not final_answer.strip():
            summary_turn = await self.model_provider.generate_with_tools(
                messages=messages
                + [
                    {
                        "role": "user",
                        "content": (
                            "Tool budget reached. Now provide the final concise answer grounded "
                            "in the evidence above, citing exact timestamps in [mm:ss] or [hh:mm:ss]."
                        ),
                    }
                ],
                tools=[],
                system_prompt=system_prompt,
                temperature=0.2,
            )
            final_answer = summary_turn.text

        yield UnifiedAgentEvent(event_type="text_delta", payload={"delta": final_answer})

        # Deduplicate citations by (media_id, start_ms, end_ms, source)
        dedup_citations: list[ClaimCitation] = []
        seen_keys: set[tuple[UUID, int, int, str]] = set()
        for c in citations:
            key = (c.media_id, c.start_ms, c.end_ms, c.source)
            if key not in seen_keys:
                seen_keys.add(key)
                dedup_citations.append(c)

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
                "usage": {
                    "input_tokens": sum(len(str(m)) for m in messages) // 4,
                    "output_tokens": len(final_answer) // 4,
                },
            },
        )

    async def _execute_skill_stages(
        self,
        run: _PausedSkillRun,
    ) -> AsyncIterator[UnifiedAgentEvent]:
        req = run.req
        skill_id = req.skill_id or ""
        manifest = run.skill_data.get("manifest", {})
        output_schema = run.skill_data.get("output_schema", {})
        instructions = run.skill_data.get("instructions", "")
        renderer_type = str(manifest.get("artifact_renderer", "structured_report"))
        vision_mode = str(manifest.get("vision_mode", "on_demand"))

        sel = req.selected_range
        tool_calls = 0
        hits: list[dict[str, Any]] = []
        transcript_snippets: list[str] = []
        vision_notes: list[str] = []
        visual_observations: list[VisualObservation] = []
        citations: list[dict[str, Any]] = []

        # Step 1: Retrieve relevant segments
        search_cid = f"call-{uuid4().hex[:8]}"
        yield UnifiedAgentEvent(
            event_type="tool_call",
            payload={
                "call_id": search_cid,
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
        tool_calls += 1
        yield UnifiedAgentEvent(
            event_type="tool_result",
            payload={
                "call_id": search_cid,
                "tool": "timeline_search",
                "summary": f"Retrieved {len(hits)} timeline hits",
            },
        )

        # Read rich timestamped transcripts for top hits
        for hit in hits[:4]:
            if tool_calls >= run.max_tool_calls:
                break
            mid = str(hit["media_id"])
            h_start = int(hit.get("start_ms", 0))
            h_end = int(hit.get("end_ms", h_start))
            segs = await self.toolbox.timeline_read_transcript(mid, h_start, h_end)
            tool_calls += 1
            if segs:
                transcript_snippets.append(
                    _format_hit_context(hit, segs, max_chars=2500, include_media_id=True)
                )
                citations.append(
                    {
                        "media_id": mid,
                        "start_ms": int(segs[0]["start_ms"]),
                        "end_ms": int(segs[-1]["end_ms"]),
                        "source": "transcript",
                        "evidence_text": segs[0]["content"],
                        "claim_text": hit.get("title") or req.user_message[:80],
                    }
                )

        # On-demand or high-vision frame inspection
        should_inspect = (
            vision_mode == "high" or sel is not None or _has_visual_cue(req.user_message)
        )
        if should_inspect and tool_calls < run.max_tool_calls and (sel is not None or hits):
            target_mid = str(sel.media_id) if sel else str(hits[0]["media_id"])
            v_start = sel.start_ms if sel else int(hits[0].get("start_ms", 0))
            v_end = sel.end_ms if sel else int(hits[0].get("end_ms", v_start))
            vision_question = (
                f"Describe the key visual information shown on screen (slides, code, terminal, "
                f"diagrams, or actions) relevant to: {req.user_message}"
            )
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
                        "question": vision_question,
                    },
                },
            )
            tool_calls += 1
            try:
                vres = await self.toolbox.vision_inspect_frames(
                    media_id=target_mid,
                    start_ms=v_start,
                    end_ms=v_end,
                    question=vision_question,
                    max_frames=run.max_vision_frames,
                )
                vision_notes.append(vres["observation"])
                visual_observations.append(
                    VisualObservation(
                        media_id=UUID(target_mid),
                        start_ms=v_start,
                        end_ms=v_end,
                        question_hash=vision_question[:64],
                        observation_text=str(vres["observation"]),
                        frame_paths=[str(f.get("url", "")) for f in vres.get("frames", [])],
                    )
                )
                citations.append(
                    {
                        "media_id": target_mid,
                        "start_ms": v_start,
                        "end_ms": v_end,
                        "source": "vision",
                        "evidence_text": vres["observation"][:240],
                        "claim_text": "Visual frame observation",
                    }
                )
                yield UnifiedAgentEvent(
                    event_type="frame_inspected",
                    payload={
                        "media_id": target_mid,
                        "start_ms": v_start,
                        "end_ms": v_end,
                        "question": vision_question,
                        "frames": vres["frames"],
                        "observation": vres["observation"],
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

        # Step 2: Execute -> Schema Validate -> Deterministic Claim Verify -> Critic Loop
        content_json: dict[str, Any] = {}
        critic_feedback = ""

        for round_num in range(1, run.max_rounds + 1):
            prompt = (
                f"Skill: {skill_id}\n"
                f"Plan: {json.dumps(run.plan_steps, ensure_ascii=False)}\n"
                f"User Request: {req.user_message}\n"
                f"Round: {round_num}\n"
                f"Transcript Evidence:\n"
                f"{chr(10).join(transcript_snippets) if transcript_snippets else 'None'}\n\n"
                f"Visual Evidence:\n"
                f"{chr(10).join(vision_notes) if vision_notes else 'None'}\n"
                f"{critic_feedback}"
            )
            content_json = await self.model_provider.generate_structured(
                prompt=prompt,
                schema=output_schema,
                system_prompt=instructions or f"Follow skill {skill_id} and output valid JSON.",
            )

            # One-shot schema self-repair if the model drifted from output_schema
            try:
                valid, schema_errors = self.toolbox.skill_registry.validate_artifact(
                    skill_id, content_json
                )
            except KeyError:
                valid, schema_errors = True, []

            if not valid:
                repair_prompt = (
                    f"{prompt}\n\n"
                    f"Previous JSON failed schema validation with errors: {schema_errors}.\n"
                    f"Return corrected JSON strictly conforming to the required schema."
                )
                content_json = await self.model_provider.generate_structured(
                    prompt=repair_prompt,
                    schema=output_schema,
                    system_prompt=instructions or f"Fix JSON schema errors for skill {skill_id}.",
                )

            claim_models = [ClaimCitation.model_validate(c) for c in citations]
            report = await self.verifier.verify_claims(
                self.toolbox.repo,
                claim_models,
                visual_observations=visual_observations,
            )
            yield UnifiedAgentEvent(
                event_type="claim_verified",
                payload=report.model_dump(mode="json"),
            )
            if report.passed or round_num >= run.max_rounds:
                break
            critic_feedback = (
                f"\nPrevious verification found issues: {report.issues}. "
                "Tighten citations to strictly verified timestamps."
            )

        # Step 3: Emit Artifact
        artifact_cid = f"call-{uuid4().hex[:8]}"
        artifact = await self.toolbox.artifact_write_or_patch(
            session_id=str(req.session_id),
            skill_id=skill_id,
            renderer_type=renderer_type,
            content_json=content_json,
            citations=citations,
        )
        yield UnifiedAgentEvent(
            event_type="tool_call",
            payload={
                "call_id": artifact_cid,
                "tool": "artifact_write_or_patch",
                "args": {"skill_id": skill_id, "renderer_type": renderer_type},
            },
        )
        yield UnifiedAgentEvent(
            event_type="tool_result",
            payload={
                "call_id": artifact_cid,
                "tool": "artifact_write_or_patch",
                "summary": f"Saved {renderer_type} artifact v{int(artifact.get('version', 1))} ({artifact['id']})",
            },
        )
        yield UnifiedAgentEvent(
            event_type="artifact_patch",
            payload={
                "artifact_id": str(artifact["id"]),
                "skill_id": skill_id,
                "renderer_type": renderer_type,
                "version": int(artifact.get("version", 1)),
                "content_json": artifact["content_json"],
                "citations": artifact.get("citations_json", []),
            },
        )
        yield UnifiedAgentEvent(
            event_type="text_delta",
            payload={
                "delta": f"Generated {renderer_type} artifact (v{artifact.get('version', 1)}) for '{skill_id}'."
            },
        )
        yield UnifiedAgentEvent(
            event_type="checkpoint_saved",
            payload={"thread_id": run.thread_id, "stage": "completed"},
        )
        yield UnifiedAgentEvent(
            event_type="done",
            payload={
                "session_id": str(req.session_id),
                "message_id": str(uuid4()),
                "thread_id": run.thread_id,
            },
        )

    async def _run_deep_skill(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        skill_id = req.skill_id or ""
        thread_id = f"pacific-{req.session_id}-{uuid4().hex[:8]}"
        yield UnifiedAgentEvent(
            event_type="route_decided",
            payload={
                "track": "deep_skill",
                "skill_id": skill_id,
                "reason": f"Native Python deep skill execution for '{skill_id}'",
            },
        )

        load_cid = f"call-{uuid4().hex[:8]}"
        yield UnifiedAgentEvent(
            event_type="tool_call",
            payload={
                "call_id": load_cid,
                "tool": "skill_load",
                "args": {"skill_id": skill_id},
            },
        )
        skill_data = await self.toolbox.skill_load(skill_id)
        yield UnifiedAgentEvent(
            event_type="tool_result",
            payload={
                "call_id": load_cid,
                "tool": "skill_load",
                "summary": f"Loaded skill '{skill_id}'",
            },
        )

        manifest = skill_data.get("manifest", {})
        budget = manifest.get("budget", {})
        max_rounds = min(req.budget.max_rounds, int(budget.get("max_rounds", 2)))
        max_tool_calls = min(req.budget.max_tool_calls, int(budget.get("max_tool_calls", 8)))
        max_vision_frames = min(
            req.budget.max_vision_frames_per_call,
            int(budget.get("max_vision_frames_per_call", 4)),
        )
        plan_steps = [
            f"Search relevant evidence in workspace for: {req.user_message[:80]}",
            f"Read transcript segments and inspect frames (vision_mode={manifest.get('vision_mode', 'on_demand')})",
            f"Generate schema-validated {manifest.get('artifact_renderer', 'structured_report')} artifact",
            "Run deterministic claim verification and critic review",
        ]

        run = _PausedSkillRun(
            thread_id=thread_id,
            req=req,
            skill_data=skill_data,
            plan_steps=plan_steps,
            max_rounds=max_rounds,
            max_tool_calls=max_tool_calls,
            max_vision_frames=max_vision_frames,
        )

        if req.hitl_confirm:
            self._checkpoints[thread_id] = run
            yield UnifiedAgentEvent(
                event_type="plan_updated",
                payload={
                    "thread_id": thread_id,
                    "steps": plan_steps,
                    "awaiting_confirmation": True,
                },
            )
            yield UnifiedAgentEvent(
                event_type="checkpoint_saved",
                payload={"thread_id": thread_id, "stage": "plan_awaiting_confirmation"},
            )
            yield UnifiedAgentEvent(
                event_type="done",
                payload={
                    "session_id": str(req.session_id),
                    "message_id": str(uuid4()),
                    "thread_id": thread_id,
                },
            )
            return

        yield UnifiedAgentEvent(
            event_type="plan_updated",
            payload={
                "thread_id": thread_id,
                "steps": plan_steps,
                "awaiting_confirmation": False,
            },
        )
        async for ev in self._execute_skill_stages(run):
            yield ev

    async def stream_turn(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        if not req.skill_id:
            async for ev in self._run_fast_chat(req):
                yield ev
            return
        async for ev in self._run_deep_skill(req):
            yield ev

    async def resume(
        self,
        thread_id: str,
        session_id: UUID,
        approved_plan: list[str] | None = None,
    ) -> AsyncIterator[UnifiedAgentEvent]:
        run = self._checkpoints.pop(thread_id, None)
        if run is None:
            yield UnifiedAgentEvent(
                event_type="error",
                payload={"message": f"No paused checkpoint found for thread_id='{thread_id}'."},
            )
            yield UnifiedAgentEvent(
                event_type="done",
                payload={"session_id": str(session_id), "message_id": str(uuid4())},
            )
            return

        if approved_plan:
            run.plan_steps = list(approved_plan)

        yield UnifiedAgentEvent(
            event_type="plan_updated",
            payload={
                "thread_id": thread_id,
                "steps": run.plan_steps,
                "awaiting_confirmation": False,
            },
        )
        async for ev in self._execute_skill_stages(run):
            yield ev
