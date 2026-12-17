import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import { TopBar, type AppView } from "@/components/TopBar";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CanvasPane } from "@/features/canvas/CanvasPane";
import { ChatPane } from "@/features/chat/ChatPane";
import {
  applyTurnEvent,
  INITIAL_LIVE_TURN,
  type LiveTurnState,
  type StoredTurnEvent,
} from "@/features/chat/turnReducer";
import { PlayerPane } from "@/features/player/PlayerPane";
import { RangeSelectorStrip } from "@/features/player/RangeSelectorStrip";
import {
  VideoPlayer,
  type VideoPlaybackSnapshot,
  type VideoPlayerHandle,
} from "@/features/player/VideoPlayer";
import { SettingsPage } from "@/features/settings/SettingsPage";
import { api } from "@/lib/api";
import { desktopBridge } from "@/lib/bridge";
import { useI18n } from "@/lib/i18n";
import type {
  ArtifactRecord,
  ChatMessageRecord,
  KeyframeInfo,
  MediaAsset,
  RetrieverInfo,
  RuntimeInfo,
  SelectedRange,
  SemanticChapter,
  SkillManifest,
  UnifiedAgentEvent,
  Workspace,
} from "@/types/pacific";

const RUNTIME_STORAGE_KEY = "pacific.runtime";
const CODEX_MODEL_STORAGE_KEY = "pacific.codexModel";
const RETRIEVER_STORAGE_KEY = "pacific.retriever";
const CANVAS_WIDTH_STORAGE_KEY = "pacific.canvasWidth";
const VIDEO_EXPANDED_STORAGE_KEY = "pacific.videoExpanded";
const VIDEO_STAGE_RATIO_STORAGE_KEY = "pacific.videoStageRatio";
const DEFAULT_CANVAS_WIDTH = 440;
const MIN_CANVAS_WIDTH = 300;
const MIN_CHAT_WIDTH = 340;
const DEFAULT_VIDEO_STAGE_RATIO = 48;
const MIN_VIDEO_STAGE_RATIO = 22;
const MAX_VIDEO_STAGE_RATIO = 74;
const MIN_VIDEO_STAGE_PX = 210;
const MIN_CHAT_HEIGHT_PX = 180;

