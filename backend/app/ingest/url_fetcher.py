from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yt_dlp


@dataclass(frozen=True)
class UrlFetchResult:
    title: str
    duration_ms: int
    media_path: Path
    subtitle_path: Path | None
    webpage_url: str
    metadata: dict[str, Any] = field(default_factory=dict)


class UrlFetcher:
    """Downloads remote video/audio and native subtitles using yt-dlp."""

    def __init__(self, download_dir: Path) -> None:
        self._download_dir = download_dir.resolve()
        self._download_dir.mkdir(parents=True, exist_ok=True)

    def _fetch_sync(self, url: str, target_dir: Path, title_override: str | None) -> UrlFetchResult:
        target_dir.mkdir(parents=True, exist_ok=True)
        outtmpl = str(target_dir / "%(id)s.%(ext)s")
        ydl_opts: dict[str, Any] = {
            "outtmpl": outtmpl,
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "merge_output_format": "mp4",
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitlesformat": "vtt/srt/json3/best",
            "subtitleslangs": ["en", "zh-Hans", "zh", "ja"],
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            prepared = Path(ydl.prepare_filename(info))

        # Locate downloaded media file (handle merge_output_format .mp4)
        media_path = prepared
        if not media_path.exists():
            mp4_candidate = prepared.with_suffix(".mp4")
            if mp4_candidate.exists():
                media_path = mp4_candidate
            else:
                candidates = [
                    p
                    for p in target_dir.iterdir()
                    if p.is_file() and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".m4a", ".mp3"}
                ]
                if not candidates:
                    raise FileNotFoundError(f"yt-dlp did not produce a media file in {target_dir}")
                media_path = candidates[0]

        subtitle_path: Path | None = None
        for ext in (".vtt", ".srt", ".json3"):
            sub_candidates = sorted(target_dir.glob(f"*{ext}"))
            if sub_candidates:
                subtitle_path = sub_candidates[0]
                break

        duration_sec = float(info.get("duration") or 0.0)
        title = title_override or str(info.get("title") or media_path.stem)
        return UrlFetchResult(
            title=title,
            duration_ms=max(0, int(round(duration_sec * 1000))),
            media_path=media_path,
            subtitle_path=subtitle_path,
            webpage_url=str(info.get("webpage_url") or url),
            metadata={
                "extractor": info.get("extractor"),
                "uploader": info.get("uploader"),
                "channel": info.get("channel"),
                "remote_id": info.get("id"),
            },
        )

    async def fetch(
        self,
        url: str,
        subdir: str,
        title_override: str | None = None,
    ) -> UrlFetchResult:
        target_dir = self._download_dir / subdir
        return await asyncio.to_thread(self._fetch_sync, url, target_dir, title_override)
