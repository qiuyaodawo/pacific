from __future__ import annotations

import asyncio
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import imagehash
from PIL import Image

from app.core.protocols import StorageProvider
from app.domain.models import KeyframeInfo

_PTS_TIME_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")


@dataclass(frozen=True)
class CandidateFrame:
    timestamp_ms: int
    dhash_hex: str
    scene_score: float
    path: Path


def dhash_hamming_distance(hash_a: str, hash_b: str) -> int:
    """Compute Hamming distance between two hex dhash strings."""
    if not hash_a or not hash_b:
        return 64
    return (int(hash_a, 16) ^ int(hash_b, 16)).bit_count()


def deduplicate_dhash_frames(
    candidates: list[CandidateFrame],
    dhash_threshold: int = 6,
) -> list[CandidateFrame]:
    """Keep first frame and drop consecutive frames within dhash Hamming threshold."""
    if not candidates:
        return []
    ordered = sorted(candidates, key=lambda c: c.timestamp_ms)
    kept: list[CandidateFrame] = [ordered[0]]
    for cand in ordered[1:]:
        if dhash_hamming_distance(kept[-1].dhash_hex, cand.dhash_hex) > dhash_threshold:
            kept.append(cand)
    return kept


def _compute_dhash_hex(image_path: Path) -> str:
    with Image.open(image_path) as img:
        return str(imagehash.dhash(img))


async def _run_ffmpeg_scene_extract(
    media_path: Path,
    tmp_dir: Path,
    scene_threshold: float,
) -> list[tuple[int, float, Path]]:
    pattern = str(tmp_dir / "scene_%05d.jpg")
    vf_filter = f"select='gt(scene,{scene_threshold})',showinfo"
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-y",
        "-i",
        str(media_path),
        "-vf",
        vf_filter,
        "-vsync",
        "vfr",
        "-q:v",
        "3",
        pattern,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        return []

    stderr_text = stderr.decode("utf-8", errors="replace")
    timestamps_ms: list[int] = []
    for line in stderr_text.splitlines():
        if "showinfo" in line and "pts_time:" in line:
            match = _PTS_TIME_RE.search(line)
            if match:
                timestamps_ms.append(max(0, int(round(float(match.group(1)) * 1000))))

    files = sorted(tmp_dir.glob("scene_*.jpg"))
    results: list[tuple[int, float, Path]] = []
    for idx, fpath in enumerate(files):
        ts = timestamps_ms[idx] if idx < len(timestamps_ms) else idx * 1000
        results.append((ts, scene_threshold, fpath))
    return results


async def _run_ffmpeg_interval_extract(
    media_path: Path,
    tmp_dir: Path,
    interval_sec: int,
) -> list[tuple[int, float, Path]]:
    pattern = str(tmp_dir / "interval_%05d.jpg")
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-y",
        "-i",
        str(media_path),
        "-vf",
        f"fps=1/{max(1, interval_sec)}",
        "-q:v",
        "3",
        pattern,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, _ = await proc.communicate()
    files = sorted(tmp_dir.glob("interval_*.jpg"))
    results: list[tuple[int, float, Path]] = []
    for idx, fpath in enumerate(files):
        results.append((idx * interval_sec * 1000, 0.0, fpath))
    return results


async def extract_keyframes(
    media_path: Path,
    media_id: UUID,
    output_dir: Path,
    duration_ms: int,
    storage: StorageProvider | None = None,
    scene_threshold: float = 0.3,
    fallback_interval_sec: int = 30,
    dhash_threshold: int = 6,
) -> list[KeyframeInfo]:
    """Extract scene-change + 30s fallback keyframes, deduplicate via dhash, and save JPEGs."""
    if not media_path.exists():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    with tempfile.TemporaryDirectory(prefix="pacific_kf_") as tmp:
        tmp_dir = Path(tmp)
        raw_frames = await _run_ffmpeg_scene_extract(media_path, tmp_dir, scene_threshold)
        if not raw_frames:
            raw_frames = await _run_ffmpeg_interval_extract(
                media_path, tmp_dir, fallback_interval_sec
            )

        # Ensure at least one frame at t=0 if video has frames but filters produced none
        if not raw_frames and duration_ms >= 0:
            first_frame = tmp_dir / "first.jpg"
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg",
                "-y",
                "-i",
                str(media_path),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(first_frame),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await proc.communicate()
            if first_frame.exists():
                raw_frames = [(0, 0.0, first_frame)]

        candidates: list[CandidateFrame] = []
        for ts_ms, score, fpath in raw_frames:
            dhash_hex = await asyncio.to_thread(_compute_dhash_hex, fpath)
            candidates.append(
                CandidateFrame(
                    timestamp_ms=min(ts_ms, max(0, duration_ms)) if duration_ms > 0 else ts_ms,
                    dhash_hex=dhash_hex,
                    scene_score=score,
                    path=fpath,
                )
            )

        deduped = deduplicate_dhash_frames(candidates, dhash_threshold=dhash_threshold)
        output_dir.mkdir(parents=True, exist_ok=True)
        keyframes: list[KeyframeInfo] = []

        for idx, cand in enumerate(deduped):
            filename = f"kf_{idx:04d}_{cand.timestamp_ms}ms.jpg"
            data = await asyncio.to_thread(cand.path.read_bytes)
            if storage is not None:
                rel_path = f"keyframes/{media_id}/{filename}"
                stored_path = await storage.save_bytes(rel_path, data)
            else:
                dest = output_dir / filename
                await asyncio.to_thread(dest.write_bytes, data)
                stored_path = str(dest)

            keyframes.append(
                KeyframeInfo(
                    media_id=media_id,
                    timestamp_ms=cand.timestamp_ms,
                    thumb_path=stored_path,
                    dhash=cand.dhash_hex,
                    scene_score=cand.scene_score,
                )
            )
        return keyframes
