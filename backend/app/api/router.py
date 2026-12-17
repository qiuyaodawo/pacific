from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.api.deps import ContainerDep
from app.api.media import router as media_router
from app.api.providers import router as providers_router
from app.api.sessions import router as sessions_router
from app.api.skills import router as skills_router
from app.api.workspaces import router as workspaces_router

api_router = APIRouter(prefix="/api")


@api_router.get("/health")
async def health(container: ContainerDep) -> dict:
    db_status = "ok"
    try:
        async with container.engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "degraded"

    return {
        "status": "ok",
        "database": db_status,
        "version": "0.1.0",
        "default_runtime": "native_python",
        "default_retriever": "pg_hierarchical_hybrid",
    }


api_router.include_router(workspaces_router)
api_router.include_router(media_router)
api_router.include_router(skills_router)
api_router.include_router(providers_router)
api_router.include_router(sessions_router)
