from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path
from typing import Any
from uuid import UUID

from google import genai

from app.domain.models import TranscriptSegment
from app.providers.asr._probe import probe_duration_ms

MAX_CHUNK_MS = 12 * 60 * 1000  # 12 minutes
_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}


class GoogleGenAIASRError(RuntimeError):
    """Explicit error raised when Google GenAI ASR fails (e.g. 402/auth/API errors)."""


def _is_fatal_api_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "402",
            "RESOURCE_EXHAUSTED",
            "401",
            "403",
            "UNAUTHENTICATED",
            "PERMISSION_DENIED",
            "API_KEY_INVALID",
        )
    )


def _parse_offset_ms(raw: Any, default: int = 0) -> int:
    if raw is None:
        return default
    if isinstance(raw, (int, float)):
        return int(round(float(raw)))
    s = str(raw).strip()
    if s.endswith("s"):
        try:
            return int(round(float(s[:-1]) * 1000))
        except ValueError:
            return default
    try:
        return int(round(float(s)))
    except ValueError:
        return default


def _is_cjk_char(ch: str) -> bool:
    code = ord(ch)
    return (0x4E00 <= code <= 0x9FFF) or (0x3400 <= code <= 0x4DBF) or (0x3000 <= code <= 0x303F)


def _join_tokens(tokens: list[str]) -> str:
    if not tokens:
        return ""
    out: list[str] = [tokens[0]]
    for tok in tokens[1:]:
        prev = out[-1]
        if not prev or not tok:
            out.append(tok)
            continue
        if tok[0] in ",.!?;:，。！？；：、" or _is_cjk_char(prev[-1]) or _is_cjk_char(tok[0]):
            out.append(tok)
        else:
            out.append(" " + tok)
    return "".join(out).strip()


def _extract_segments_from_interaction(
    resp: Any,
    media_id: UUID,
    offset_ms: int,
) -> list[TranscriptSegment]:
    """Parse interaction response into TranscriptSegments shifted by offset_ms."""
    segments: list[TranscriptSegment] = []

    # Primary live schema: resp.steps[].content[].annotations[] with type == "word_info"
    steps = getattr(resp, "steps", None) or []
    word_items: list[tuple[str, int, int]] = []
    for step in steps:
        for content in getattr(step, "content", None) or []:
            for ann in getattr(content, "annotations", None) or []:
                if getattr(ann, "type", None) == "word_info":
                    text = str(getattr(ann, "text", "") or "").strip()
                    if not text:
                        continue
                    w_start = _parse_offset_ms(getattr(ann, "start_offset", None), 0)
                    w_end = _parse_offset_ms(getattr(ann, "end_offset", None), w_start)
                    word_items.append((text, w_start, max(w_start, w_end)))

    if word_items:
        bucket: list[str] = []
        bucket_start: int | None = None
        bucket_end = 0
        for text, w_start, w_end in word_items:
            if bucket_start is None:
                bucket_start = w_start
            bucket.append(text)
            bucket_end = max(bucket_end, w_end)
            ends_sentence = text[-1] in "。！？.!?"
            if ends_sentence or len(bucket) >= 50 or (bucket_end - bucket_start) >= 10000:
                joined = _join_tokens(bucket)
                if joined:
                    segments.append(
                        TranscriptSegment(
                            media_id=media_id,
                            start_ms=offset_ms + bucket_start,
                            end_ms=offset_ms + max(bucket_start, bucket_end),
                            content=joined,
                        )
                    )
                bucket = []
                bucket_start = None
                bucket_end = 0
        if bucket and bucket_start is not None:
            joined = _join_tokens(bucket)
            if joined:
                segments.append(
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=offset_ms + bucket_start,
                        end_ms=offset_ms + max(bucket_start, bucket_end),
                        content=joined,
                    )
                )
        if segments:
            return segments

    # Secondary schema: resp.outputs[].words[] or resp.outputs[].text
    outputs = getattr(resp, "outputs", None) or []
    for out in outputs:
        words = getattr(out, "words", None) or []
        if words:
            bucket = []
            bucket_start = None
            bucket_end = 0
            for w in words:
                text = str(getattr(w, "word", "") or getattr(w, "text", "")).strip()
                if not text:
                    continue
                w_start = int(float(getattr(w, "start_ms", 0) or 0))
                w_end = int(float(getattr(w, "end_ms", w_start) or w_start))
                if bucket_start is None:
                    bucket_start = w_start
                bucket.append(text)
                bucket_end = max(bucket_end, w_end)
                if len(bucket) >= 18 or (bucket_end - bucket_start) >= 8000:
                    segments.append(
                        TranscriptSegment(
                            media_id=media_id,
                            start_ms=offset_ms + bucket_start,
                            end_ms=offset_ms + max(bucket_start, bucket_end),
                            content=_join_tokens(bucket),
                        )
                    )
                    bucket = []
                    bucket_start = None
                    bucket_end = 0
            if bucket and bucket_start is not None:
                segments.append(
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=offset_ms + bucket_start,
                        end_ms=offset_ms + max(bucket_start, bucket_end),
                        content=_join_tokens(bucket),
                    )
                )
            continue

        text = getattr(out, "text", None)
        if text:
            cleaned = " ".join(str(text).split()).strip()
            if cleaned:
                segments.append(
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=offset_ms,
                        end_ms=offset_ms + 1000,
                        content=cleaned,
                    )
                )

    if not segments:
        raw_text = getattr(resp, "output_text", None) or getattr(resp, "text", None)
        if raw_text:
            cleaned = " ".join(str(raw_text).split()).strip()
            if cleaned:
                segments.append(
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=offset_ms,
                        end_ms=offset_ms + 1000,
                        content=cleaned,
                    )
                )
    return segments


