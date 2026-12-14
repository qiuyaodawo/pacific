from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import UUID

from app.domain.models import TranscriptSegment

_TAG_RE = re.compile(r"<[^>]+>")
_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,](\d{3})"
)


def _parse_timestamp_ms(ts: str) -> int:
    match = _TIME_RE.search(ts.strip())
    if not match:
        raise ValueError(f"Invalid subtitle timestamp: {ts!r}")
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    millis = int(match.group(4))
    return ((hours * 3600) + (minutes * 60) + seconds) * 1000 + millis


def _clean_text(raw: str) -> str:
    no_tags = _TAG_RE.sub("", raw)
    return " ".join(no_tags.split()).strip()


def parse_vtt(text: str, media_id: UUID) -> list[TranscriptSegment]:
    """Parse WebVTT (.vtt) content into TranscriptSegments."""
    segments: list[TranscriptSegment] = []
    blocks = re.split(r"\r?\n\r?\n+", text.strip())
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        if lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        arrow_idx = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if arrow_idx is None:
            continue
        time_line = lines[arrow_idx]
        parts = time_line.split("-->")
        if len(parts) < 2:
            continue
        start_ms = _parse_timestamp_ms(parts[0])
        end_ms = max(start_ms, _parse_timestamp_ms(parts[1].split()[0]))
        content = _clean_text(" ".join(lines[arrow_idx + 1 :]))
        if content:
            segments.append(
                TranscriptSegment(
                    media_id=media_id,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    content=content,
                )
            )
    return segments


def parse_srt(text: str, media_id: UUID) -> list[TranscriptSegment]:
    """Parse SubRip (.srt) content into TranscriptSegments."""
    segments: list[TranscriptSegment] = []
    blocks = re.split(r"\r?\n\r?\n+", text.strip())
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        arrow_idx = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if arrow_idx is None:
            continue
        parts = lines[arrow_idx].split("-->")
        if len(parts) < 2:
            continue
        start_ms = _parse_timestamp_ms(parts[0])
        end_ms = max(start_ms, _parse_timestamp_ms(parts[1].split()[0]))
        content = _clean_text(" ".join(lines[arrow_idx + 1 :]))
        if content:
            segments.append(
                TranscriptSegment(
                    media_id=media_id,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    content=content,
                )
            )
    return segments


def parse_json3(text: str, media_id: UUID) -> list[TranscriptSegment]:
    """Parse YouTube JSON3 (.json3) subtitle payload into TranscriptSegments."""
    payload = json.loads(text)
    events = payload.get("events", [])
    segments: list[TranscriptSegment] = []
    for ev in events:
        if "tStartMs" not in ev or "segs" not in ev:
            continue
        start_ms = int(ev["tStartMs"])
        duration_ms = int(ev.get("dDurationMs", 0))
        end_ms = max(start_ms, start_ms + duration_ms)
        raw_text = "".join(str(seg.get("utf8", "")) for seg in ev.get("segs", []))
        content = _clean_text(raw_text)
        if content:
            segments.append(
                TranscriptSegment(
                    media_id=media_id,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    content=content,
                )
            )
    return segments


def parse_subtitle_file(path: Path, media_id: UUID) -> list[TranscriptSegment]:
    """Dispatch subtitle parsing by file extension (.vtt, .srt, .json3)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()
    if suffix == ".vtt":
        return parse_vtt(text, media_id)
    if suffix == ".srt":
        return parse_srt(text, media_id)
    if suffix == ".json3":
        return parse_json3(text, media_id)
    raise ValueError(f"Unsupported subtitle format: {suffix!r}")
