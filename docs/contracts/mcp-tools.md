# Pacific Standard MCP Tools Contract

All Agent Runtimes share these 9 tools exposed by `backend/app/mcp_server/`:

1. `workspace_list_media(workspace_id: str) -> list[dict]`
   - Lists media assets in workspace with `id`, `title`, `duration_ms`, `ingest_status`, and L2 summary.
2. `timeline_get_chapters(media_id: str) -> list[dict]`
   - Returns L1 semantic chapters (`id`, `start_ms`, `end_ms`, `title`, `summary`, `keywords`).
3. `timeline_search(workspace_id: str, query: str, media_ids: list[str] | None = None, start_ms: int | None = None, end_ms: int | None = None, top_k: int = 5, strategy: str | None = None) -> list[dict]`
   - Runs active `RetrieverProvider` and returns ranked `RetrievalHit` items.
4. `timeline_read_transcript(media_id: str, start_ms: int, end_ms: int) -> list[dict]`
   - Returns L0 `TranscriptSegment` items overlapping `[start_ms, end_ms]`.
5. `vision_list_keyframes(media_id: str, start_ms: int, end_ms: int) -> list[dict]`
   - Returns indexed keyframes (`timestamp_ms`, `thumb_url`, `scene_score`) in range.
6. `vision_inspect_frames(media_id: str, start_ms: int, end_ms: int, question: str, max_frames: int = 4) -> dict`
   - **Agentic Vision**: checks `visual_observations` cache; on miss, extracts up to `max_frames` (hard-capped at 6) HD frames via FFmpeg, calls `ModelProvider.inspect_images`, caches result, and returns `{"observation": str, "frames": [{"timestamp_ms": int, "url": str}], "cached": bool}`.
7. `skill_load(skill_id: str) -> dict`
   - Loads `manifest`, `instructions` (`SKILL.md`), and `output_schema` (`schema.json`).
8. `artifact_write_or_patch(session_id: str, skill_id: str, renderer_type: str, content_json: dict, citations: list[dict]) -> dict`
   - Validates against skill schema (when applicable) and persists a versioned `ArtifactRecord`.
9. `claim_verify_deterministic(media_id: str, claims: list[dict]) -> dict`
   - Deterministic rule verification of every claim's `media_id`, `0 <= start_ms <= end_ms <= duration_ms`, and evidence overlap with real L0 transcript or cached VLM observation.
