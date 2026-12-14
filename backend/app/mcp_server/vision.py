from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
from typing import Any
from uuid import UUID

from app.core.config import get_settings
from app.core.protocols import ModelProvider, StorageProvider, TimelineRepository
from app.domain.models import VisualObservation

logger = logging.getLogger(__name__)


def _compute_sample_timestamps(start_ms: int, end_ms: int, count: int) -> list[int]:
    if count <= 1 or end_ms <= start_ms:
        return [max(0, start_ms)]
    step = (end_ms - start_ms) / (count + 1)
    return [max(0, int(round(start_ms + step * (i + 1)))) for i in range(count)]


class VisionInspector:
    """Agentic Vision: extracts up to 6 HD frames on-demand, caches observations, and calls VLM."""

    MAX_FRAMES_CAP = 6

    def __init__(
        self,
        repo: TimelineRepository,
        model_provider: ModelProvider,
        storage: StorageProvider | None = None,
        frames_dir: Path | None = None,
    ) -> None:
        self.repo = repo
        self.model_provider = model_provider
        self.storage = storage
        self.frames_dir = frames_dir or (get_settings().pacific_storage_dir / "vision_frames")

    async def _extract_frame_ffmpeg(
        self, source_uri: str, timestamp_ms: int, output_path: Path
    ) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        sec = max(0.0, timestamp_ms / 1000.0)
        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            f"{sec:.3f}",
            "-i",
            source_uri,
            "-vframes",
            "1",
            "-q:v",
            "2",
            str(output_path),
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0 or not output_path.exists():
            err_msg = stderr.decode("utf-8", errors="replace")[-400:]
            raise RuntimeError(
                f"FFmpeg frame extraction failed at {timestamp_ms}ms for {source_uri}: {err_msg}"
            )
        return output_path

    async def inspect_frames(
        self,
        media_id: UUID,
        start_ms: int,
        end_ms: int,
        question: str,
        max_frames: int = 4,
    ) -> dict[str, Any]:
        effective_max = max(1, min(max_frames, self.MAX_FRAMES_CAP))
        normalized_q = question.strip()
        q_hash = hashlib.sha256(
            f"{normalized_q.lower()}:{effective_max}".encode()
        ).hexdigest()[:16]

        cached = await self.repo.get_cached_visual_observation(
            media_id=media_id,
            start_ms=start_ms,
            end_ms=end_ms,
            question_hash=q_hash,
        )
        if cached is not None:
            timestamps = _compute_sample_timestamps(
                start_ms, end_ms, max(1, len(cached.frame_paths))
            )
            frames = [
                {
                    "timestamp_ms": timestamps[i] if i < len(timestamps) else start_ms,
                    "url": f"/api/media/{media_id}/frames/{Path(p).name}",
                }
                for i, p in enumerate(cached.frame_paths)
            ]
            return {
                "observation": cached.observation_text,
                "frames": frames,
                "cached": True,
            }

        media = await self.repo.get_media(media_id)
        if media is None:
            raise ValueError(f"MediaAsset '{media_id}' not found.")

        clamped_start = max(0, start_ms)
        clamped_end = min(media.duration_ms, end_ms) if media.duration_ms > 0 else end_ms
        if clamped_end < clamped_start:
            clamped_end = clamped_start

        timestamps = _compute_sample_timestamps(clamped_start, clamped_end, effective_max)
        extracted_paths: list[Path] = []
        stored_rel_paths: list[str] = []

        source_path = str(media.metadata.get("local_path") or media.source_uri)
        for idx, ts_ms in enumerate(timestamps):
            filename = f"v_{q_hash}_{idx}_{ts_ms}ms.jpg"
            if self.storage is not None:
                rel_path = f"vision_frames/{media_id}/{filename}"
                target_path = await self.storage.resolve_path(rel_path)
            else:
                rel_path = filename
                target_path = self.frames_dir / str(media_id) / filename

            await self._extract_frame_ffmpeg(source_path, ts_ms, target_path)
            extracted_paths.append(target_path)
            stored_rel_paths.append(rel_path)

        observation_text = await self.model_provider.inspect_images(
            image_paths=extracted_paths,
            question=normalized_q,
            timestamps_ms=timestamps,
        )

        obs = VisualObservation(
            media_id=media_id,
            start_ms=clamped_start,
            end_ms=clamped_end,
            question_hash=q_hash,
            observation_text=observation_text,
            frame_paths=stored_rel_paths,
        )
        await self.repo.save_visual_observation(obs)

        frames = [
            {
                "timestamp_ms": timestamps[i],
                "url": f"/api/media/{media_id}/frames/{Path(p).name}",
            }
            for i, p in enumerate(stored_rel_paths)
        ]
        return {
            "observation": observation_text,
            "frames": frames,
            "cached": False,
        }
