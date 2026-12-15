"""Standalone live verification script for Google GenAI models.

Reads GEMINI_API_KEY via Settings (.env) without ever printing the key.
Verifies:
  1. gemini-4-hydrogen (generate_content)
  2. gemini-embedding-2 (embed_content with output_dimensionality=768)
  3. gemini-transcribe-1 (files.upload + client.interactions.create)
"""
from __future__ import annotations

import sys
import tempfile
import wave
from pathlib import Path

from google import genai
from google.genai import errors, types

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import ROOT_DIR, get_settings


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
    failed = False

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
        failed = True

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
        failed = True

    # 3. ASR: gemini-transcribe-1 (files.upload + interactions.create)
    try:
        probe_mp3 = ROOT_DIR / "tmp_fixtures" / "probe_20s.mp3"
        with tempfile.TemporaryDirectory(prefix="pacific_verify_") as tmp:
            if probe_mp3.exists():
                audio_path = probe_mp3
            else:
                audio_path = Path(tmp) / "silent_1s.wav"
                with wave.open(str(audio_path), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(b"\x00\x00" * 16000)

            audio_file = client.files.upload(file=str(audio_path))
            asr_resp = client.interactions.create(
                model=settings.pacific_asr_model,
                input=[
                    {
                        "type": "audio",
                        "uri": audio_file.uri,
                        "mime_type": audio_file.mime_type or "audio/wav",
                    }
                ],
                generation_config={
                    "transcription_config": {
                        "mode": {
                            "type": "verbatim",
                            "timestamp_granularities": ["word"],
                        }
                    }
                },
            )
            status = getattr(asr_resp, "status", "unknown")
            text_preview = (getattr(asr_resp, "output_text", None) or "").strip()[:50]
            print(f"[PASS] {settings.pacific_asr_model}: status={status} text='{text_preview}'")
    except errors.APIError as exc:
        _report_api_error(settings.pacific_asr_model, exc)
        failed = True
    except Exception as exc:
        print(f"[ERROR] {settings.pacific_asr_model}: {str(exc)[:200]}")
        failed = True

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
