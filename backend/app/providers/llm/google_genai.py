from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar
from uuid import uuid4

from google import genai
from google.genai import errors, types

from app.core.config import get_settings
from app.domain.models import ToolCallRequest, ToolSpec, ToolTurnResponse

logger = logging.getLogger(__name__)
T = TypeVar("T")

_MIME_BY_EXT: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, count=1)
        text = re.sub(r"\s*```$", "", text, count=1)
    return text.strip()


class GoogleGenAIModelProvider:
    """ModelProvider backed by google-genai SDK (gemini-4-hydrogen & gemini-embedding-2)."""

    id: str = "google_genai"

    def __init__(
        self,
        api_key: str | None = None,
        llm_model: str | None = None,
        vlm_model: str | None = None,
        embedding_model: str | None = None,
        embedding_dim: int | None = None,
        max_retries: int = 3,
        base_delay: float = 1.0,
        embed_batch_size: int = 50,
    ) -> None:
        settings = get_settings()
        resolved_key = api_key if api_key is not None else (
            settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")
        )
        self._api_key = resolved_key
        self.llm_model = llm_model or settings.pacific_llm_model
        self.vlm_model = vlm_model or settings.pacific_vlm_model
        self.embedding_model = embedding_model or settings.pacific_embedding_model
        self.embedding_dim = embedding_dim or settings.pacific_embedding_dim
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.embed_batch_size = max(1, embed_batch_size)
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if self._client is None:
            if not self._api_key:
                raise RuntimeError(
                    "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY or use DemoModelProvider."
                )
            self._client = genai.Client(
                api_key=self._api_key,
                http_options={"api_version": "v1beta"},
            )
        return self._client

    async def _call_with_retry(self, fn: Callable[[], T]) -> T:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                return await asyncio.to_thread(fn)
            except errors.APIError as exc:
                status = getattr(exc, "code", None)
                if status in (401, 403):
                    raise RuntimeError(
                        f"Google GenAI authentication failed (HTTP {status}). Check GEMINI_API_KEY."
                    ) from exc
                if status == 402:
                    raise RuntimeError(
                        "Google GenAI quota/prepayment depleted (HTTP 402 RESOURCE_EXHAUSTED)."
                    ) from exc
                if status == 429 or (isinstance(status, int) and 500 <= status < 600):
                    last_exc = exc
                    if attempt < self.max_retries:
                        delay = self.base_delay * (2**attempt)
                        logger.warning(
                            "Google GenAI transient error HTTP %s; retrying in %.1fs (%d/%d)",
                            status,
                            delay,
                            attempt + 1,
                            self.max_retries,
                        )
                        await asyncio.sleep(delay)
                        continue
                raise RuntimeError(f"Google GenAI API error (HTTP {status}): {exc}") from exc
        raise RuntimeError(f"Google GenAI failed after {self.max_retries} retries: {last_exc}")

    async def generate_text(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> str:
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
        )

        def _run() -> str:
            resp = client.models.generate_content(
                model=self.llm_model,
                contents=prompt,
                config=config,
            )
            return resp.text or ""

        return await self._call_with_retry(_run)

    async def generate_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        system_prompt: str | None = None,
        temperature: float = 0.2,
    ) -> ToolTurnResponse:
        client = self._get_client()

        declarations = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters_json_schema=t.parameters,
            )
            for t in tools
        ]
        gemini_tools = [types.Tool(function_declarations=declarations)] if declarations else None

        contents: list[types.Content] = []
        for msg in messages:
            role = str(msg.get("role", "user"))
            if role == "assistant":
                raw_content = msg.get("provider_meta")
                if isinstance(raw_content, types.Content):
                    contents.append(raw_content)
                    continue
                parts: list[types.Part] = []
                text = str(msg.get("text") or msg.get("content") or "")
                if text:
                    parts.append(types.Part.from_text(text=text))
                for tc in msg.get("tool_calls") or []:
                    if isinstance(tc, ToolCallRequest):
                        parts.append(
                            types.Part.from_function_call(name=tc.name, args=dict(tc.arguments))
                        )
                    elif isinstance(tc, dict):
                        parts.append(
                            types.Part.from_function_call(
                                name=str(tc.get("name", "")),
                                args=dict(tc.get("arguments") or {}),
                            )
                        )
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            elif role == "tool":
                tool_results = msg.get("tool_results")
                if isinstance(tool_results, list) and tool_results:
                    parts = [
                        types.Part.from_function_response(
                            name=str(tr.get("name", "")),
                            response=tr.get("response")
                            if isinstance(tr.get("response"), dict)
                            else {"result": tr.get("response")},
                        )
                        for tr in tool_results
                    ]
                    contents.append(types.Content(role="user", parts=parts))
                else:
                    name = str(msg.get("name", "tool"))
                    resp_val = msg.get("response")
                    resp_dict = resp_val if isinstance(resp_val, dict) else {"result": resp_val}
                    contents.append(
                        types.Content(
                            role="user",
                            parts=[
                                types.Part.from_function_response(name=name, response=resp_dict)
                            ],
                        )
                    )
            else:
                text = str(msg.get("text") or msg.get("content") or "")
                contents.append(
                    types.Content(role="user", parts=[types.Part.from_text(text=text)])
                )

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            tools=gemini_tools,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        def _run() -> ToolTurnResponse:
            resp = client.models.generate_content(
                model=self.llm_model,
                contents=contents,
                config=config,
            )
            candidates = getattr(resp, "candidates", None) or []
            raw_model_content = candidates[0].content if candidates else None
            text_chunks: list[str] = []
            calls: list[ToolCallRequest] = []
            if raw_model_content and getattr(raw_model_content, "parts", None):
                for part in raw_model_content.parts:
                    if getattr(part, "thought", False):
                        continue
                    fc = getattr(part, "function_call", None)
                    if fc is not None and getattr(fc, "name", None):
                        raw_args = getattr(fc, "args", None) or {}
                        args_dict = dict(raw_args) if isinstance(raw_args, dict) else {}
                        call_id = str(getattr(fc, "id", None) or f"call-{uuid4().hex[:8]}")
                        calls.append(
                            ToolCallRequest(
                                call_id=call_id,
                                name=str(fc.name),
                                arguments=args_dict,
                            )
                        )
                    elif getattr(part, "text", None):
                        text_chunks.append(str(part.text))
            elif getattr(resp, "text", None):
                text_chunks.append(str(resp.text))
            return ToolTurnResponse(
                text="".join(text_chunks).strip(),
                tool_calls=calls,
                provider_meta=raw_model_content,
            )

        return await self._call_with_retry(_run)

    async def generate_structured(
        self,
        prompt: str,
        schema: dict[str, Any],
        system_prompt: str | None = None,
    ) -> dict[str, Any]:
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,
            response_mime_type="application/json",
            response_json_schema=schema,
        )

        def _run() -> dict[str, Any]:
            resp = client.models.generate_content(
                model=self.llm_model,
                contents=prompt,
                config=config,
            )
            raw = _strip_json_fences(resp.text or "{}")
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("Structured generation did not return a JSON object.")
            return parsed

        return await self._call_with_retry(_run)

    async def inspect_images(
        self,
        image_paths: list[Path],
        question: str,
        timestamps_ms: list[int] | None = None,
    ) -> str:
        client = self._get_client()
        contents: list[Any] = []
        for idx, img_path in enumerate(image_paths):
            mime = _MIME_BY_EXT.get(img_path.suffix.lower(), "image/jpeg")
            img_bytes = await asyncio.to_thread(img_path.read_bytes)
            if timestamps_ms and idx < len(timestamps_ms):
                contents.append(f"Frame at {timestamps_ms[idx]} ms:")
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
        contents.append(question)

        config = types.GenerateContentConfig(temperature=0.2)

        def _run() -> str:
            resp = client.models.generate_content(
                model=self.vlm_model,
                contents=contents,
                config=config,
            )
            return resp.text or ""

        return await self._call_with_retry(_run)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        client = self._get_client()
        config = types.EmbedContentConfig(output_dimensionality=self.embedding_dim)
        all_vectors: list[list[float]] = []

        for start in range(0, len(texts), self.embed_batch_size):
            batch = texts[start : start + self.embed_batch_size]
            # Wrap each string in its own types.Content so multimodal gemini-embedding-2
            # returns one embedding per text instead of merging a plain list[str] into 1 vector.
            content_batch = [
                types.Content(parts=[types.Part.from_text(text=item)])
                for item in batch
            ]

            def _run(chunk: list[types.Content] = content_batch) -> list[list[float]]:
                resp = client.models.embed_content(
                    model=self.embedding_model,
                    contents=chunk,
                    config=config,
                )
                return [list(emb.values) for emb in (resp.embeddings or [])]

            batch_vecs = await self._call_with_retry(_run)
            if len(batch_vecs) != len(batch):
                raise RuntimeError(
                    f"Google GenAI embed_content returned {len(batch_vecs)} embeddings for {len(batch)} texts."
                )
            all_vectors.extend(batch_vecs)

        return all_vectors
