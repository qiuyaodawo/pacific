# Pacific REST & Unified SSE API Contract (v1)

Base URL: `/api`

## Health
- `GET /api/health` -> `{"status": "ok", "database": "ok"|"degraded", "version": "0.1.0", "default_runtime": "langgraph", "default_retriever": "pg_hierarchical_hybrid"}`

## Workspaces
- `GET /api/workspaces` -> `Workspace[]`
- `POST /api/workspaces` -> body `{"name": str, "description": str | null}` -> `201 Workspace`
- `GET /api/workspaces/{workspace_id}` -> `WorkspaceDetail` (includes `media_assets[]`, `sessions[]`)

## Media Ingestion & Streaming
- `POST /api/workspaces/{workspace_id}/media/local` -> body `{"file_path": str, "title": str | null}` -> `202 MediaAsset` (enqueues background ingest job; idempotent on `content_hash`)
- `POST /api/workspaces/{workspace_id}/media/url` -> body `{"url": str, "title": str | null}` -> `202 MediaAsset`
- `GET /api/media/{media_id}` -> `MediaDetail` (includes `chapters[]`, `keyframes[]`, `transcript_count`, `metadata`)
- `GET /api/media/{media_id}/chapters` -> `SemanticChapter[]`
- `GET /api/media/{media_id}/keyframes` -> `KeyframeInfo[]`
- `GET /api/media/{media_id}/transcript?start_ms=0&end_ms=60000` -> `TranscriptSegment[]`
- `GET /api/media/{media_id}/stream` -> HTTP `200`/`206` video byte stream (`Accept-Ranges: bytes`)
- `GET /api/media/{media_id}/keyframes/{filename}` -> JPEG image bytes

## Skills, Runtimes & Retrievers
- `GET /api/skills` -> `SkillManifest[]`
- `POST /api/skills/reload` -> `{"reloaded": int, "skills": SkillManifest[]}`
- `GET /api/runtimes` -> `{"runtimes": [{"id": str, "name": str, "available": bool, "reason": str | null}]}`
- `GET /api/retrievers` -> `{"retrievers": [{"id": str, "name": str, "description": str}]}`

## Chat Sessions & Unified SSE Turns
- `POST /api/workspaces/{workspace_id}/sessions` -> body `{"title": str | null, "runtime_adapter": str, "retriever_strategy": str}` -> `201 ChatSession`
- `GET /api/sessions/{session_id}` -> `ChatSessionDetail` (`messages[]`, `artifacts[]`)
- `POST /api/sessions/{session_id}/turns` -> body:
  ```json
  {
    "user_message": "string",
    "skill_id": "string | null",
    "selected_range": {"media_id": "uuid", "start_ms": 0, "end_ms": 60000} | null,
    "runtime_adapter": "langgraph | claude_sdk | codex_sdk | vercel_ai_sdk | null",
    "retriever_strategy": "pg_hierarchical_hybrid | zero_vector_tree | null",
    "hitl_confirm": false
  }
  ```
  Response: `text/event-stream` (`UnifiedAgentEvent` JSON per SSE `data:` frame, `event:` = `event_type`):
  - `route_decided`: `{"track": "fast_chat" | "deep_skill_graph", "reason": str}`
  - `plan_updated`: `{"plan_steps": str[], "awaiting_confirmation": bool, "thread_id": str | null}`
  - `tool_call`: `{"call_id": str, "tool": str, "args": dict}`
  - `tool_result`: `{"call_id": str, "tool": str, "summary": str}`
  - `frame_inspected`: `{"media_id": str, "start_ms": int, "end_ms": int, "question": str, "frames": [{"timestamp_ms": int, "url": str}], "observation": str}`
  - `claim_verified`: `{"passed": bool, "total_claims": int, "verified_claims": int, "issues": str[]}`
  - `text_delta`: `{"delta": str}`
  - `artifact_patch`: `{"artifact_id": str, "skill_id": str, "renderer_type": str, "version": int, "content_json": dict, "citations": ClaimCitation[]}`
  - `checkpoint_saved`: `{"thread_id": str, "stage": str}`
  - `error`: `{"message": str, "recoverable": bool}`
  - `done`: `{"session_id": str, "message_id": str, "usage": {"input_tokens": int, "output_tokens": int}}`

- `POST /api/sessions/{session_id}/resume` -> body `{"thread_id": str, "approved_plan": str[] | null}` -> `text/event-stream`

## Artifacts & Export
- `GET /api/artifacts/{artifact_id}` -> `ArtifactRecord`
- `POST /api/artifacts/{artifact_id}/export` -> body `{"exporter": "markdown_with_frames" | "obsidian_note" | "json_export"}` -> `{"filename": str, "mime_type": str, "content": str}`
