from __future__ import annotations

import asyncio
import logging
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from google import genai
from google.genai import errors

from app.domain.models import TranscriptSegment
from app.providers.asr._probe import probe_duration_ms

logger = logging.getLogger(__name__)

MAX_CHUNK_MS = 12 * 60 * 1000  # 12 minutes stride
DEFAULT_OVERLAP_MS = 5 * 1000  # 5 seconds overlap across adjacent chunks
DEFAULT_MAX_CONCURRENCY = 4
DEFAULT_MAX_RETRIES = 3
DEFAULT_BASE_DELAY = 1.5
_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
_NORM_STRIP_RE = re.compile(r"[\s,.!?;:'\"`~()\[\]{}，。！？；：、（）【】《》“”‘’\-—]+")


class GoogleGenAIASRError(RuntimeError):
    """Explicit error raised when Google GenAI ASR fails (e.g. 402/auth/API errors)."""


@dataclass(frozen=True)
class WordToken:
    text: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class ChunkPlan:
    index: int
    offset_ms: int
    duration_ms: int

    @property
    def end_ms(self) -> int:
        return self.offset_ms + self.duration_ms


def _is_fatal_api_error(exc: Exception) -> bool:
    if isinstance(exc, errors.APIError):
        code = getattr(exc, "code", None)
        if code in (401, 402, 403):
            return True
        if code == 429 or (isinstance(code, int) and 500 <= code < 600):
            return False
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "402",
            "401",
            "403",
            "UNAUTHENTICATED",
            "PERMISSION_DENIED",
            "API_KEY_INVALID",
            "PREPAYMENT",
        )
    )


def _is_retryable_error(exc: Exception) -> bool:
    if _is_fatal_api_error(exc):
        return False
    if isinstance(exc, errors.APIError):
        code = getattr(exc, "code", None)
        return code == 429 or (isinstance(code, int) and 500 <= code < 600)
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "429",
            "RESOURCE_EXHAUSTED",
            "RATE_LIMIT",
            "500",
            "502",
            "503",
            "504",
            "UNAVAILABLE",
            "DEADLINE_EXCEEDED",
            "TIMEOUT",
            "TIMED OUT",
            "CONNECTION",
            "EOF",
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


def _normalize_token(text: str) -> str:
    return _NORM_STRIP_RE.sub("", text).lower()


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


