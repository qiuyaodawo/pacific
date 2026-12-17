import { apiOrigin } from "@/lib/utils";
import type {
  ArtifactRecord,
  ChatSession,
  ChatSessionDetail,
  ExportFormat,
  ExportResult,
  HealthResponse,
  KeyframeInfo,
  MediaAsset,
  MediaDetail,
  RetrieverInfo,
  RuntimeInfo,
  SelectedRange,
  SemanticChapter,
  SkillManifest,
  TranscriptSegment,
  UnifiedAgentEvent,
  Workspace,
  WorkspaceDetail,
} from "@/types/pacific";

const API_BASE = `${apiOrigin()}/api`;

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string; message?: string };
      detail = body.detail ?? body.message ?? detail;
    } catch {
      const text = await response.text().catch(() => "");
      if (text) detail = text;
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export interface StreamTurnParams {
  user_message: string;
  skill_id?: string | null;
  selected_range?: SelectedRange | null;
  runtime_adapter?: string | null;
  retriever_strategy?: string | null;
  model?: string | null;
  hitl_confirm?: boolean;
}

export interface ResumeTurnParams {
  thread_id: string;
  approved_plan?: string[] | null;
}

async function consumeSseStream(
  response: Response,
  onEvent: (event: UnifiedAgentEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  if (!response.ok) {
    let detail = `SSE HTTP ${response.status}`;
    try {
      const body = (await response.json()) as { detail?: string; message?: string };
      detail = body.detail ?? body.message ?? detail;
    } catch {
      const text = await response.text().catch(() => "");
      if (text) detail = text;
    }
    throw new ApiError(response.status, detail);
  }

  if (!response.body) {
    throw new Error("Response body is empty");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let currentEventType = "";
  let dataLines: string[] = [];

  const flushFrame = () => {
    if (dataLines.length === 0) {
      currentEventType = "";
      return;
    }
    const rawData = dataLines.join("\n").trim();
    dataLines = [];
    if (!rawData) {
      currentEventType = "";
      return;
    }

    try {
      const parsed: unknown = JSON.parse(rawData);
      if (typeof parsed !== "object" || parsed === null) {
        currentEventType = "";
        return;
      }

      if ("event_type" in parsed && "payload" in parsed) {
        onEvent(parsed as UnifiedAgentEvent);
      } else if (currentEventType) {
        onEvent({
          event_type: currentEventType,
          payload: parsed,
        } as unknown as UnifiedAgentEvent);
      }
    } catch {
      // Ignore malformed SSE keepalive or non-JSON frames
    }
    currentEventType = "";
  };

  try {
    while (true) {
      if (signal?.aborted) {
        await reader.cancel();
        break;
      }
      const { value, done } = await reader.read();
      if (done) {
        flushFrame();
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        if (line === "") {
          flushFrame();
        } else if (line.startsWith("event:")) {
          currentEventType = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataLines.push(line.slice(5).trimStart());
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}

export const api = {
  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/health");
  },

  listWorkspaces(): Promise<Workspace[]> {
    return requestJson<Workspace[]>("/workspaces");
  },

  createWorkspace(name: string, description: string | null): Promise<Workspace> {
    return requestJson<Workspace>("/workspaces", {
      method: "POST",
      body: JSON.stringify({ name, description }),
    });
  },

  getWorkspace(workspaceId: string): Promise<WorkspaceDetail> {
    return requestJson<WorkspaceDetail>(`/workspaces/${encodeURIComponent(workspaceId)}`);
  },

  importLocalMedia(
    workspaceId: string,
    filePath: string,
    title: string | null,
  ): Promise<MediaAsset> {
    return requestJson<MediaAsset>(
      `/workspaces/${encodeURIComponent(workspaceId)}/media/local`,
      {
        method: "POST",
        body: JSON.stringify({ file_path: filePath, title }),
      },
    );
  },

  importUrlMedia(
    workspaceId: string,
    url: string,
    title: string | null,
  ): Promise<MediaAsset> {
    return requestJson<MediaAsset>(
      `/workspaces/${encodeURIComponent(workspaceId)}/media/url`,
      {
        method: "POST",
        body: JSON.stringify({ url, title }),
      },
    );
  },

  getMediaDetail(mediaId: string): Promise<MediaDetail> {
    return requestJson<MediaDetail>(`/media/${encodeURIComponent(mediaId)}`);
  },

  getMediaChapters(mediaId: string): Promise<SemanticChapter[]> {
    return requestJson<SemanticChapter[]>(`/media/${encodeURIComponent(mediaId)}/chapters`);
  },

  getMediaKeyframes(mediaId: string): Promise<KeyframeInfo[]> {
    return requestJson<KeyframeInfo[]>(`/media/${encodeURIComponent(mediaId)}/keyframes`);
  },

  getMediaTranscript(
    mediaId: string,
    startMs = 0,
    endMs = 60000,
  ): Promise<TranscriptSegment[]> {
    return requestJson<TranscriptSegment[]>(
      `/media/${encodeURIComponent(mediaId)}/transcript?start_ms=${startMs}&end_ms=${endMs}`,
    );
  },

  getMediaStreamUrl(mediaId: string): string {
    return `${API_BASE}/media/${encodeURIComponent(mediaId)}/stream`;
  },

  listSkills(): Promise<SkillManifest[]> {
    return requestJson<SkillManifest[]>("/skills");
  },

  reloadSkills(): Promise<{ reloaded: number; skills: SkillManifest[] }> {
    return requestJson<{ reloaded: number; skills: SkillManifest[] }>("/skills/reload", {
      method: "POST",
    });
  },

  async listRuntimes(): Promise<RuntimeInfo[]> {
    const res = await requestJson<{ runtimes: RuntimeInfo[] }>("/runtimes");
    return res.runtimes;
  },

  async listRetrievers(): Promise<RetrieverInfo[]> {
    const res = await requestJson<{ retrievers: RetrieverInfo[] }>("/retrievers");
    return res.retrievers;
  },

  createSession(
    workspaceId: string,
    params: {
      title: string | null;
      runtime_adapter: string;
      retriever_strategy: string;
    },
  ): Promise<ChatSession> {
    return requestJson<ChatSession>(
      `/workspaces/${encodeURIComponent(workspaceId)}/sessions`,
      {
        method: "POST",
        body: JSON.stringify(params),
      },
    );
  },

  getSession(sessionId: string): Promise<ChatSessionDetail> {
    return requestJson<ChatSessionDetail>(`/sessions/${encodeURIComponent(sessionId)}`);
  },

  async streamTurn(
    sessionId: string,
    params: StreamTurnParams,
    onEvent: (event: UnifiedAgentEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const response = await fetch(
      `${API_BASE}/sessions/${encodeURIComponent(sessionId)}/turns`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify(params),
        signal,
      },
    );
    await consumeSseStream(response, onEvent, signal);
  },

  async resumeTurn(
    sessionId: string,
    params: ResumeTurnParams,
    onEvent: (event: UnifiedAgentEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const response = await fetch(
      `${API_BASE}/sessions/${encodeURIComponent(sessionId)}/resume`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "text/event-stream",
        },
        body: JSON.stringify(params),
        signal,
      },
    );
    await consumeSseStream(response, onEvent, signal);
  },

  getArtifact(artifactId: string): Promise<ArtifactRecord> {
    return requestJson<ArtifactRecord>(`/artifacts/${encodeURIComponent(artifactId)}`);
  },

  exportArtifact(artifactId: string, exporter: ExportFormat): Promise<ExportResult> {
    return requestJson<ExportResult>(
      `/artifacts/${encodeURIComponent(artifactId)}/export`,
      {
        method: "POST",
        body: JSON.stringify({ exporter }),
      },
    );
  },
};
