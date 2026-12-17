from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from PIL import Image

from app.domain.models import ToolCallRequest, ToolSpec, ToolTurnResponse


def _trigram_hash_vector(text: str, dim: int = 768) -> list[float]:
    vec = [0.0] * dim
    cleaned = re.sub(r"\s+", " ", text.lower().strip())
    if not cleaned:
        return vec

    padded = f" {cleaned} "
    tokens: list[str] = []
    if len(padded) >= 3:
        tokens.extend(padded[i : i + 3] for i in range(len(padded) - 2))
    tokens.extend(re.findall(r"[a-z0-9_]+", cleaned))

    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, "little")
        idx = h % dim
        sign = 1.0 if ((h >> 63) & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0.0:
        vec = [v / norm for v in vec]
    return vec


class DemoModelProvider:
    """Deterministic offline ModelProvider for tests, CI, and demo mode."""

    id: str = "demo"

    def __init__(self, embedding_dim: int = 768) -> None:
        self.embedding_dim = embedding_dim

    async def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> str:
        snippet = " ".join(prompt.strip().split())[:220]
        if system_prompt:
            return f"[Demo grounded response] Based on the provided context: {snippet}"
        return f"[Demo grounded response] {snippet}"

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> ToolTurnResponse:
        """Deterministic two-step tool calling for offline tests and demo mode."""
        tool_names = {t.name for t in tools}
        has_tool_results = any(m.get("role") == "tool" for m in messages)
        first_user = next(
            (str(m.get("content") or m.get("text") or "") for m in messages if m.get("role") == "user"),
            "",
        )

        if not has_tool_results and "timeline_search" in tool_names:
            return ToolTurnResponse(
                tool_calls=[
                    ToolCallRequest(
                        call_id=f"call-{uuid4().hex[:8]}",
                        name="timeline_search",
                        arguments={"query": first_user[:160], "top_k": 5},
                    )
                ]
            )

        # Collect grounded snippets from tool results for a concise deterministic answer
        evidence_snippets: list[str] = []
        for m in messages:
            if m.get("role") != "tool":
                continue
            for tr in m.get("tool_results") or []:
                resp = tr.get("response")
                if isinstance(resp, dict):
                    hits = resp.get("hits")
                    if isinstance(hits, list):
                        for h in hits[:2]:
                            if isinstance(h, dict) and h.get("snippet"):
                                evidence_snippets.append(str(h["snippet"])[:140])
                    obs = resp.get("observation")
                    if obs:
                        evidence_snippets.append(str(obs)[:140])

        summary = " | ".join(evidence_snippets) if evidence_snippets else first_user[:160]
        return ToolTurnResponse(text=f"[Demo grounded response] Based on the video evidence: {summary}")

    async def generate_structured(
        self,
        prompt: str,
        schema: dict[str, Any],
        system_prompt: str | None = None,
    ) -> dict[str, Any]:
        snippet = " ".join(prompt.strip().split())[:120] or "Pacific video analysis"
        result = self._build_from_schema(schema, snippet, depth=0)
        if isinstance(result, dict):
            return result
        return {"summary": snippet}

    def _build_from_schema(
        self,
        schema: dict[str, Any],
        context_hint: str,
        depth: int = 0,
    ) -> Any:
        if "enum" in schema and schema["enum"]:
            return schema["enum"][0]

        schema_type = schema.get("type")
        if isinstance(schema_type, list):
            schema_type = next((t for t in schema_type if t != "null"), schema_type[0])

        if schema_type == "object" or "properties" in schema:
            props = schema.get("properties", {})
            out: dict[str, Any] = {}
            for key, prop_schema in props.items():
                if depth > 4:
                    continue
                out[key] = self._build_from_schema(prop_schema, f"{key}: {context_hint}", depth + 1)
            return out

        if schema_type == "array":
            item_schema = schema.get("items", {"type": "string"})
            min_items = max(1, int(schema.get("minItems", 1)))
            return [
                self._build_from_schema(item_schema, context_hint, depth + 1)
                for _ in range(min(min_items, 2))
            ]

        if schema_type == "integer":
            minimum = int(schema.get("minimum", 0))
            return max(minimum, 1)

        if schema_type == "number":
            minimum = float(schema.get("minimum", 0.0))
            return max(minimum, 0.85)

        if schema_type == "boolean":
            return True

        return f"Grounded {context_hint[:80]}"

    async def inspect_images(
        self,
        image_paths: list[Path],
        question: str,
        timestamps_ms: list[int] | None = None,
    ) -> str:
        descriptions: list[str] = []
        for idx, path in enumerate(image_paths):
            ts_str = (
                f"{timestamps_ms[idx]}ms"
                if timestamps_ms and idx < len(timestamps_ms)
                else f"frame#{idx}"
            )
            if path.exists():
                with Image.open(path) as img:
                    width, height = img.size
                    fmt = img.format or "JPEG"
                descriptions.append(f"{ts_str} ({fmt} {width}x{height})")
            else:
                descriptions.append(f"{ts_str} (missing file: {path.name})")
        joined = ", ".join(descriptions) if descriptions else "no frames"
        return f"Inspected {len(image_paths)} frames [{joined}] for question: {question}"

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [_trigram_hash_vector(t, self.embedding_dim) for t in texts]