def plan_audio_chunks(
    duration_ms: int,
    chunk_ms: int = MAX_CHUNK_MS,
    overlap_ms: int = DEFAULT_OVERLAP_MS,
) -> list[ChunkPlan]:
    """Plan overlapping audio windows covering [0, duration_ms]."""
    safe_dur = max(1000, duration_ms)
    stride = max(1000, chunk_ms)
    safe_overlap = max(0, min(overlap_ms, stride // 2))

    if safe_dur <= stride:
        return [ChunkPlan(index=0, offset_ms=0, duration_ms=safe_dur)]

    plans: list[ChunkPlan] = []
    offset_ms = 0
    idx = 0
    while offset_ms < safe_dur:
        remaining = safe_dur - offset_ms
        window_ms = min(stride + safe_overlap, remaining)
        plans.append(ChunkPlan(index=idx, offset_ms=offset_ms, duration_ms=window_ms))
        if offset_ms + window_ms >= safe_dur:
            break
        offset_ms += stride
        idx += 1
    return plans


def _extract_word_tokens(resp: Any, offset_ms: int) -> list[WordToken]:
    """Extract absolute-timestamped WordTokens from a Gemini interaction response."""
    words: list[WordToken] = []

    # Primary live schema: resp.steps[].content[].annotations[] with type == "word_info"
    steps = getattr(resp, "steps", None) or []
    for step in steps:
        for content in getattr(step, "content", None) or []:
            for ann in getattr(content, "annotations", None) or []:
                if getattr(ann, "type", None) == "word_info":
                    text = str(getattr(ann, "text", "") or "").strip()
                    if not text:
                        continue
                    w_start = _parse_offset_ms(getattr(ann, "start_offset", None), 0)
                    w_end = _parse_offset_ms(getattr(ann, "end_offset", None), w_start)
                    words.append(
                        WordToken(
                            text=text,
                            start_ms=offset_ms + w_start,
                            end_ms=offset_ms + max(w_start, w_end),
                        )
                    )
    if words:
        return words

    # Secondary schema: resp.outputs[].words[]
    outputs = getattr(resp, "outputs", None) or []
    for out in outputs:
        raw_words = getattr(out, "words", None) or []
        for w in raw_words:
            text = str(getattr(w, "word", "") or getattr(w, "text", "")).strip()
            if not text:
                continue
            w_start = int(float(getattr(w, "start_ms", 0) or 0))
            w_end = int(float(getattr(w, "end_ms", w_start) or w_start))
            words.append(
                WordToken(
                    text=text,
                    start_ms=offset_ms + w_start,
                    end_ms=offset_ms + max(w_start, w_end),
                )
            )
    return words


def bucket_words_to_segments(
    words: list[WordToken],
    media_id: UUID,
    max_words: int = 50,
    max_span_ms: int = 10_000,
) -> list[TranscriptSegment]:
    """Group ordered WordTokens into sentence/time-bounded TranscriptSegments."""
    if not words:
        return []

    segments: list[TranscriptSegment] = []
    bucket: list[str] = []
    bucket_start: int | None = None
    bucket_end = 0

    for tok in words:
        if bucket_start is None:
            bucket_start = tok.start_ms
        bucket.append(tok.text)
        bucket_end = max(bucket_end, tok.end_ms)
        ends_sentence = tok.text[-1] in "。！？.!?"
        if ends_sentence or len(bucket) >= max_words or (bucket_end - bucket_start) >= max_span_ms:
            joined = _join_tokens(bucket)
            if joined:
                segments.append(
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=bucket_start,
                        end_ms=max(bucket_start, bucket_end),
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
                    start_ms=bucket_start,
                    end_ms=max(bucket_start, bucket_end),
                    content=joined,
                )
            )
    return segments


def merge_overlapping_word_chunks(
    chunk_results: list[tuple[ChunkPlan, list[WordToken]]],
) -> list[WordToken]:
    """Merge overlapping word streams using midpoint/sentence handoff and boundary dedup."""
    ordered = sorted(chunk_results, key=lambda item: item[0].offset_ms)
    merged: list[WordToken] = []
    prev_plan: ChunkPlan | None = None

    for plan, words in ordered:
        sorted_words = sorted(words, key=lambda w: (w.start_ms, w.end_ms))
        if not merged or prev_plan is None:
            merged.extend(sorted_words)
            prev_plan = plan
            continue

        overlap_start = plan.offset_ms
        overlap_end = prev_plan.end_ms
        if overlap_end <= overlap_start:
            merged.extend(sorted_words)
            prev_plan = plan
            continue

        # Prefer handing off right after a sentence-ending token near the overlap midpoint
        midpoint = (overlap_start + overlap_end) // 2
        margin = min(500, max(0, (overlap_end - overlap_start) // 4))
        handoff_ms = midpoint
        best_dist = overlap_end - overlap_start + 1
        for tok in merged:
            if tok.end_ms < overlap_start + margin:
                continue
            if tok.end_ms > overlap_end - margin:
                break
            if tok.text and tok.text[-1] in "。！？.!?":
                dist = abs(tok.end_ms - midpoint)
                if dist < best_dist:
                    best_dist = dist
                    handoff_ms = tok.end_ms + 1

        # Trim tail of previous chunk after handoff and head of next chunk before handoff
        while merged and merged[-1].start_ms >= handoff_ms:
            merged.pop()
        incoming = [w for w in sorted_words if w.start_ms >= handoff_ms]

        # Deduplicate up to 6 repeated tokens right across the boundary (within +/- 2s)
        if merged and incoming:
            tail_window = [t for t in merged[-8:] if handoff_ms - t.end_ms <= 2500]
            head_window = [t for t in incoming[:8] if t.start_ms - handoff_ms <= 2500]
            tail_norm = [_normalize_token(t.text) for t in tail_window]
            head_norm = [_normalize_token(t.text) for t in head_window]

            max_k = min(len(tail_norm), len(head_norm), 6)
            drop_k = 0
            for k in range(max_k, 0, -1):
                suffix = tail_norm[-k:]
                prefix = head_norm[:k]
                if any(suffix) and suffix == prefix:
                    drop_k = k
                    break
            if drop_k > 0:
                incoming = incoming[drop_k:]

        merged.extend(incoming)
        prev_plan = plan

    return merged


def _extract_fallback_segments(
    resp: Any,
    media_id: UUID,
    offset_ms: int,
    duration_ms: int = 1000,
) -> list[TranscriptSegment]:
    segments: list[TranscriptSegment] = []
    outputs = getattr(resp, "outputs", None) or []
    for out in outputs:
        text = getattr(out, "text", None)
        if text:
            cleaned = " ".join(str(text).split()).strip()
            if cleaned:
                segments.append(
                    TranscriptSegment(
                        media_id=media_id,
                        start_ms=offset_ms,
                        end_ms=offset_ms + max(1000, duration_ms),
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
                        end_ms=offset_ms + max(1000, duration_ms),
                        content=cleaned,
                    )
                )
    return segments


def _extract_segments_from_interaction(
    resp: Any,
    media_id: UUID,
    offset_ms: int,
) -> list[TranscriptSegment]:
    """Parse a single interaction response into TranscriptSegments shifted by offset_ms."""
    words = _extract_word_tokens(resp, offset_ms=offset_ms)
    if words:
        return bucket_words_to_segments(words, media_id=media_id)
    return _extract_fallback_segments(resp, media_id=media_id, offset_ms=offset_ms)


class GoogleGenAIASRProvider:
    """ASRProvider backed by Google GenAI `gemini-transcribe-1` with overlapping FFmpeg chunking,
    bounded parallel transcription, exponential backoff retry, and cloud/local temp cleanup."""

    id: str = "google_genai"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-transcribe-1",
        chunk_ms: int = MAX_CHUNK_MS,
        overlap_ms: int = DEFAULT_OVERLAP_MS,
        max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
        max_retries: int = DEFAULT_MAX_RETRIES,
        base_delay: float = DEFAULT_BASE_DELAY,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._chunk_ms = chunk_ms
        self._overlap_ms = overlap_ms
        self._max_concurrency = max(1, max_concurrency)
        self._max_retries = max(0, max_retries)
        self._base_delay = max(0.01, base_delay)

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
    ) -> list[tuple[ChunkPlan, Path]]:
        plans = plan_audio_chunks(
            duration_ms=duration_ms,
            chunk_ms=self._chunk_ms,
            overlap_ms=self._overlap_ms,
        )
        if len(plans) == 1 and audio_path.suffix.lower() in _AUDIO_EXTS:
            return [(plans[0], audio_path)]

        chunks: list[tuple[ChunkPlan, Path]] = []
        for plan in plans:
            out_path = tmp_dir / f"chunk_{plan.index:03d}.mp3"
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg",
                "-y",
                "-ss",
                f"{plan.offset_ms / 1000.0:.3f}",
                "-t",
                f"{plan.duration_ms / 1000.0:.3f}",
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
            chunks.append((plan, out_path))
        return chunks

    def _delete_uploaded_file_safe(self, client: genai.Client, audio_file: Any) -> None:
        file_name = getattr(audio_file, "name", None)
        if not file_name:
            return
        try:
            client.files.delete(name=file_name)
        except Exception as exc:
            logger.warning("Failed to delete temporary Gemini Files API audio '%s': %s", file_name, exc)

    def _transcribe_single_sync(
        self,
        client: genai.Client,
        chunk_path: Path,
    ) -> Any:
        audio_file: Any = None
        try:
            audio_file = client.files.upload(file=str(chunk_path))
            return client.interactions.create(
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
        finally:
            if audio_file is not None:
                self._delete_uploaded_file_safe(client, audio_file)

    async def _transcribe_chunk_with_retry(
        self,
        client: genai.Client,
        plan: ChunkPlan,
        chunk_path: Path,
        sem: asyncio.Semaphore,
    ) -> tuple[ChunkPlan, Any]:
        async with sem:
            last_exc: Exception | None = None
            for attempt in range(self._max_retries + 1):
                try:
                    resp = await asyncio.to_thread(
                        self._transcribe_single_sync,
                        client,
                        chunk_path,
                    )
                    return plan, resp
                except Exception as exc:
                    if _is_fatal_api_error(exc):
                        raise GoogleGenAIASRError(
                            f"Google GenAI ASR failed with billing/auth error: {exc}"
                        ) from exc
                    if _is_retryable_error(exc) and attempt < self._max_retries:
                        last_exc = exc
                        delay = self._base_delay * (2**attempt)
                        logger.warning(
                            "Google GenAI ASR chunk %d transient error; retrying in %.1fs (%d/%d): %s",
                            plan.index,
                            delay,
                            attempt + 1,
                            self._max_retries,
                            exc,
                        )
                        await asyncio.sleep(delay)
                        continue
                    raise GoogleGenAIASRError(
                        f"Google GenAI ASR chunk {plan.index} failed: {exc}"
                    ) from exc
            raise GoogleGenAIASRError(
                f"Google GenAI ASR chunk {plan.index} failed after {self._max_retries} retries: {last_exc}"
            )

    async def transcribe(self, audio_path: Path, media_id: UUID) -> list[TranscriptSegment]:
        duration_ms = await probe_duration_ms(audio_path)
        client = self._create_client()
        with tempfile.TemporaryDirectory(prefix="pacific_asr_") as tmp:
            chunks = await self._split_audio_chunks(
                audio_path=audio_path,
                duration_ms=max(1000, duration_ms),
                tmp_dir=Path(tmp),
            )
            sem = asyncio.Semaphore(self._max_concurrency)
            tasks = [
                self._transcribe_chunk_with_retry(client, plan, chunk_path, sem)
                for plan, chunk_path in chunks
            ]
            raw_results = await asyncio.gather(*tasks)

        ordered_results = sorted(raw_results, key=lambda item: item[0].offset_ms)
        word_chunks: list[tuple[ChunkPlan, list[WordToken]]] = []
        fallback_segments: list[TranscriptSegment] = []

        for plan, resp in ordered_results:
            words = _extract_word_tokens(resp, offset_ms=plan.offset_ms)
            if words:
                word_chunks.append((plan, words))
            else:
                fallback_segments.extend(
                    _extract_fallback_segments(
                        resp,
                        media_id=media_id,
                        offset_ms=plan.offset_ms,
                        duration_ms=plan.duration_ms,
                    )
                )

        segments: list[TranscriptSegment] = []
        if word_chunks:
            merged_words = merge_overlapping_word_chunks(word_chunks)
            segments.extend(bucket_words_to_segments(merged_words, media_id=media_id))
        if fallback_segments:
            segments.extend(fallback_segments)
        segments.sort(key=lambda s: (s.start_ms, s.end_ms))
        return segments
