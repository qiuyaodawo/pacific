from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.deps import AppContainer
from app.api.router import api_router
from app.core.config import ROOT_DIR, Settings, get_settings
from app.core.protocols import (
    AgentRuntimeAdapter,
    ASRProvider,
    ExporterPlugin,
    ModelProvider,
    RetrieverProvider,
)
from app.core.registry import PluginRegistry
from app.db.job_queue import JobWorker, PGJobQueue
from app.db.repository import SQLAlchemyTimelineRepository
from app.db.session import create_engine_and_session, init_sqlite_schema
from app.domain.models import BackgroundJob
from app.ingest.pipeline import IngestPipeline
from app.mcp_server.server import create_mcp_server
from app.mcp_server.tools import PacificToolbox
from app.mcp_server.vision import VisionInspector
from app.providers.asr.demo_asr import DemoASRProvider
from app.providers.asr.google_genai_asr import GoogleGenAIASRProvider
from app.providers.llm.demo import DemoModelProvider
from app.providers.llm.google_genai import GoogleGenAIModelProvider
from app.providers.retrievers.pg_hierarchical_hybrid import PGHierarchicalHybridRetriever
from app.providers.retrievers.zero_vector_tree import ZeroVectorTreeRetriever
from app.providers.storage.local_fs import LocalFSStorageProvider
from app.runtimes.claude_sdk_adapter import ClaudeSDKAdapter
from app.runtimes.codex_sdk_adapter import CodexSDKAdapter
from app.runtimes.langgraph_adapter import LangGraphAdapter
from app.runtimes.native_python_adapter import NativeRuntimeAdapter
from app.runtimes.vercel_bridge import VercelAIBridgeAdapter
from app.skills.exporters import JsonExporter, MarkdownWithFramesExporter, ObsidianNoteExporter
from app.skills.registry import SkillRegistry


def _build_model_provider(settings: Settings) -> ModelProvider:
    if settings.pacific_model_provider == "demo":
        return DemoModelProvider(embedding_dim=settings.pacific_embedding_dim)
    return GoogleGenAIModelProvider(
        api_key=settings.gemini_api_key,
        llm_model=settings.pacific_llm_model,
        vlm_model=settings.pacific_vlm_model,
        embedding_model=settings.pacific_embedding_model,
        embedding_dim=settings.pacific_embedding_dim,
    )


def _build_asr_provider(settings: Settings) -> ASRProvider:
    if settings.pacific_asr_provider == "demo":
        return DemoASRProvider()
    return GoogleGenAIASRProvider(
        api_key=settings.gemini_api_key,
        model=settings.pacific_asr_model,
    )


def create_app(settings: Settings | None = None, start_worker: bool = True) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine, session_factory = create_engine_and_session(cfg.pacific_database_url)
        if not cfg.is_postgres:
            await init_sqlite_schema(engine)

        repo = SQLAlchemyTimelineRepository(session_factory)
        job_queue = PGJobQueue(session_factory)
        storage = LocalFSStorageProvider(cfg.pacific_storage_dir)
        model_provider = _build_model_provider(cfg)
        asr_provider = _build_asr_provider(cfg)

        retrievers: PluginRegistry[RetrieverProvider] = PluginRegistry()
        hybrid_retriever = PGHierarchicalHybridRetriever(
            session_factory=session_factory,
            model_provider=model_provider,
        )
        zero_vec_retriever = ZeroVectorTreeRetriever(
            session_factory=session_factory,
        )
        retrievers.register(hybrid_retriever.id, hybrid_retriever)
        retrievers.register(zero_vec_retriever.id, zero_vec_retriever)

        ingest_pipeline = IngestPipeline(
            repo=repo,
            storage=storage,
            asr_provider=asr_provider,
            retriever=hybrid_retriever,
            model_provider=model_provider,
        )

        skill_registry = SkillRegistry(cfg.pacific_skills_dir)
        skill_registry.reload()

        exporters: PluginRegistry[ExporterPlugin] = PluginRegistry()
        for exp in (MarkdownWithFramesExporter(), ObsidianNoteExporter(), JsonExporter()):
            exporters.register(exp.id, exp)

        vision_inspector = VisionInspector(
            repo=repo,
            storage=storage,
            model_provider=model_provider,
        )
        toolbox = PacificToolbox(
            repo=repo,
            retriever=hybrid_retriever,
            skill_registry=skill_registry,
            vision_inspector=vision_inspector,
            retriever_map=dict(retrievers.items()),
        )

        runtimes: PluginRegistry[AgentRuntimeAdapter] = PluginRegistry()
        for rt in (
            NativeRuntimeAdapter(toolbox=toolbox, model_provider=model_provider),
            LangGraphAdapter(toolbox=toolbox, model_provider=model_provider),
            ClaudeSDKAdapter(toolbox=toolbox),
            CodexSDKAdapter(toolbox=toolbox),
            VercelAIBridgeAdapter(toolbox=toolbox),
        ):
            runtimes.register(rt.id, rt)

        async def handle_ingest_job(job: BackgroundJob) -> None:
            payload = job.payload
            workspace_id = UUID(str(payload["workspace_id"]))
            media_id = UUID(str(payload["media_id"]))
            source_type = str(payload.get("source_type", "local_file"))
            if source_type == "url":
                await ingest_pipeline.ingest_url(
                    workspace_id=workspace_id,
                    url=str(payload["url"]),
                    title=payload.get("title"),
                    media_id=media_id,
                )
            else:
                await ingest_pipeline.ingest_local_file(
                    workspace_id=workspace_id,
                    file_path=Path(str(payload["file_path"])),
                    title=payload.get("title"),
                    media_id=media_id,
                )

        worker = JobWorker(
            queue=job_queue,
            handlers={"ingest": handle_ingest_job},
            poll_interval_sec=0.5,
        )

        app.state.container = AppContainer(
            settings=cfg,
            engine=engine,
            repo=repo,
            job_queue=job_queue,
            job_worker=worker,
            storage=storage,
            asr_provider=asr_provider,
            model_provider=model_provider,
            ingest_pipeline=ingest_pipeline,
            skill_registry=skill_registry,
            retrievers=retrievers,
            runtimes=runtimes,
            exporters=exporters,
            toolbox=toolbox,
        )

        # Mount FastMCP server when supported
        with suppress(Exception):
            app.state.mcp = create_mcp_server(toolbox)

        stop_event = asyncio.Event()
        worker_task = asyncio.create_task(worker.run(stop_event)) if start_worker else None
        try:
            yield
        finally:
            if worker_task is not None:
                stop_event.set()
                worker_task.cancel()
                with suppress(asyncio.CancelledError):
                    await worker_task
            await engine.dispose()

    app = FastAPI(title="Pacific Video Agent API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    web_dist = ROOT_DIR / "apps" / "web" / "dist"
    if web_dist.exists():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")

    return app


app = create_app()
