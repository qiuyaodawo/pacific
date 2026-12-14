"""Standalone live verification script for Google GenAI models.

Reads GEMINI_API_KEY via Settings (.env) without ever printing the key.
Verifies:
  1. gemini-4-hydrogen (generate_content)
  2. gemini-embedding-2 (embed_content with output_dimensionality=768)
  3. gemini-transcribe-1 (client.interactions.create endpoint reachability)
"""
from __future__ import annotations

import sys
from pathlib import Path

from google import genai
from google.genai import errors, types

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings


def _report_api_error(label: str, exc: errors.APIError) -> None:
    code = getattr(exc, "code", None)
    if code == 402:
        print(f"[402 RESOURCE_EXHAUSTED] {label}: endpoint reachable & authenticated, credits depleted.")
    elif code in (401, 403):
        print(f"[AUTH ERROR HTTP {code}] {label}: invalid or unauthorized GEMINI_API_KEY.")
    else:
        print(f"[API ERROR HTTP {code}] {label}: {exc}")


def main() -> int:
    settings = get_settings()
    if not settings.gemini_api_key:
        print("GEMINI_API_KEY is not set in .env or environment.")
        return 1

    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options={"api_version": "v1beta"},
    )

    # 1. LLM: gemini-4-hydrogen
    try:
        resp = client.models.generate_content(
            model=settings.pacific_llm_model,
            contents="Reply with the single word: OK",
            config=types.GenerateContentConfig(temperature=0.0),
        )
        print(f"[PASS] {settings.pacific_llm_model}: {(resp.text or '').strip()[:60]}")
    except errors.APIError as exc:
        _report_api_error(settings.pacific_llm_model, exc)

    # 2. Embedding: gemini-embedding-2 (768-dim)
    try:
        emb_resp = client.models.embed_content(
            model=settings.pacific_embedding_model,
            contents=["Pacific video agent verification"],
            config=types.EmbedContentConfig(output_dimensionality=settings.pacific_embedding_dim),
        )
        dims = len(emb_resp.embeddings[0].values) if emb_resp.embeddings else 0
        print(f"[PASS] {settings.pacific_embedding_model}: vector_dim={dims}")
    except errors.APIError as exc:
        _report_api_error(settings.pacific_embedding_model, exc)

    # 3. ASR: gemini-transcribe-1 (interactions.create)
    try:
        has_interactions = hasattr(client, "interactions") and hasattr(
            client.interactions, "create"
        )
        if not has_interactions:
            print(f"[FAIL] {settings.pacific_asr_model}: client.interactions.create not available.")
            return 1
        client.interactions.create(
            model=settings.pacific_asr_model,
            input=[{"type": "audio", "uri": "https://example.invalid/nonexistent.wav", "mime_type": "audio/wav"}],
            generation_config={
                "transcription_config": {
                    "mode": {
                        "type": "verbatim",
                        "timestamp_granularities": ["word"],
                    }
                }
            },
        )
        print(f"[PASS] {settings.pacific_asr_model}: interactions.create succeeded.")
    except errors.APIError as exc:
        _report_api_error(settings.pacific_asr_model, exc)
    except Exception as exc:
        msg = str(exc)
        if "402" in msg or "RESOURCE_EXHAUSTED" in msg or "credits are depleted" in msg:
            print(f"[402 RESOURCE_EXHAUSTED] {settings.pacific_asr_model}: endpoint reachable & authenticated, credits depleted.")
        elif "401" in msg or "403" in msg:
            print(f"[AUTH ERROR] {settings.pacific_asr_model}: {msg[:160]}")
        else:
            print(f"[ERROR] {settings.pacific_asr_model}: {msg[:200]}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
