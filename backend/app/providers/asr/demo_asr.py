from __future__ import annotations

from pathlib import Path
from uuid import UUID

from app.domain.models import TranscriptSegment
from app.providers.asr._probe import probe_duration_ms


class DemoASRProvider:
    """Deterministic zero-credit ASR provider using real ffprobe duration + media title."""

    id: str = "demo"

    def __init__(self, segment_duration_ms: int = 10_000) -> None:
        self._segment_duration_ms = max(1000, segment_duration_ms)

    async def transcribe(self, audio_path: Path, media_id: UUID) -> list[TranscriptSegment]:
        duration_ms = 30_000
        if audio_path.exists():
            try:
                probed = await probe_duration_ms(audio_path)
                if probed > 0:
                    duration_ms = probed
            except RuntimeError:
                duration_ms = 30_000

        title = audio_path.stem.replace("_", " ").replace("-", " ").strip() or "media clip"
        segments: list[TranscriptSegment] = []
        cursor = 0
        idx = 1
        while cursor < duration_ms:
            end_ms = min(duration_ms, cursor + self._segment_duration_ms)
            segments.append(
                TranscriptSegment(
                    media_id=media_id,
                    start_ms=cursor,
                    end_ms=end_ms,
                    speaker="Speaker 1",
                    content=(
                        f"[{idx}] Overview of {title} from {cursor // 1000}s to {end_ms // 1000}s: "
                        f"discussing core architecture, timeline evidence, and key findings."
                    ),
                )
            )
            cursor = end_ms
            idx += 1
        return segments
