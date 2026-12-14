from __future__ import annotations

import asyncio
from pathlib import Path


class LocalFSStorageProvider:
    """Local filesystem implementation of StorageProvider with path-traversal protection."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir.resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    def _safe_resolve(self, relative_path: str) -> Path:
        cleaned = relative_path.lstrip("/\\")
        target = (self._base_dir / cleaned).resolve()
        try:
            target.relative_to(self._base_dir)
        except ValueError as exc:
            raise ValueError(
                f"Path {relative_path!r} escapes storage root {self._base_dir}"
            ) from exc
        return target

    async def save_bytes(self, relative_path: str, data: bytes) -> str:
        target = self._safe_resolve(relative_path)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        await asyncio.to_thread(_write)
        return target.relative_to(self._base_dir).as_posix()

    async def resolve_path(self, relative_path: str) -> Path:
        return self._safe_resolve(relative_path)

    async def read_bytes(self, relative_path: str) -> bytes:
        target = self._safe_resolve(relative_path)
        return await asyncio.to_thread(target.read_bytes)
