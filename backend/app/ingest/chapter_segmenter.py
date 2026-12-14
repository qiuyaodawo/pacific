from __future__ import annotations

import re
from collections import Counter
from uuid import UUID

from app.core.protocols import ModelProvider
from app.domain.models import SemanticChapter, TranscriptSegment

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
        for tok in re.findall(r"[A-Za-z0-9_]{3,}", text)
        if tok.lower() not in _STOPWORDS
    ]
    counts = Counter(tokens)
    return [word for word, _ in counts.most_common(top_n)]


def segment_chapters_deterministic(
    media_id: UUID,
    segments: list[TranscriptSegment],
    duration_ms: int,
    target_chapter_ms: int = 120_000,
    min_chapter_ms: int = 20_000,
) -> list[SemanticChapter]:
    """Deterministically group TranscriptSegments into non-overlapping chapters covering [0, duration_ms]."""
    if duration_ms <= 0:
        return []

    target_ms = max(1000, target_chapter_ms)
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
            first_sentence = re.split(r"[.!?]\s+", joined, maxsplit=1)[0].strip()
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


async def segment_chapters_semantic(
    media_id: UUID,
    segments: list[TranscriptSegment],
    duration_ms: int,
    model_provider: ModelProvider | None = None,
    target_chapter_ms: int = 120_000,
) -> list[SemanticChapter]:
    """Generate deterministic chapters and optionally enrich titles/summaries via ModelProvider."""
    chapters = segment_chapters_deterministic(
        media_id=media_id,
        segments=segments,
        duration_ms=duration_ms,
        target_chapter_ms=target_chapter_ms,
    )
    if model_provider is None or not chapters:
        return chapters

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
    prompt_lines = [
        f"Chapter {i} [{c.start_ms}ms-{c.end_ms}ms]: {c.summary}"
        for i, c in enumerate(chapters)
    ]
    try:
        result = await model_provider.generate_structured(
            prompt="Summarize each video chapter concisely:\n" + "\n".join(prompt_lines),
            schema=schema,
            system_prompt="Return concise chapter titles, summaries, and keywords.",
        )
        enriched = {
            int(item["index"]): item
            for item in result.get("chapters", [])
            if isinstance(item, dict) and "index" in item
        }
        updated: list[SemanticChapter] = []
        for idx, ch in enumerate(chapters):
            item = enriched.get(idx)
            if item:
                updated.append(
                    ch.model_copy(
                        update={
                            "title": str(item.get("title") or ch.title)[:500],
                            "summary": str(item.get("summary") or ch.summary),
                            "keywords": [str(k) for k in (item.get("keywords") or ch.keywords)][:8],
                        }
                    )
                )
            else:
                updated.append(ch)
        return updated
    except Exception:
        return chapters