function readStoredString(key: string, fallback: string): string {
  try {
    return window.localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function readStoredCanvasWidth(): number {
  try {
    const raw = window.localStorage.getItem(CANVAS_WIDTH_STORAGE_KEY);
    if (!raw) return DEFAULT_CANVAS_WIDTH;
    const parsed = Number(raw);
    if (Number.isFinite(parsed) && parsed >= MIN_CANVAS_WIDTH && parsed <= 1200) {
      return Math.round(parsed);
    }
  } catch {
    // Ignore storage access errors
  }
  return DEFAULT_CANVAS_WIDTH;
}

function readStoredVideoStageRatio(): number {
  try {
    const raw = window.localStorage.getItem(VIDEO_STAGE_RATIO_STORAGE_KEY);
    if (!raw) return DEFAULT_VIDEO_STAGE_RATIO;
    const parsed = Number(raw);
    if (
      Number.isFinite(parsed) &&
      parsed >= MIN_VIDEO_STAGE_RATIO &&
      parsed <= MAX_VIDEO_STAGE_RATIO
    ) {
      return Math.round(parsed * 10) / 10;
    }
  } catch {
    // Ignore storage access errors
  }
  return DEFAULT_VIDEO_STAGE_RATIO;
}

export function App() {
  const { t } = useI18n();
  const playerRef = useRef<VideoPlayerHandle | null>(null);
  const playbackSnapshotRef = useRef<VideoPlaybackSnapshot | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const pendingCrossVideoSeekRef = useRef<{ mediaId: string; ms: number } | null>(null);

  const [activeView, setActiveView] = useState<AppView>("workbench");
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [mediaAssets, setMediaAssets] = useState<MediaAsset[]>([]);
  const [activeMediaId, setActiveMediaId] = useState<string | null>(null);
  const [chapters, setChapters] = useState<SemanticChapter[]>([]);
  const [keyframes, setKeyframes] = useState<KeyframeInfo[]>([]);
  const [currentTimeMs, setCurrentTimeMs] = useState(0);
  const [rangeStartMs, setRangeStartMs] = useState(0);
  const [rangeEndMs, setRangeEndMs] = useState(30000);
  const [videoExpanded, setVideoExpanded] = useState(() =>
    readStoredString(VIDEO_EXPANDED_STORAGE_KEY, "false") === "true",
  );
  const [videoStageRatio, setVideoStageRatio] = useState<number>(readStoredVideoStageRatio);
  const [isResizingVideoStage, setIsResizingVideoStage] = useState(false);
  const centerPaneRef = useRef<HTMLDivElement | null>(null);

  const [runtimes, setRuntimes] = useState<RuntimeInfo[]>([
    { id: "native_python", name: "Native Python Runtime", available: true, reason: null },
    { id: "langgraph", name: "LangGraph Dual-Track Runtime", available: true, reason: null },
  ]);
  const [selectedRuntime, setSelectedRuntimeState] = useState(() =>
    readStoredString(RUNTIME_STORAGE_KEY, "native_python"),
  );
  const [selectedCodexModel, setSelectedCodexModelState] = useState(() =>
    readStoredString(CODEX_MODEL_STORAGE_KEY, ""),
  );
  const [retrievers, setRetrievers] = useState<RetrieverInfo[]>([
    {
      id: "pg_hierarchical_hybrid",
      name: "Hierarchical Hybrid",
      description: "BM25 + pgvector",
    },
  ]);
  const [selectedRetriever, setSelectedRetrieverState] = useState(() =>
    readStoredString(RETRIEVER_STORAGE_KEY, "pg_hierarchical_hybrid"),
  );

  const setSelectedRuntime = useCallback((runtimeId: string) => {
    setSelectedRuntimeState(runtimeId);
    try {
      window.localStorage.setItem(RUNTIME_STORAGE_KEY, runtimeId);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const setSelectedCodexModel = useCallback((modelId: string) => {
    setSelectedCodexModelState(modelId);
    try {
      window.localStorage.setItem(CODEX_MODEL_STORAGE_KEY, modelId);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const setSelectedRetriever = useCallback((retrieverId: string) => {
    setSelectedRetrieverState(retrieverId);
    try {
      window.localStorage.setItem(RETRIEVER_STORAGE_KEY, retrieverId);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const [skills, setSkills] = useState<SkillManifest[]>([]);
  const [activeSkill, setActiveSkill] = useState<SkillManifest | null>(null);
  const [selectedRange, setSelectedRange] = useState<SelectedRange | null>(null);

  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageRecord[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactRecord[]>([]);
  const [activeArtifactId, setActiveArtifactId] = useState<string | null>(null);
  const [liveTurn, setLiveTurn] = useState<LiveTurnState>(INITIAL_LIVE_TURN);

  const [mobilePane, setMobilePane] = useState("chat");
  const [canvasOpen, setCanvasOpen] = useState(false);
  const [canvasWidth, setCanvasWidth] = useState(readStoredCanvasWidth);
  const [isResizingCanvas, setIsResizingCanvas] = useState(false);
  const mainRef = useRef<HTMLElement | null>(null);
  const isDesktop = desktopBridge.isDesktop;

  const startResizeCanvas = useCallback((event: React.MouseEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsResizingCanvas(true);
  }, []);

  useEffect(() => {
    if (!isResizingCanvas) return;

    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";

    const handleMouseMove = (event: MouseEvent) => {
      const container = mainRef.current;
      if (!container) return;
      const rect = container.getBoundingClientRect();
      const leftPaneWidth = videoExpanded
        ? window.innerWidth >= 1280
          ? 320
          : 300
        : window.innerWidth >= 1280
          ? 420
          : 400;
      const maxCanvasWidth = Math.max(
        MIN_CANVAS_WIDTH,
        rect.width - leftPaneWidth - MIN_CHAT_WIDTH,
      );
      const nextWidth = Math.round(
        Math.min(maxCanvasWidth, Math.max(MIN_CANVAS_WIDTH, rect.right - event.clientX)),
      );
      setCanvasWidth(nextWidth);
    };

    const handleMouseUp = () => {
      setIsResizingCanvas(false);
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isResizingCanvas, videoExpanded]);

  const startResizeVideoStage = useCallback((event: React.MouseEvent) => {
    event.preventDefault();
    setIsResizingVideoStage(true);
  }, []);

  useEffect(() => {
    if (!isResizingVideoStage) return;

    const prevCursor = document.body.style.cursor;
    const prevUserSelect = document.body.style.userSelect;
    document.body.style.cursor = "row-resize";
    document.body.style.userSelect = "none";

    const handleMouseMove = (event: MouseEvent) => {
      const container = centerPaneRef.current;
      if (!container) return;
      const rect = container.getBoundingClientRect();
      if (rect.height <= 0) return;
      const minPx = Math.max(MIN_VIDEO_STAGE_PX, (rect.height * MIN_VIDEO_STAGE_RATIO) / 100);
      const maxPx = Math.min(
        rect.height - MIN_CHAT_HEIGHT_PX,
        (rect.height * MAX_VIDEO_STAGE_RATIO) / 100,
      );
      const clampedPx = Math.min(Math.max(minPx, event.clientY - rect.top), Math.max(minPx, maxPx));
      const nextRatio = Math.round((clampedPx / rect.height) * 1000) / 10;
      setVideoStageRatio(nextRatio);
    };

    const handleMouseUp = () => {
      setIsResizingVideoStage(false);
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      document.body.style.cursor = prevCursor;
      document.body.style.userSelect = prevUserSelect;
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isResizingVideoStage]);

  useEffect(() => {
    try {
      window.localStorage.setItem(VIDEO_STAGE_RATIO_STORAGE_KEY, String(videoStageRatio));
    } catch {
      // Ignore storage access errors
    }
  }, [videoStageRatio]);

  useEffect(() => {
    try {
      window.localStorage.setItem(CANVAS_WIDTH_STORAGE_KEY, String(canvasWidth));
    } catch {
      // Ignore storage access errors
    }
  }, [canvasWidth]);

  const loadWorkspaceDetail = useCallback(async (workspaceId: string) => {
    try {
      const detail = await api.getWorkspace(workspaceId);
      setMediaAssets(detail.media_assets);
      setActiveMediaId((prev) => {
        if (prev && detail.media_assets.some((m) => m.id === prev)) {
          return prev;
        }
        return detail.media_assets[0]?.id ?? null;
      });

      if (detail.sessions.length > 0) {
        const latestSession = detail.sessions[detail.sessions.length - 1];
        setActiveSessionId(latestSession.id);
        const sessionDetail = await api.getSession(latestSession.id);
        setMessages(sessionDetail.messages);
        setArtifacts(sessionDetail.artifacts);
        setActiveArtifactId(
          sessionDetail.artifacts[sessionDetail.artifacts.length - 1]?.id ?? null,
        );
      } else {
        setActiveSessionId(null);
        setMessages([]);
        setArtifacts([]);
        setActiveArtifactId(null);
      }
    } catch {
      // Keep UI responsive when backend is offline
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        const [wsList, rtList, retList, skillList] = await Promise.all([
          api.listWorkspaces().catch(() => [] as Workspace[]),
          api.listRuntimes().catch(() => []),
          api.listRetrievers().catch(() => []),
          api.listSkills().catch(() => [] as SkillManifest[]),
        ]);
        if (cancelled) return;

        setWorkspaces(wsList);
        if (rtList.length > 0) {
          setRuntimes(rtList);
          setSelectedRuntimeState((prev) => {
            const matched = rtList.find((r) => r.id === prev && r.available);
            if (matched) return matched.id;
            const firstAvail = rtList.find((r) => r.available) ?? rtList[0];
            return firstAvail.id;
          });
        }
        if (retList.length > 0) {
          setRetrievers(retList);
          setSelectedRetrieverState((prev) =>
            retList.some((r) => r.id === prev) ? prev : retList[0].id,
          );
        }
        setSkills(skillList);

        if (wsList.length > 0) {
          setActiveWorkspaceId(wsList[0].id);
          await loadWorkspaceDetail(wsList[0].id);
        }
      } catch {
        // Ignore bootstrap errors when backend is starting up
      }
    }

    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, [loadWorkspaceDetail]);

  useEffect(() => {
    let cancelled = false;

    async function loadMediaContext() {
      if (!activeMediaId) {
        setChapters([]);
        setKeyframes([]);
        return;
      }
      try {
        const detail = await api.getMediaDetail(activeMediaId);
        if (cancelled) return;
        setChapters(detail.chapters);
        setKeyframes(detail.keyframes);

        if (
          pendingCrossVideoSeekRef.current &&
          pendingCrossVideoSeekRef.current.mediaId === activeMediaId
        ) {
          const targetMs = pendingCrossVideoSeekRef.current.ms;
          pendingCrossVideoSeekRef.current = null;
          playerRef.current?.seekTo(targetMs);
        }
      } catch {
        if (!cancelled) {
          setChapters([]);
          setKeyframes([]);
        }
      }
    }

    void loadMediaContext();
    return () => {
      cancelled = true;
    };
  }, [activeMediaId]);

  const handleSelectWorkspace = async (workspaceId: string) => {
    setActiveWorkspaceId(workspaceId);
    setSelectedRange(null);
    setLiveTurn(INITIAL_LIVE_TURN);
    await loadWorkspaceDetail(workspaceId);
  };

  const handleCreateWorkspace = async (name: string, description: string | null) => {
    const created = await api.createWorkspace(name, description);
    setWorkspaces((prev) => [...prev, created]);
    setActiveWorkspaceId(created.id);
    setMediaAssets([]);
    setActiveMediaId(null);
    setActiveSessionId(null);
    setMessages([]);
    setArtifacts([]);
    setActiveArtifactId(null);
  };

  const handleImportLocal = async (filePath: string, title: string | null) => {
    if (!activeWorkspaceId) return;
    const asset = await api.importLocalMedia(activeWorkspaceId, filePath, title);
    setMediaAssets((prev) => {
      const exists = prev.some((m) => m.id === asset.id);
      return exists ? prev.map((m) => (m.id === asset.id ? asset : m)) : [...prev, asset];
    });
    setActiveMediaId(asset.id);
  };

  const handleImportUrl = async (url: string, title: string | null) => {
    if (!activeWorkspaceId) return;
    const asset = await api.importUrlMedia(activeWorkspaceId, url, title);
    setMediaAssets((prev) => {
      const exists = prev.some((m) => m.id === asset.id);
      return exists ? prev.map((m) => (m.id === asset.id ? asset : m)) : [...prev, asset];
    });
    setActiveMediaId(asset.id);
  };

  const handleSeek = useCallback(
    (ms: number, mediaId?: string) => {
      if (mediaId && mediaId !== activeMediaId) {
        const exists = mediaAssets.some((m) => m.id === mediaId);
        if (exists) {
          pendingCrossVideoSeekRef.current = { mediaId, ms };
          setActiveMediaId(mediaId);
          setMobilePane("player");
          return;
        }
      }
      playerRef.current?.seekTo(ms);
    },
    [activeMediaId, mediaAssets],
  );

  const ensureSession = async (): Promise<string> => {
    if (activeSessionId) {
      return activeSessionId;
    }
    if (!activeWorkspaceId) {
      throw new Error(t("workspace.selectFirst"));
    }
    const created = await api.createSession(activeWorkspaceId, {
      title: t("workspace.defaultSessionTitle"),
      runtime_adapter: selectedRuntime,
      retriever_strategy: selectedRetriever,
    });
    setActiveSessionId(created.id);
    return created.id;
  };

  const handleAgentEvent = useCallback(
    (event: UnifiedAgentEvent, sessionId: string) => {
      if (event.event_type === "artifact_patch") {
        const patch = event.payload;
        const nextRecord: ArtifactRecord = {
          id: patch.artifact_id,
          session_id: sessionId,
          skill_id: patch.skill_id,
          renderer_type: patch.renderer_type,
          version: patch.version,
          content_json: patch.content_json,
          citations_json: patch.citations,
          verification_report: {},
        };
        setArtifacts((prev) => {
          const idx = prev.findIndex((a) => a.id === nextRecord.id);
          if (idx >= 0) {
            const copy = [...prev];
            copy[idx] = nextRecord;
            return copy;
          }
          return [...prev, nextRecord];
        });
        setActiveArtifactId(nextRecord.id);
        setCanvasOpen(true);
        const stored: StoredTurnEvent = {
          event_type: event.event_type,
          payload: event.payload as unknown as Record<string, unknown>,
        };
        setLiveTurn((prev) => ({
          ...prev,
          events: [...prev.events, stored],
        }));
        return;
      }

      if (event.event_type === "done") {
        const msgId = event.payload.message_id || `assistant-${Date.now()}`;
        setLiveTurn((prev) => {
          // Keep live turn mounted when HITL plan confirmation is still pending.
          if (prev.projection.plan?.awaiting_confirmation) {
            return { ...prev, streaming: false };
          }
          const text = prev.projection.assistantText;
          const events = prev.events;
          if (text.trim() || events.length > 0) {
            queueMicrotask(() => {
              setMessages((msgs) =>
                msgs.some((m) => m.id === msgId)
                  ? msgs
                  : [
                      ...msgs,
                      {
                        id: msgId,
                        session_id: sessionId,
                        role: "assistant",
                        content: text,
                        events_json: events,
                      },
                    ],
              );
            });
          }
          return INITIAL_LIVE_TURN;
        });
        return;
      }

      const stored: StoredTurnEvent = {
        event_type: event.event_type,
        payload: event.payload as unknown as Record<string, unknown>,
      };
      setLiveTurn((prev) => ({
        ...prev,
        events:
          event.event_type === "text_delta"
            ? prev.events
            : [...prev.events, stored],
        projection: applyTurnEvent(prev.projection, stored),
      }));
    },
    [],
  );

  const runTurn = async (userMessage: string, skillOverride?: SkillManifest | null) => {
    const skillToUse = skillOverride !== undefined ? skillOverride : activeSkill;
    const sessionId = await ensureSession();

    const userMsgRecord: ChatMessageRecord = {
      id: `user-${Date.now()}`,
      session_id: sessionId,
      role: "user",
      content: userMessage,
      skill_id: skillToUse?.id ?? null,
      selected_range: selectedRange,
    };
    setMessages((prev) => [...prev, userMsgRecord]);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLiveTurn({
      ...INITIAL_LIVE_TURN,
      streaming: true,
    });

    try {
      await api.streamTurn(
        sessionId,
        {
          user_message: userMessage,
          skill_id: skillToUse?.id ?? null,
          selected_range: selectedRange,
          runtime_adapter: selectedRuntime,
          retriever_strategy: selectedRetriever,
          model:
            selectedRuntime === "codex_sdk" && selectedCodexModel
              ? selectedCodexModel
              : null,
          hitl_confirm: false,
        },
        (evt) => handleAgentEvent(evt, sessionId),
        controller.signal,
      );
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setLiveTurn((prev) => ({
          ...prev,
          projection: {
            ...prev.projection,
            error: err instanceof Error ? err.message : t("chat.streamFailed"),
          },
        }));
      }
    } finally {
      setLiveTurn((prev) => ({ ...prev, streaming: false }));
    }
  };

  const handleApprovePlan = async (threadId: string, planSteps: string[]) => {
    if (!activeSessionId) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLiveTurn((prev) => ({
      ...prev,
      streaming: true,
      projection: {
        ...prev.projection,
        plan: prev.projection.plan
          ? { ...prev.projection.plan, awaiting_confirmation: false }
          : null,
        error: null,
      },
    }));

    try {
      await api.resumeTurn(
        activeSessionId,
        { thread_id: threadId, approved_plan: planSteps },
        (evt) => handleAgentEvent(evt, activeSessionId),
        controller.signal,
      );
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setLiveTurn((prev) => ({
          ...prev,
          projection: {
            ...prev.projection,
            error: err instanceof Error ? err.message : t("chat.resumeFailed"),
          },
        }));
      }
    } finally {
      setLiveTurn((prev) => ({ ...prev, streaming: false }));
    }
  };

  const handleRunSkill = (skill: SkillManifest) => {
    setActiveSkill(skill);
    void runTurn(`Run ${skill.name} on the current workspace.`, skill);
  };

  const handleReloadSkills = async () => {
    try {
      const res = await api.reloadSkills();
      setSkills(res.skills);
    } catch {
      // Ignore if offline
    }
  };

  const activeMedia = mediaAssets.find((m) => m.id === activeMediaId) ?? null;
  const activeRuntimeInfo = runtimes.find((rt) => rt.id === selectedRuntime) ?? null;
  const activeRuntimeModels = activeRuntimeInfo?.models ?? [];

  useEffect(() => {
    if (
      selectedRuntime === "codex_sdk" &&
      !selectedCodexModel &&
      activeRuntimeInfo?.default_model &&
      activeRuntimeModels.some((m) => m.id === activeRuntimeInfo.default_model)
    ) {
      setSelectedCodexModel(activeRuntimeInfo.default_model);
    }
  }, [
    selectedRuntime,
    selectedCodexModel,
    activeRuntimeInfo,
    activeRuntimeModels,
    setSelectedCodexModel,
  ]);
  const activeMediaDurationMs = activeMedia?.duration_ms ?? 0;

  useEffect(() => {
    setRangeStartMs(0);
    setRangeEndMs(
      activeMediaDurationMs > 0 ? Math.min(activeMediaDurationMs, 30000) : 30000,
    );
  }, [activeMediaId, activeMediaDurationMs]);

  const maxMediaMs = Math.max(
    activeMediaDurationMs,
    keyframes.length > 0 ? keyframes[keyframes.length - 1].timestamp_ms : 0,
    1000,
  );

  const handleToggleVideoExpand = useCallback(() => {
    if (playerRef.current) {
      playbackSnapshotRef.current = playerRef.current.getPlaybackState();
    }
    setVideoExpanded((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(VIDEO_EXPANDED_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  return (
    <div className="min-h-[100dvh] h-[100dvh] flex flex-col bg-canvas text-ink overflow-hidden">
      <TopBar
        workspaces={workspaces}
        activeWorkspaceId={activeWorkspaceId}
        onSelectWorkspace={(id) => void handleSelectWorkspace(id)}
        onCreateWorkspace={handleCreateWorkspace}
        activeView={activeView}
        onChangeView={setActiveView}
        canvasOpen={canvasOpen}
        onToggleCanvas={() => setCanvasOpen((prev) => !prev)}
        artifactCount={artifacts.length}
        isDesktop={isDesktop}
      />

      {activeView === "settings" ? (
        <SettingsPage
          runtimes={runtimes}
          selectedRuntime={selectedRuntime}
          onSelectRuntime={setSelectedRuntime}
          retrievers={retrievers}
          selectedRetriever={selectedRetriever}
          onSelectRetriever={setSelectedRetriever}
          onBack={() => setActiveView("workbench")}
        />
      ) : (
        <>
          <div className="lg:hidden px-3 py-2 bg-surface border-b border-border flex justify-center">
            <Tabs value={mobilePane} onValueChange={setMobilePane}>
              <TabsList>
                <TabsTrigger value="player">{t("nav.mobile.player")}</TabsTrigger>
                <TabsTrigger value="chat">{t("nav.mobile.chat")}</TabsTrigger>
                <TabsTrigger value="canvas">{t("nav.mobile.canvas")}</TabsTrigger>
              </TabsList>
            </Tabs>
          </div>

          <main
            ref={mainRef}
            style={{ "--canvas-w": `${canvasWidth}px` } as CSSProperties}
            className={
              videoExpanded
                ? canvasOpen
                  ? "flex-1 min-h-0 overflow-hidden grid grid-cols-1 lg:grid-cols-[300px_minmax(420px,1fr)_var(--canvas-w)] xl:grid-cols-[320px_minmax(460px,1fr)_var(--canvas-w)]"
                  : "flex-1 min-h-0 overflow-hidden grid grid-cols-1 lg:grid-cols-[300px_minmax(0,1fr)] xl:grid-cols-[320px_minmax(0,1fr)]"
                : canvasOpen
                  ? "flex-1 min-h-0 overflow-hidden grid grid-cols-1 lg:grid-cols-[400px_minmax(320px,1fr)_var(--canvas-w)] xl:grid-cols-[420px_minmax(320px,1fr)_var(--canvas-w)]"
                  : "flex-1 min-h-0 overflow-hidden grid grid-cols-1 lg:grid-cols-[400px_minmax(0,1fr)] xl:grid-cols-[420px_minmax(0,1fr)]"
            }
          >
        <div
          className={
            mobilePane === "player" ? "flex flex-col min-h-0" : "hidden lg:flex lg:flex-col min-h-0"
          }
        >
          <PlayerPane
            ref={videoExpanded ? undefined : playerRef}
            mediaAssets={mediaAssets}
            activeMedia={activeMedia}
            chapters={chapters}
            keyframes={keyframes}
            currentTimeMs={currentTimeMs}
            onTimeUpdateMs={setCurrentTimeMs}
            onSelectMedia={setActiveMediaId}
            onImportLocal={handleImportLocal}
            onImportUrl={handleImportUrl}
            onRefreshMedia={() => {
              if (activeWorkspaceId) void loadWorkspaceDetail(activeWorkspaceId);
            }}
            onSeek={(ms) => handleSeek(ms)}
            onAttachRange={setSelectedRange}
            skills={skills}
            activeSkillId={activeSkill?.id ?? null}
            onRunSkill={handleRunSkill}
            onReloadSkills={() => void handleReloadSkills()}
            disabled={!activeWorkspaceId}
            videoExpanded={videoExpanded}
            onToggleVideoExpand={handleToggleVideoExpand}
            initialPlayback={playbackSnapshotRef.current}
            rangeStartMs={rangeStartMs}
            rangeEndMs={rangeEndMs}
            onChangeRangeStartMs={setRangeStartMs}
            onChangeRangeEndMs={setRangeEndMs}
          />
        </div>

        <div
          ref={centerPaneRef}
          className={
            mobilePane === "chat" ? "flex flex-col min-h-0" : "hidden lg:flex lg:flex-col min-h-0"
          }
        >
          {videoExpanded ? (
            <>
              <div
                style={{ height: `${videoStageRatio}%` }}
                className="shrink-0 flex flex-col min-h-[210px] overflow-hidden bg-canvas/50 px-5 py-3"
              >
                <div className="w-full max-w-5xl mx-auto flex flex-col flex-1 min-h-0 gap-2.5">
                  <VideoPlayer
                    ref={playerRef}
                    media={activeMedia}
                    onTimeUpdateMs={setCurrentTimeMs}
                    expanded
                    onToggleExpand={handleToggleVideoExpand}
                    initialPlayback={playbackSnapshotRef.current}
                  />
                  <div className="shrink-0">
                    <RangeSelectorStrip
                      mediaId={activeMediaId}
                      maxMs={maxMediaMs}
                      currentTimeMs={currentTimeMs}
                      startMs={rangeStartMs}
                      endMs={rangeEndMs}
                      onChangeStartMs={setRangeStartMs}
                      onChangeEndMs={setRangeEndMs}
                      onAttachRange={setSelectedRange}
                    />
                  </div>
                </div>
              </div>

              <div
                role="separator"
                aria-orientation="horizontal"
                aria-label="Resize video stage and research chat"
                onMouseDown={startResizeVideoStage}
                onDoubleClick={() => setVideoStageRatio(DEFAULT_VIDEO_STAGE_RATIO)}
                className="relative h-2 shrink-0 border-t border-border bg-surface cursor-row-resize group flex items-center justify-center"
              >
                <div
                  className={
                    isResizingVideoStage
                      ? "w-12 h-1 rounded-full bg-accent transition-colors"
                      : "w-10 h-1 rounded-full bg-border group-hover:bg-accent/70 transition-colors"
                  }
                />
              </div>
            </>
          ) : null}
          <ChatPane
            messages={messages}
            liveTurn={liveTurn}
            selectedRange={selectedRange}
            onClearRange={() => setSelectedRange(null)}
            activeSkill={activeSkill}
            onClearSkill={() => setActiveSkill(null)}
            onSendMessage={(msg) => runTurn(msg)}
            onStopStream={() => abortRef.current?.abort()}
            onApprovePlan={handleApprovePlan}
            onSeek={handleSeek}
            activeMediaId={activeMediaId}
            disabled={!activeWorkspaceId}
            runtimeModels={activeRuntimeModels}
            selectedModel={selectedCodexModel}
            onSelectModel={setSelectedCodexModel}
          />
        </div>

        <div
          className={
            mobilePane === "canvas"
              ? canvasOpen
                ? "relative flex flex-col min-h-0"
                : "relative flex flex-col min-h-0 lg:hidden"
              : canvasOpen
                ? "relative hidden lg:flex lg:flex-col min-h-0"
                : "hidden"
          }
        >
          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize chat and artifact canvas"
            onMouseDown={startResizeCanvas}
            onDoubleClick={() => setCanvasWidth(DEFAULT_CANVAS_WIDTH)}
            className="hidden lg:block absolute inset-y-0 -left-1 w-2 z-20 cursor-col-resize group"
          >
            <div
              className={
                isResizingCanvas
                  ? "w-0.5 h-full mx-auto bg-accent"
                  : "w-0.5 h-full mx-auto bg-transparent group-hover:bg-accent/60 transition-colors"
              }
            />
          </div>
          <CanvasPane
            artifacts={artifacts}
            activeArtifactId={activeArtifactId}
            onSelectArtifact={setActiveArtifactId}
            onSeek={handleSeek}
            defaultMediaId={activeMediaId ?? undefined}
            onClose={() => setCanvasOpen(false)}
          />
        </div>
          </main>
        </>
      )}
    </div>
  );
}

export default App;
