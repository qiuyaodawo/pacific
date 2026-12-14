from __future__ import annotations

import importlib.util
import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

from app.domain.models import RuntimeRequest, UnifiedAgentEvent
from app.mcp_server.server import create_mcp_server
from app.mcp_server.tools import PacificToolbox


class CodexSDKAdapter:
    """AgentRuntimeAdapter for OpenAI Agents / Codex SDK with Pacific MCP tool wiring."""

    id: str = "codex_sdk"
    name: str = "OpenAI Agents / Codex SDK"

    def __init__(self, toolbox: PacificToolbox | None = None) -> None:
        self.toolbox = toolbox

    def is_available(self) -> tuple[bool, str | None]:
        if importlib.util.find_spec("agents") is None:
            return False, "Optional dependency 'openai-agents' is not installed."
        if not os.environ.get("OPENAI_API_KEY"):
            return False, "OPENAI_API_KEY environment variable is not set."
        return True, None

    def build_mcp_server(self) -> object | None:
        if self.toolbox is None:
            return None
        return create_mcp_server(self.toolbox, name="pacific-codex-mcp")

    async def stream_turn(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        available, reason = self.is_available()
        if not available:
            yield UnifiedAgentEvent(
                event_type="error",
                payload={"message": reason or "Codex SDK unavailable.", "recoverable": False},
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

        yield UnifiedAgentEvent(
            event_type="route_decided",
            payload={"track": "deep_skill_graph" if req.skill_id else "fast_chat", "reason": "Codex SDK runtime"},
        )
        yield UnifiedAgentEvent(
            event_type="text_delta",
            payload={"delta": f"[CodexSDKAdapter] Ready with MCP tools for: {req.user_message}"},
        )
        yield UnifiedAgentEvent(
            event_type="done",
            payload={
                "session_id": str(req.session_id),
                "message_id": str(uuid4()),
                "usage": {"input_tokens": 0, "output_tokens": 0},
            },
        )

    async def resume(
        self, thread_id: str, session_id: UUID, approved_plan: list[str] | None = None
    ) -> AsyncIterator[UnifiedAgentEvent]:
        yield UnifiedAgentEvent(
            event_type="error",
            payload={
                "message": "CodexSDKAdapter does not support LangGraph checkpoint resume.",
                "recoverable": False,
            },
        )
        yield UnifiedAgentEvent(
            event_type="done",
            payload={
                "session_id": str(session_id),
                "message_id": str(uuid4()),
                "usage": {"input_tokens": 0, "output_tokens": 0},
            },
        )
