from __future__ import annotations

import asyncio
import json
from pathlib import Path


async def probe_duration_ms(file_path: Path) -> int:
    """Return media duration in milliseconds via ffprobe."""
    if not file_path.exists():
        raise FileNotFoundError(f"Audio/media file not found: {file_path}")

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
        err = stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"ffprobe failed for {file_path}: {err or proc.returncode}")

    info = json.loads(stdout.decode("utf-8", errors="replace") or "{}")
    fmt = info.get("format", {})
    if fmt.get("duration") is not None:
        return max(0, int(round(float(fmt["duration"]) * 1000)))
    for stream in info.get("streams", []):
        if stream.get("duration") is not None:
            return max(0, int(round(float(stream["duration"]) * 1000)))
    return 0
