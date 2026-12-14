from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.domain.models import MediaAsset
from app.ingest.media_probe import compute_content_hash

router = APIRouter(tags=["media"])


class ImportLocalMediaBody(BaseModel):
    file_path: str
    title: str | None = None


class ImportUrlMediaBody(BaseModel):
    url: str
    title: str | None = None


@router.post("/workspaces/{workspace_id}/media/local", status_code=202)
async def import_local_media(
    workspace_id: UUID,
    body: ImportLocalMediaBody,
    container: ContainerDep,
) -> dict:
    ws = await container.repo.get_workspace(workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    path = Path(body.file_path).expanduser()
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=400, detail=f"Local file not found: {body.file_path}")

    content_hash = await asyncio.to_thread(compute_content_hash, path)
    existing = await container.repo.get_media_by_hash(workspace_id, content_hash)
    if existing is not None:
        if existing.ingest_status in ("ready", "parsing"):
            return existing.model_dump(mode="json")
        asset = existing
    else:
        asset = await container.repo.create_media_asset(
            MediaAsset(
                id=uuid4(),
                workspace_id=workspace_id,
                source_type="local_file",
                source_uri=str(path.resolve()),
                content_hash=content_hash,
                title=body.title or path.stem,
                ingest_status="pending",
            )
        )

    await container.job_queue.enqueue(
        job_type="ingest",
        idempotency_key=f"ingest:{workspace_id}:{content_hash}",
        payload={
            "source_type": "local_file",
            "workspace_id": str(workspace_id),
            "media_id": str(asset.id),
            "file_path": str(path.resolve()),
            "title": asset.title,
        },
    )
    return asset.model_dump(mode="json")


@router.post("/workspaces/{workspace_id}/media/url", status_code=202)
async def import_url_media(
    workspace_id: UUID,
    body: ImportUrlMediaBody,
    container: ContainerDep,
) -> dict:
    ws = await container.repo.get_workspace(workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")

    import hashlib

    url_hash = hashlib.sha256(body.url.strip().encode("utf-8")).hexdigest()
    existing = await container.repo.get_media_by_hash(workspace_id, url_hash)
    if existing is not None:
        return existing.model_dump(mode="json")

    asset = await container.repo.create_media_asset(
        MediaAsset(
            id=uuid4(),
            workspace_id=workspace_id,
            source_type="url",
            source_uri=body.url.strip(),
            content_hash=url_hash,
            title=body.title or body.url.strip(),
            ingest_status="pending",
        )
    )
    await container.job_queue.enqueue(
        job_type="ingest",
        idempotency_key=f"ingest-url:{workspace_id}:{url_hash}",
        payload={
            "source_type": "url",
            "workspace_id": str(workspace_id),
            "media_id": str(asset.id),
            "url": body.url.strip(),
            "title": body.title,
        },
    )
    return asset.model_dump(mode="json")


@router.get("/media/{media_id}")
async def get_media_detail(
    media_id: UUID,
    container: ContainerDep,
) -> dict:
    media = await container.repo.get_media(media_id)
    if media is None:
        raise HTTPException(status_code=404, detail="Media not found")
    chapters = await container.repo.get_chapters(media_id)
    keyframes = await container.repo.list_keyframes(media_id)
    transcript_count = await container.repo.count_transcript_segments(media_id)
    data = media.model_dump(mode="json")
    data["chapters"] = [c.model_dump(mode="json") for c in chapters]
    data["keyframes"] = [k.model_dump(mode="json") for k in keyframes]
    data["transcript_count"] = transcript_count
    return data


@router.get("/media/{media_id}/chapters")
async def get_media_chapters(
    media_id: UUID,
    container: ContainerDep,
) -> list[dict]:
    chapters = await container.repo.get_chapters(media_id)
    return [c.model_dump(mode="json") for c in chapters]


@router.get("/media/{media_id}/keyframes")
async def get_media_keyframes(
    media_id: UUID,
    container: ContainerDep,
) -> list[dict]:
    keyframes = await container.repo.list_keyframes(media_id)
    return [k.model_dump(mode="json") for k in keyframes]


@router.get("/media/{media_id}/transcript")
async def get_media_transcript(
    media_id: UUID,
    container: ContainerDep,
    start_ms: int = Query(default=0, ge=0),
    end_ms: int = Query(default=60000, ge=0),
) -> list[dict]:
    segments = await container.repo.get_transcript_range(media_id, start_ms, end_ms)
    return [s.model_dump(mode="json") for s in segments]


@router.get("/media/{media_id}/stream")
async def stream_media(
    media_id: UUID,
    request: Request,
    container: ContainerDep,
) -> Response:
    media = await container.repo.get_media(media_id)
    if media is None:
        raise HTTPException(status_code=404, detail="Media not found")

    local_path = Path(str(media.metadata.get("local_path") or media.source_uri))
    if not local_path.exists() or not local_path.is_file():
        raise HTTPException(status_code=404, detail="Media file not available on disk")

    file_size = local_path.stat().st_size
    content_type = mimetypes.guess_type(local_path.name)[0] or "video/mp4"
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path=local_path,
            media_type=content_type,
            headers={"Accept-Ranges": "bytes"},
        )

    if not range_header.startswith("bytes="):
        raise HTTPException(status_code=416, detail="Invalid Range header")

    spec = range_header[6:].split(",")[0].strip()
    start_str, _, end_str = spec.partition("-")
    try:
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else min(file_size - 1, start + 1024 * 1024 - 1)
    except ValueError as exc:
        raise HTTPException(status_code=416, detail="Malformed Range bytes") from exc

    if start >= file_size or end < start or start < 0:
        raise HTTPException(
            status_code=416,
            detail="Requested range not satisfiable",
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    end = min(end, file_size - 1)
    chunk_len = end - start + 1

    def iter_file():
        with local_path.open("rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = f.read(min(65536, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    return StreamingResponse(
        iter_file(),
        status_code=206,
        media_type=content_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(chunk_len),
        },
    )


@router.get("/media/{media_id}/keyframes/{filename}")
@router.get("/media/{media_id}/frames/{filename}")
async def get_keyframe_image(
    media_id: UUID,
    filename: str,
    container: ContainerDep,
) -> FileResponse:
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    for subdir in ("keyframes", "vision_frames"):
        candidate = await container.storage.resolve_path(f"{subdir}/{media_id}/{filename}")
        if candidate.exists() and candidate.is_file():
            return FileResponse(path=candidate, media_type="image/jpeg")

    raise HTTPException(status_code=404, detail="Keyframe image not found")
