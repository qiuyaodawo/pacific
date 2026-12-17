from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ContainerDep

router = APIRouter(tags=["providers"])


@router.get("/runtimes")
async def list_runtimes(container: ContainerDep) -> dict:
    items = []
    for key, adapter in container.runtimes.items():
        available, reason = adapter.is_available()
        list_models_fn = getattr(adapter, "list_models", None)
        default_model_fn = getattr(adapter, "default_model", None)
        items.append(
            {
                "id": key,
                "name": adapter.name,
                "available": available,
                "reason": reason,
                "models": list_models_fn() if callable(list_models_fn) else [],
                "default_model": default_model_fn() if callable(default_model_fn) else None,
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
