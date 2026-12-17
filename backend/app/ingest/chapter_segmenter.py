from __future__ import annotations

import logging
import re
from collections import Counter
from typing import Any
from uuid import UUID

from app.core.protocols import ModelProvider
from app.domain.models import SemanticChapter, TranscriptSegment

logger = logging.getLogger(__name__)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "into",
        "your",
        "have",
        "will",
        "are",
        "was",
        "were",
        "been",
        "about",
        "what",
        "when",
        "where",
        "which",
        "there",
        "their",
        "they",
        "them",
        "then",
        "than",
        "also",
        "just",
        "more",
        "some",
        "such",
        "only",
        "very",
    }
)


def _extract_keywords(text: str, top_n: int = 5) -> list[str]:
    tokens = [
        tok.lower()
        for tok in re.findall(r"[A-Za-z0-9_]{3,}|[\u4e00-\u9fff]{2,6}", text)
        if tok.lower() not in _STOPWORDS
    ]
    counts = Counter(tokens)
    return [word for word, _ in counts.most_common(top_n)]


def _format_ms(ms: int) -> str:
    total_sec = max(0, ms // 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def adaptive_fallback_chapter_ms(duration_ms: int) -> int:
    """Choose sensible fallback chapter length: 2m for short videos, 5m for long videos."""
    if duration_ms <= 15 * 60 * 1000:
        return 120_000
    if duration_ms <= 120 * 60 * 1000:
        return 300_000
    return 480_000


def _target_chapter_count_hint(duration_ms: int) -> tuple[int, int]:
    minutes = max(1.0, duration_ms / 60_000.0)
    if minutes <= 5:
        return 1, 3
    if minutes <= 25:
        return 3, 8
    if minutes <= 120:
        return 8, 20
    return 15, 30


def build_timestamped_outline(
    segments: list[TranscriptSegment],
    duration_ms: int,
    block_ms: int = 30_000,
    max_total_chars: int = 80_000,
) -> str:
    """Group L0 TranscriptSegments into compact timestamped blocks covering [0, duration_ms]."""
    ordered = sorted(segments, key=lambda s: (s.start_ms, s.end_ms))
    if not ordered:
        return ""

    blocks: list[tuple[int, int, str]] = []
    cur_start: int | None = None
    cur_end = 0
    buf: list[str] = []

    for seg in ordered:
        text = " ".join(seg.content.split()).strip()
        if not text:
            continue
        if cur_start is None:
            cur_start = seg.start_ms
            cur_end = seg.end_ms
            buf = [text]
            continue
        if seg.end_ms - cur_start <= block_ms:
            cur_end = max(cur_end, seg.end_ms)
            buf.append(text)
        else:
            blocks.append((cur_start, max(cur_start, cur_end), " ".join(buf)))
            cur_start = seg.start_ms
            cur_end = seg.end_ms
            buf = [text]

    if cur_start is not None and buf:
        blocks.append((cur_start, max(cur_start, cur_end), " ".join(buf)))

    if not blocks:
        return ""

    per_block_budget = max(120, max_total_chars // len(blocks))
    lines: list[str] = []
    for start_ms, end_ms, text in blocks:
        clamped_end = min(duration_ms, end_ms) if duration_ms > 0 else end_ms
        snippet = text if len(text) <= per_block_budget else text[: per_block_budget - 1] + "…"
        lines.append(f"[{start_ms}ms-{clamped_end}ms | {_format_ms(start_ms)}-{_format_ms(clamped_end)}] {snippet}")
    return "\n".join(lines)


def _snap_to_segment_boundary(
    target_ms: int,
    ordered_segs: list[TranscriptSegment],
    min_bound: int,
    max_bound: int,
    tolerance_ms: int = 10_000,
) -> int:
    best = target_ms
    best_dist = tolerance_ms + 1
    for seg in ordered_segs:
        for candidate in (seg.start_ms, seg.end_ms):
            if candidate <= min_bound or candidate >= max_bound:
                continue
            dist = abs(candidate - target_ms)
            if dist < best_dist:
                best_dist = dist
                best = candidate
    return best


def normalize_semantic_chapters(
    raw_items: list[dict[str, Any]],
    media_id: UUID,
    segments: list[TranscriptSegment],
    duration_ms: int,
    min_chapter_ms: int = 5_000,
) -> list[SemanticChapter]:
    """Deterministically normalize LLM-proposed topic chapters into contiguous [0, duration_ms] spans.

    Returns an empty list if raw_items cannot form valid non-trivial topic boundaries, signaling
    the caller to fall back to deterministic segmentation.
    """
    if duration_ms <= 0 or not raw_items:
        return []

    parsed: list[tuple[int, int, str, str, list[str]]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        try:
            raw_start = int(item.get("start_ms", -1))
            raw_end = int(item.get("end_ms", -1))
        except (TypeError, ValueError):
            continue
        start_ms = max(0, min(duration_ms, raw_start))
        end_ms = max(0, min(duration_ms, raw_end))
        title = str(item.get("title") or "").strip()
        summary = str(item.get("summary") or "").strip()
        if end_ms <= start_ms or not title:
            continue
        raw_kw = item.get("keywords")
        keywords = [str(k).strip() for k in raw_kw if str(k).strip()][:8] if isinstance(raw_kw, list) else []
        parsed.append((start_ms, end_ms, title[:500], summary, keywords))

    if not parsed:
        return []

    # Reject bogus/degenerate proposals (e.g., tiny placeholder spans that ignore most of the video)
    min_seen = min(p[0] for p in parsed)
    max_seen = max(p[1] for p in parsed)
    if duration_ms >= 30_000 and (max_seen - min_seen) < duration_ms * 0.5:
        return []

    parsed.sort(key=lambda p: (p[0], p[1]))
    ordered_segs = sorted(segments, key=lambda s: (s.start_ms, s.end_ms))
    effective_min = min(min_chapter_ms, max(1000, duration_ms // max(1, len(parsed) * 2)))

    # Deduplicate overlapping / too-short entries while keeping monotonic start positions
    kept: list[tuple[int, int, str, str, list[str]]] = []
    for start_ms, end_ms, title, summary, keywords in parsed:
        if not kept:
            kept.append((start_ms, end_ms, title, summary, keywords))
            continue
        prev_start, _, _, _, _ = kept[-1]
        if start_ms - prev_start < effective_min:
            continue
        if duration_ms - start_ms < effective_min:
            continue
        kept.append((start_ms, end_ms, title, summary, keywords))

    if not kept:
        return []

    # Build strictly contiguous boundaries covering [0, duration_ms], snapping interior cuts to segments
    starts: list[int] = [0]
    for idx in range(1, len(kept)):
        raw_cut = kept[idx][0]
        min_bound = starts[-1] + effective_min
        max_bound = duration_ms - effective_min * (len(kept) - idx)
        if min_bound >= max_bound:
            continue
        clamped_cut = max(min_bound, min(max_bound, raw_cut))
        snapped = _snap_to_segment_boundary(
            clamped_cut,
            ordered_segs,
            min_bound=starts[-1] + max(1000, effective_min // 2),
            max_bound=duration_ms - max(1000, effective_min // 2),
        )
        if snapped > starts[-1]:
            starts.append(snapped)

    chapters: list[SemanticChapter] = []
    for idx, start_ms in enumerate(starts):
        end_ms = starts[idx + 1] if idx + 1 < len(starts) else duration_ms
        if end_ms <= start_ms:
            continue
        _, _, title, summary, keywords = kept[idx]
        if not summary or not keywords:
            overlapping = [
                seg.content.strip()
                for seg in ordered_segs
                if seg.end_ms > start_ms and seg.start_ms < end_ms and seg.content.strip()
            ]
            joined = " ".join(overlapping).strip()
            if not summary:
                summary = (joined[:400] + ("..." if len(joined) > 400 else "")) if joined else title
            if not keywords and joined:
                keywords = _extract_keywords(joined, top_n=5)
        chapters.append(
            SemanticChapter(
                media_id=media_id,
                start_ms=start_ms,
                end_ms=end_ms,
                title=title,
                summary=summary,
                keywords=keywords,
            )
        )

    return chapters


def segment_chapters_deterministic(
    media_id: UUID,
    segments: list[TranscriptSegment],
    duration_ms: int,
    target_chapter_ms: int | None = None,
    min_chapter_ms: int = 20_000,
) -> list[SemanticChapter]:
    """Deterministically group TranscriptSegments into non-overlapping chapters covering [0, duration_ms]."""
    if duration_ms <= 0:
        return []

    resolved_target = (
        target_chapter_ms if target_chapter_ms is not None else adaptive_fallback_chapter_ms(duration_ms)
    )
    target_ms = max(1000, resolved_target)
    min_ms = max(1000, min(min_chapter_ms, target_ms))
    ordered_segs = sorted(segments, key=lambda s: (s.start_ms, s.end_ms))

    # Build contiguous time boundaries covering [0, duration_ms]
    boundaries: list[tuple[int, int]] = []
    cursor = 0
    while cursor < duration_ms:
        remaining = duration_ms - cursor
        if remaining <= target_ms + min_ms:
            boundaries.append((cursor, duration_ms))
            break
        next_end = cursor + target_ms
        # Snap boundary to nearest segment end within +/- 15s if available
        best_snap = next_end
        best_dist = 15_001
        for seg in ordered_segs:
            dist = abs(seg.end_ms - next_end)
            if dist < best_dist and (seg.end_ms - cursor) >= min_ms and (duration_ms - seg.end_ms) >= min_ms:
                best_dist = dist
                best_snap = seg.end_ms
        boundaries.append((cursor, best_snap))
        cursor = best_snap

    chapters: list[SemanticChapter] = []
    for idx, (start_ms, end_ms) in enumerate(boundaries, start=1):
        overlapping = [
            seg.content.strip()
            for seg in ordered_segs
            if seg.end_ms > start_ms and seg.start_ms < end_ms and seg.content.strip()
        ]
        joined = " ".join(overlapping).strip()
        if joined:
            summary = joined[:400] + ("..." if len(joined) > 400 else "")
            first_sentence = re.split(r"[.!?。！？]\s*", joined, maxsplit=1)[0].strip()
            title = (first_sentence[:72] if first_sentence else f"Chapter {idx}")
            keywords = _extract_keywords(joined, top_n=5)
        else:
            title = f"Chapter {idx} ({start_ms // 1000}s - {end_ms // 1000}s)"
            summary = f"Media segment from {start_ms // 1000}s to {end_ms // 1000}s."
            keywords = []

        chapters.append(
            SemanticChapter(
                media_id=media_id,
                start_ms=start_ms,
                end_ms=end_ms,
                title=title,
                summary=summary,
                keywords=keywords,
            )
        )
    return chapters


async def _enrich_chapters_batched(
    chapters: list[SemanticChapter],
    segments: list[TranscriptSegment],
    model_provider: ModelProvider,
    batch_size: int = 15,
    max_chapter_chars: int = 2500,
) -> list[SemanticChapter]:
    """Fallback batched enrichment for deterministic chapters with generous text budget."""
    schema = {
        "type": "object",
        "properties": {
            "chapters": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "index": {"type": "integer"},
                        "title": {"type": "string"},
                        "summary": {"type": "string"},
                        "keywords": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["index", "title", "summary"],
                },
            }
        },
        "required": ["chapters"],
    }

    ordered_segs = sorted(segments, key=lambda s: (s.start_ms, s.end_ms))
    updated: list[SemanticChapter] = list(chapters)

    for start_idx in range(0, len(chapters), max(1, batch_size)):
        batch = chapters[start_idx : start_idx + batch_size]
        prompt_lines: list[str] = []
        for offset, ch in enumerate(batch):
            global_idx = start_idx + offset
            full_text = " ".join(
                seg.content.strip()
                for seg in ordered_segs
                if seg.end_ms > ch.start_ms and seg.start_ms < ch.end_ms and seg.content.strip()
            ).strip()
            body = (full_text or ch.summary)[:max_chapter_chars]
            prompt_lines.append(
                f"Chapter {global_idx} [{ch.start_ms}ms-{ch.end_ms}ms]: {body}"
            )
        try:
            result = await model_provider.generate_structured(
                prompt="Summarize each video chapter concisely in the same language as the transcript:\n"
                + "\n".join(prompt_lines),
                schema=schema,
                system_prompt="Return concise chapter titles, summaries, and keywords matching the transcript language.",
            )
            enriched = {
                int(item["index"]): item
                for item in result.get("chapters", [])
                if isinstance(item, dict) and "index" in item
            }
            for offset, ch in enumerate(batch):
                global_idx = start_idx + offset
                item = enriched.get(global_idx)
                if item:
                    updated[global_idx] = ch.model_copy(
                        update={
                            "title": str(item.get("title") or ch.title)[:500],
                            "summary": str(item.get("summary") or ch.summary),
                            "keywords": [str(k) for k in (item.get("keywords") or ch.keywords)][:8],
                        }
                    )
        except Exception as exc:
            logger.warning("Batched chapter enrichment failed for batch %d: %s", start_idx, exc)

    return updated


async def segment_chapters_semantic(
    media_id: UUID,
    segments: list[TranscriptSegment],
    duration_ms: int,
    model_provider: ModelProvider | None = None,
    target_chapter_ms: int | None = None,
) -> list[SemanticChapter]:
    """Segment transcript into semantic topic chapters via LLM, with deterministic normalization & fallback."""
    if duration_ms <= 0:
        return []

    # Primary path: LLM-driven semantic topic segmentation over the full timestamped transcript
    if model_provider is not None and segments and getattr(model_provider, "id", "") != "demo":
        outline = build_timestamped_outline(segments, duration_ms=duration_ms)
        if outline:
            min_ch, max_ch = _target_chapter_count_hint(duration_ms)
            topic_schema = {
                "type": "object",
                "properties": {
                    "chapters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "start_ms": {"type": "integer"},
                                "end_ms": {"type": "integer"},
                                "title": {"type": "string"},
                                "summary": {"type": "string"},
                                "keywords": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["start_ms", "end_ms", "title", "summary"],
                        },
                    }
                },
                "required": ["chapters"],
            }
            prompt = (
                f"Total video duration: {duration_ms} ms ({_format_ms(duration_ms)}).\n"
                f"Segment this timestamped transcript into {min_ch} to {max_ch} natural semantic chapters "
                f"based on topic shifts and concept transitions (NOT fixed equal time intervals).\n"
                f"Chapters must be ordered chronologically, cover from 0ms to {duration_ms}ms without gaps, "
                f"and use the same language as the transcript.\n\n"
                f"Transcript:\n{outline}"
            )
            try:
                result = await model_provider.generate_structured(
                    prompt=prompt,
                    schema=topic_schema,
                    system_prompt=(
                        "You are an expert video editor and educator. Divide the transcript into "
                        "coherent topic chapters with accurate start_ms/end_ms boundaries, concise titles, "
                        "informative summaries, and 3-6 keywords."
                    ),
                )
                normalized = normalize_semantic_chapters(
                    raw_items=result.get("chapters", []),
                    media_id=media_id,
                    segments=segments,
                    duration_ms=duration_ms,
                )
                if normalized:
                    return normalized
                logger.info("Semantic topic segmentation returned degenerate spans; falling back to deterministic.")
            except Exception as exc:
                logger.warning("Semantic topic segmentation failed; falling back to deterministic: %s", exc)

    # Fallback path: adaptive deterministic chapters + optional batched enrichment
    chapters = segment_chapters_deterministic(
        media_id=media_id,
        segments=segments,
        duration_ms=duration_ms,
        target_chapter_ms=target_chapter_ms,
    )
    if model_provider is None or not chapters or getattr(model_provider, "id", "") == "demo":
        return chapters

    return await _enrich_chapters_batched(
        chapters=chapters,
        segments=segments,
        model_provider=model_provider,
    )