class GoogleGenAIASRProvider:
    """ASRProvider backed by Google GenAI `gemini-transcribe-1` with FFmpeg audio extraction & chunking."""

    id: str = "google_genai"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-transcribe-1",
        chunk_ms: int = MAX_CHUNK_MS,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._chunk_ms = chunk_ms

    def _create_client(self) -> genai.Client:
        if not self._api_key:
            raise GoogleGenAIASRError("GEMINI_API_KEY is not configured for GoogleGenAIASRProvider.")
        return genai.Client(
            api_key=self._api_key,
            http_options={"api_version": "v1beta"},
        )

    async def _split_audio_chunks(
        self,
        audio_path: Path,
        duration_ms: int,
        tmp_dir: Path,
    ) -> list[tuple[int, Path]]:
        if duration_ms <= self._chunk_ms and audio_path.suffix.lower() in _AUDIO_EXTS:
            return [(0, audio_path)]

        chunks: list[tuple[int, Path]] = []
        offset_ms = 0
        idx = 0
        while offset_ms < duration_ms:
            chunk_dur_ms = min(self._chunk_ms, duration_ms - offset_ms)
            out_path = tmp_dir / f"chunk_{idx:03d}.mp3"
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg",
                "-y",
                "-ss",
                f"{offset_ms / 1000.0:.3f}",
                "-t",
                f"{chunk_dur_ms / 1000.0:.3f}",
                "-i",
                str(audio_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "libmp3lame",
                str(out_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await proc.communicate()
            if proc.returncode != 0:
                err = stderr.decode("utf-8", errors="replace").strip()
                raise GoogleGenAIASRError(f"FFmpeg audio chunking failed: {err}")
            chunks.append((offset_ms, out_path))
            offset_ms += chunk_dur_ms
            idx += 1
        return chunks

    def _transcribe_single_sync(
        self,
        client: genai.Client,
        chunk_path: Path,
        media_id: UUID,
        offset_ms: int,
    ) -> list[TranscriptSegment]:
        try:
            audio_file = client.files.upload(file=str(chunk_path))
            resp = client.interactions.create(
                model=self._model,
                input=[
                    {
                        "type": "audio",
                        "uri": audio_file.uri,
                        "mime_type": audio_file.mime_type or "audio/mpeg",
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
        except Exception as exc:
            if _is_fatal_api_error(exc):
                raise GoogleGenAIASRError(
                    f"Google GenAI ASR failed with billing/auth error: {exc}"
                ) from exc
            raise GoogleGenAIASRError(f"Google GenAI ASR request failed: {exc}") from exc

        return _extract_segments_from_interaction(resp, media_id=media_id, offset_ms=offset_ms)

    async def transcribe(self, audio_path: Path, media_id: UUID) -> list[TranscriptSegment]:
        duration_ms = await probe_duration_ms(audio_path)
        client = self._create_client()
        with tempfile.TemporaryDirectory(prefix="pacific_asr_") as tmp:
            chunks = await self._split_audio_chunks(
                audio_path=audio_path,
                duration_ms=max(1000, duration_ms),
                tmp_dir=Path(tmp),
            )
            all_segments: list[TranscriptSegment] = []
            for offset_ms, chunk_path in chunks:
                segs = await asyncio.to_thread(
                    self._transcribe_single_sync,
                    client,
                    chunk_path,
                    media_id,
                    offset_ms,
                )
                all_segments.extend(segs)
            return all_segments
