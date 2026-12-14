from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ContainerDep

router = APIRouter(tags=["providers"])


@router.get("/runtimes")
async def list_runtimes(container: ContainerDep) -> dict:
    items = []
    for key, adapter in container.runtimes.items():
        available, reason = adapter.is_available()
        items.append(
            {
                "id": key,
                "name": adapter.name,
                "available": available,
                "reason": reason,
            }
        )
    return {"runtimes": items}


@router.get("/retrievers")
async def list_retrievers(container: ContainerDep) -> dict:
    items = [
        {
            "id": key,
            "name": retriever.name,
            "description": retriever.description,
        }
        for key, retriever in container.retrievers.items()
    ]
    return {"retrievers": items}
