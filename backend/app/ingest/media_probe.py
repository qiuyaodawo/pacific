from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

FULL_HASH_THRESHOLD_BYTES = 128 * 1024 * 1024
SAMPLE_CHUNK_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class MediaProbeResult:
    duration_ms: int
    width: int | None
    height: int | None
    has_audio: bool
    has_video: bool
    codec: str | None
    file_size: int
    content_hash: str


def compute_content_hash(file_path: Path) -> str:
    """Compute a deterministic SHA-256 hash (full streaming <=128MB, sampled+size >128MB)."""
    size = file_path.stat().st_size
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        if size <= FULL_HASH_THRESHOLD_BYTES:
            while chunk := f.read(1024 * 1024):
                hasher.update(chunk)
        else:
            hasher.update(str(size).encode("utf-8"))
            hasher.update(f.read(SAMPLE_CHUNK_BYTES))
            mid = max(0, (size // 2) - (SAMPLE_CHUNK_BYTES // 2))
            f.seek(mid)
            hasher.update(f.read(SAMPLE_CHUNK_BYTES))
            tail = max(0, size - SAMPLE_CHUNK_BYTES)
            f.seek(tail)
            hasher.update(f.read(SAMPLE_CHUNK_BYTES))
    return hasher.hexdigest()


async def probe_media(file_path: Path) -> MediaProbeResult:
    """Extract duration, stream metadata, and content_hash using ffprobe."""
    if not file_path.exists():
        raise FileNotFoundError(f"Media file not found: {file_path}")

    file_size = file_path.stat().st_size
    content_hash = await asyncio.to_thread(compute_content_hash, file_path)

    proc = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"ffprobe failed for {file_path}: {err_msg or proc.returncode}")

    info = json.loads(stdout.decode("utf-8", errors="replace") or "{}")
    fmt = info.get("format", {})
    streams = info.get("streams", [])

    duration_sec = 0.0
    if fmt.get("duration") is not None:
        duration_sec = float(fmt["duration"])

    width: int | None = None
    height: int | None = None
    codec: str | None = None
    has_audio = False
    has_video = False

    for stream in streams:
        stype = stream.get("codec_type")
        if stype == "video" and not has_video:
            has_video = True
            width = stream.get("width")
            height = stream.get("height")
            codec = stream.get("codec_name")
            if duration_sec == 0.0 and stream.get("duration") is not None:
                duration_sec = float(stream["duration"])
        elif stype == "audio":
            has_audio = True
            if codec is None:
                codec = stream.get("codec_name")
            if duration_sec == 0.0 and stream.get("duration") is not None:
                duration_sec = float(stream["duration"])

    duration_ms = max(0, int(round(duration_sec * 1000)))
    return MediaProbeResult(
        duration_ms=duration_ms,
        width=width,
        height=height,
        has_audio=has_audio,
        has_video=has_video,
        codec=codec,
        file_size=file_size,
        content_hash=content_hash,
    )
