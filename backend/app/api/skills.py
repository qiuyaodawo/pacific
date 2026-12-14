from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ContainerDep

router = APIRouter(prefix="/skills", tags=["skills"])


@router.get("")
async def list_skills(container: ContainerDep) -> list[dict]:
    return [m.model_dump(mode="json") for m in container.skill_registry.list_manifests()]


@router.post("/reload")
async def reload_skills(container: ContainerDep) -> dict:
    manifests = container.skill_registry.reload()
    return {
        "reloaded": len(manifests),
        "skills": [m.model_dump(mode="json") for m in manifests],
    }
