from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.domain.models import RuntimeRequest, SelectedRange

router = APIRouter(tags=["sessions"])


class CreateSessionBody(BaseModel):
    title: str | None = None
    runtime_adapter: str = "native_python"
    retriever_strategy: str = "pg_hierarchical_hybrid"


class TurnBody(BaseModel):
    user_message: str
    skill_id: str | None = None
    selected_range: SelectedRange | None = None
    runtime_adapter: str | None = None
    retriever_strategy: str | None = None
    model: str | None = None
    hitl_confirm: bool = False


class ResumeBody(BaseModel):
    thread_id: str
    approved_plan: list[str] | None = None


class ExportArtifactBody(BaseModel):
    exporter: str = "markdown_with_frames"


@router.post("/workspaces/{workspace_id}/sessions", status_code=201)
async def create_session(
    workspace_id: UUID,
    body: CreateSessionBody,
    container: ContainerDep,
) -> dict:
    ws = await container.repo.get_workspace(workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return await container.repo.create_session(
        workspace_id=workspace_id,
        title=body.title,
        runtime_adapter=body.runtime_adapter,
        retriever_strategy=body.retriever_strategy,
    )


@router.get("/sessions/{session_id}")
async def get_session(
    session_id: UUID,
    container: ContainerDep,
) -> dict:
    detail = await container.repo.get_session_with_messages(session_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return detail


@router.post("/sessions/{session_id}/turns")
async def run_turn(
    session_id: UUID,
    body: TurnBody,
    container: ContainerDep,
) -> StreamingResponse:
    session_detail = await container.repo.get_session_with_messages(session_id)
    if session_detail is None:
        raise HTTPException(status_code=404, detail="Session not found")

    workspace_id = UUID(str(session_detail["workspace_id"]))
    runtime_key = body.runtime_adapter or session_detail["runtime_adapter"] or "native_python"
    retriever_key = (
        body.retriever_strategy or session_detail["retriever_strategy"] or "pg_hierarchical_hybrid"
    )

    try:
        adapter = container.runtimes.get(runtime_key)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await container.repo.append_message(
        session_id=session_id,
        role="user",
        content=body.user_message,
        events_json=[
            {
                "skill_id": body.skill_id,
                "selected_range": body.selected_range.model_dump(mode="json")
                if body.selected_range
                else None,
            }
        ]
        if (body.skill_id or body.selected_range)
        else None,
    )

    req = RuntimeRequest(
        session_id=session_id,
        workspace_id=workspace_id,
        user_message=body.user_message,
        skill_id=body.skill_id,
        selected_range=body.selected_range,
        retriever_strategy=retriever_key,
        model=body.model,
        hitl_confirm=body.hitl_confirm,
    )

    async def event_stream():
        assistant_chunks: list[str] = []
        collected_events: list[dict] = []
        async for ev in adapter.stream_turn(req):
            if ev.event_type == "text_delta":
                delta = str(ev.payload.get("delta", ""))
                if delta:
                    assistant_chunks.append(delta)
            else:
                collected_events.append(ev.model_dump(mode="json"))
            payload_json = json.dumps(ev.model_dump(mode="json"), ensure_ascii=False)
            yield f"event: {ev.event_type}\ndata: {payload_json}\n\n"

        if assistant_chunks or collected_events:
            await container.repo.append_message(
                session_id=session_id,
                role="assistant",
                content="".join(assistant_chunks),
                events_json=collected_events,
            )

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/sessions/{session_id}/resume")
async def resume_turn(
    session_id: UUID,
    body: ResumeBody,
    container: ContainerDep,
) -> StreamingResponse:
    session_detail = await container.repo.get_session_with_messages(session_id)
    if session_detail is None:
        raise HTTPException(status_code=404, detail="Session not found")

    runtime_key = session_detail["runtime_adapter"] or "native_python"
    adapter = container.runtimes.get(runtime_key)

    async def event_stream():
        assistant_chunks: list[str] = []
        collected_events: list[dict] = []
        async for ev in adapter.resume(
            thread_id=body.thread_id,
            session_id=session_id,
            approved_plan=body.approved_plan,
        ):
            if ev.event_type == "text_delta":
                delta = str(ev.payload.get("delta", ""))
                if delta:
                    assistant_chunks.append(delta)
            else:
                collected_events.append(ev.model_dump(mode="json"))
            payload_json = json.dumps(ev.model_dump(mode="json"), ensure_ascii=False)
            yield f"event: {ev.event_type}\ndata: {payload_json}\n\n"

        if assistant_chunks or collected_events:
            await container.repo.append_message(
                session_id=session_id,
                role="assistant",
                content="".join(assistant_chunks),
                events_json=collected_events,
            )

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/artifacts/{artifact_id}")
async def get_artifact(
    artifact_id: UUID,
    container: ContainerDep,
) -> dict:
    artifact = await container.repo.get_artifact(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return artifact.model_dump(mode="json")


@router.post("/artifacts/{artifact_id}/export")
async def export_artifact(
    artifact_id: UUID,
    body: ExportArtifactBody,
    container: ContainerDep,
) -> dict:
    artifact = await container.repo.get_artifact(artifact_id)
    if artifact is None:
        raise HTTPException(status_code=404, detail="Artifact not found")

    try:
        exporter = container.exporters.get(body.exporter)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    media_map = {}
    for citation in artifact.citations_json:
        raw_mid = citation.get("media_id")
        if raw_mid:
            try:
                mid = UUID(str(raw_mid))
                if mid not in media_map:
                    m = await container.repo.get_media(mid)
                    if m is not None:
                        media_map[mid] = m
            except ValueError:
                pass

    filename, content = exporter.export(artifact, media_map=media_map)
    return {
        "filename": filename,
        "mime_type": exporter.mime_type,
        "content": content,
    }
