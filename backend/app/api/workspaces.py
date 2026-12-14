from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.deps import ContainerDep

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class CreateWorkspaceBody(BaseModel):
    name: str
    description: str | None = None


@router.get("")
async def list_workspaces(container: ContainerDep) -> list[dict]:
    items = await container.repo.list_workspaces()
    return [w.model_dump(mode="json") for w in items]


@router.post("", status_code=201)
async def create_workspace(
    body: CreateWorkspaceBody,
    container: ContainerDep,
) -> dict:
    ws = await container.repo.create_workspace(name=body.name, description=body.description)
    return ws.model_dump(mode="json")


@router.get("/{workspace_id}")
async def get_workspace_detail(
    workspace_id: UUID,
    container: ContainerDep,
) -> dict:
    ws = await container.repo.get_workspace(workspace_id)
    if ws is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    media_assets = await container.repo.list_media(workspace_id)
    sessions = await container.repo.list_sessions(workspace_id)
    data = ws.model_dump(mode="json")
    data["media_assets"] = [m.model_dump(mode="json") for m in media_assets]
    data["sessions"] = sessions
    return data
