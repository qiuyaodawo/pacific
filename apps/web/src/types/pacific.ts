export type IngestStatus = "pending" | "parsing" | "ready" | "failed";

export interface Workspace {
  id: string;
  name: string;
  description: string | null;
  created_at?: string | null;
}

export interface MediaAsset {
  id: string;
  workspace_id: string;
  source_type: "local_file" | "url";
  source_uri: string;
  content_hash: string;
  title: string;
  duration_ms: number;
  ingest_status: IngestStatus;
  metadata: Record<string, unknown>;
  created_at?: string | null;
}

export interface SemanticChapter {
  id?: number | null;
  media_id: string;
  start_ms: number;
  end_ms: number;
  title: string;
  summary: string;
  keywords: string[];
}

export interface KeyframeInfo {
  id?: number | null;
  media_id: string;
  timestamp_ms: number;
  thumb_path: string;
  dhash: string;
  scene_score: number;
}

export interface TranscriptSegment {
  id?: number | null;
  media_id: string;
  start_ms: number;
  end_ms: number;
  speaker: string | null;
  content: string;
}

export interface MediaDetail extends MediaAsset {
  chapters: SemanticChapter[];
  keyframes: KeyframeInfo[];
  transcript_count: number;
}

export interface SkillManifest {
  id: string;
  name: string;
  version: string;
  description: string;
  scope: "single" | "workspace" | "single_or_workspace";
  default_track: "fast_chat" | "deep_skill_graph";
  vision_mode: "low" | "on_demand" | "high";
  allowed_tools: string[];
  artifact_renderer: "structured_report" | "study_deck" | "comparison_matrix" | "markdown";
  critic_checklist: string[];
  exporters: string[];
}

export interface RuntimeModelOption {
  id: string;
  name: string;
  description?: string;
}

export interface RuntimeInfo {
  id: string;
  name: string;
  available: boolean;
  reason: string | null;
  models?: RuntimeModelOption[];
  default_model?: string | null;
}

export interface RetrieverInfo {
  id: string;
  name: string;
  description: string;
}

export interface ChatSession {
  id: string;
  workspace_id: string;
  title: string | null;
  runtime_adapter: string;
  retriever_strategy: string;
  created_at?: string | null;
}

export interface SelectedRange {
  media_id: string;
  start_ms: number;
  end_ms: number;
}

export interface ClaimCitation {
  media_id: string;
  start_ms: number;
  end_ms: number;
  source: "transcript" | "vision" | "both";
  evidence_text: string;
  claim_text: string;
}

export interface ArtifactRecord {
  id: string;
  session_id: string;
  skill_id: string;
  renderer_type: string;
  version: number;
  content_json: Record<string, unknown>;
  citations_json: ClaimCitation[];
  verification_report: Record<string, unknown>;
  created_at?: string | null;
}

export interface ChatMessageRecord {
  id: string;
  session_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  skill_id?: string | null;
  selected_range?: SelectedRange | null;
  events_json?: Array<{
    event_type?: string;
    payload?: Record<string, unknown>;
  }>;
  created_at?: string | null;
}

export interface WorkspaceDetail extends Workspace {
  media_assets: MediaAsset[];
  sessions: ChatSession[];
}

export interface ChatSessionDetail extends ChatSession {
  messages: ChatMessageRecord[];
  artifacts: ArtifactRecord[];
}

export interface HealthResponse {
  status: string;
  database: "ok" | "degraded";
  version: string;
  default_runtime: string;
  default_retriever: string;
}

export interface RouteDecidedPayload {
  track: "fast_chat" | "deep_skill_graph";
  reason: string;
}

export interface PlanUpdatedPayload {
  plan_steps: string[];
  awaiting_confirmation: boolean;
  thread_id: string | null;
}

export interface ToolCallPayload {
  call_id: string;
  tool: string;
  args: Record<string, unknown>;
}

export interface ToolResultPayload {
  call_id: string;
  tool: string;
  summary: string;
}

export interface InspectedFrame {
  timestamp_ms: number;
  url: string;
}

export interface FrameInspectedPayload {
  media_id: string;
  start_ms: number;
  end_ms: number;
  question: string;
  frames: InspectedFrame[];
  observation: string;
}

export interface ClaimVerifiedPayload {
  passed: boolean;
  total_claims: number;
  verified_claims: number;
  issues: string[];
}

export interface TextDeltaPayload {
  delta: string;
}

export interface ArtifactPatchPayload {
  artifact_id: string;
  skill_id: string;
  renderer_type: string;
  version: number;
  content_json: Record<string, unknown>;
  citations: ClaimCitation[];
}

export interface CheckpointSavedPayload {
  thread_id: string;
  stage: string;
}

export interface ErrorPayload {
  message: string;
  recoverable: boolean;
}

export interface DonePayload {
  session_id: string;
  message_id: string;
  usage: {
    input_tokens: number;
    output_tokens: number;
  };
}

export type UnifiedAgentEvent =
  | { event_type: "route_decided"; payload: RouteDecidedPayload }
  | { event_type: "plan_updated"; payload: PlanUpdatedPayload }
  | { event_type: "tool_call"; payload: ToolCallPayload }
  | { event_type: "tool_result"; payload: ToolResultPayload }
  | { event_type: "frame_inspected"; payload: FrameInspectedPayload }
  | { event_type: "claim_verified"; payload: ClaimVerifiedPayload }
  | { event_type: "text_delta"; payload: TextDeltaPayload }
  | { event_type: "artifact_patch"; payload: ArtifactPatchPayload }
  | { event_type: "checkpoint_saved"; payload: CheckpointSavedPayload }
  | { event_type: "error"; payload: ErrorPayload }
  | { event_type: "done"; payload: DonePayload };

export type ExportFormat = "markdown_with_frames" | "obsidian_note" | "json_export";

export interface ExportResult {
  filename: string;
  mime_type: string;
  content: string;
}
