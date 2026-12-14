from __future__ import annotations

import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx

from app.domain.models import RuntimeRequest, UnifiedAgentEvent
from app.mcp_server.server import create_mcp_server
from app.mcp_server.tools import PacificToolbox


class VercelAIBridgeAdapter:
    """AgentRuntimeAdapter bridging to an external Vercel AI SDK / Next.js endpoint."""

    id: str = "vercel_ai_sdk"
    name: str = "Vercel AI SDK Bridge"

    def __init__(
        self,
        bridge_url: str | None = None,
        toolbox: PacificToolbox | None = None,
    ) -> None:
        self.bridge_url = bridge_url or os.environ.get("PACIFIC_VERCEL_BRIDGE_URL", "")
        self.toolbox = toolbox

    def is_available(self) -> tuple[bool, str | None]:
        if not self.bridge_url:
            return False, "PACIFIC_VERCEL_BRIDGE_URL environment variable is not set."
        return True, None

    def build_mcp_server(self) -> object | None:
        if self.toolbox is None:
            return None
        return create_mcp_server(self.toolbox, name="pacific-vercel-mcp")

    async def stream_turn(self, req: RuntimeRequest) -> AsyncIterator[UnifiedAgentEvent]:
        available, reason = self.is_available()
        if not available:
            yield UnifiedAgentEvent(
                event_type="error",
                payload={"message": reason or "Vercel AI Bridge unavailable.", "recoverable": False},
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
            payload={"track": "fast_chat", "reason": "Vercel AI SDK Bridge"},
        )
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    self.bridge_url,
                    json=req.model_dump(mode="json"),
                )
                resp.raise_for_status()
                data = resp.json()
                yield UnifiedAgentEvent(
                    event_type="text_delta",
                    payload={"delta": str(data.get("text", ""))},
                )
        except httpx.HTTPError as exc:
            yield UnifiedAgentEvent(
                event_type="error",
                payload={"message": f"Vercel AI Bridge request failed: {exc}", "recoverable": True},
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
                "message": "VercelAIBridgeAdapter does not support LangGraph checkpoint resume.",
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
