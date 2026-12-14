from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request

from app.core.config import Settings
from app.core.protocols import (
    AgentRuntimeAdapter,
    ASRProvider,
    ExporterPlugin,
    ModelProvider,
    RetrieverProvider,
    StorageProvider,
)
from app.core.registry import PluginRegistry
from app.db.job_queue import JobWorker, PGJobQueue
from app.db.repository import SQLAlchemyTimelineRepository
from app.ingest.pipeline import IngestPipeline
from app.mcp_server.tools import PacificToolbox
from app.skills.registry import SkillRegistry


@dataclass
class AppContainer:
    settings: Settings
    engine: Any
    repo: SQLAlchemyTimelineRepository
    job_queue: PGJobQueue
    job_worker: JobWorker
    storage: StorageProvider
    asr_provider: ASRProvider
    model_provider: ModelProvider
    ingest_pipeline: IngestPipeline
    skill_registry: SkillRegistry
    retrievers: PluginRegistry[RetrieverProvider]
    runtimes: PluginRegistry[AgentRuntimeAdapter]
    exporters: PluginRegistry[ExporterPlugin]
    toolbox: PacificToolbox


def get_container(request: Request) -> AppContainer:
    return request.app.state.container  # type: ignore[no-any-return]


ContainerDep = Annotated[AppContainer, Depends(get_container)]
