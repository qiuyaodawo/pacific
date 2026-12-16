import { useCallback, useEffect, useRef, useState } from "react";
import { TopBar, type AppView } from "@/components/TopBar";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CanvasPane } from "@/features/canvas/CanvasPane";
import { ChatPane, type LiveTurnState } from "@/features/chat/ChatPane";
import { PlayerPane } from "@/features/player/PlayerPane";
import type { VideoPlayerHandle } from "@/features/player/VideoPlayer";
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

const INITIAL_LIVE_TURN: LiveTurnState = {
  streaming: false,
  route: null,
  plan: null,
  toolCalls: [],
  inspections: [],
  claimReport: null,
  assistantText: "",
  error: null,
};

const RUNTIME_STORAGE_KEY = "pacific.runtime";
const RETRIEVER_STORAGE_KEY = "pacific.retriever";

function readStoredString(key: string, fallback: string): string {
  try {
    return window.localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

export function App() {
  const { t } = useI18n();
  const playerRef = useRef<VideoPlayerHandle | null>(null);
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

  const [runtimes, setRuntimes] = useState<RuntimeInfo[]>([
    { id: "langgraph", name: "LangGraph", available: true, reason: null },
  ]);
  const [selectedRuntime, setSelectedRuntimeState] = useState(() =>
    readStoredString(RUNTIME_STORAGE_KEY, "langgraph"),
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
  const isDesktop = desktopBridge.isDesktop;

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
      switch (event.event_type) {
        case "route_decided":
          setLiveTurn((prev) => ({ ...prev, route: event.payload }));
          break;
        case "plan_updated":
          setLiveTurn((prev) => ({ ...prev, plan: event.payload }));
          break;
        case "tool_call":
          setLiveTurn((prev) => ({
            ...prev,
            toolCalls: [
              ...prev.toolCalls,
              {
                call_id: event.payload.call_id,
                tool: event.payload.tool,
                args: event.payload.args,
              },
            ],
          }));
          break;
        case "tool_result":
          setLiveTurn((prev) => ({
            ...prev,
            toolCalls: prev.toolCalls.map((tc) =>
              tc.call_id === event.payload.call_id
                ? { ...tc, summary: event.payload.summary }
                : tc,
            ),
          }));
          break;
        case "frame_inspected":
          setLiveTurn((prev) => ({
            ...prev,
            inspections: [...prev.inspections, event.payload],
          }));
          break;
        case "claim_verified":
          setLiveTurn((prev) => ({ ...prev, claimReport: event.payload }));
          break;
        case "text_delta":
          setLiveTurn((prev) => ({
            ...prev,
            assistantText: prev.assistantText + event.payload.delta,
          }));
          break;
        case "artifact_patch": {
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
          break;
        }
        case "checkpoint_saved":
          break;
        case "error":
          setLiveTurn((prev) => ({ ...prev, error: event.payload.message }));
          break;
        case "done": {
          const msgId = event.payload.message_id || `assistant-${Date.now()}`;
          setLiveTurn((prev) => {
            if (prev.assistantText.trim()) {
              const text = prev.assistantText;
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
                        },
                      ],
                );
              });
            }
            return {
              ...prev,
              streaming: false,
              assistantText: "",
            };
          });
          break;
        }
      }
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
          hitl_confirm: false,
        },
        (evt) => handleAgentEvent(evt, sessionId),
        controller.signal,
      );
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setLiveTurn((prev) => ({
          ...prev,
          error: err instanceof Error ? err.message : t("chat.streamFailed"),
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
      plan: prev.plan ? { ...prev.plan, awaiting_confirmation: false } : null,
      error: null,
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
          error: err instanceof Error ? err.message : t("chat.resumeFailed"),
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

  return (
    <div className="min-h-[100dvh] h-[100dvh] flex flex-col bg-canvas text-ink overflow-hidden">
      <TopBar
        workspaces={workspaces}
        activeWorkspaceId={activeWorkspaceId}
        onSelectWorkspace={(id) => void handleSelectWorkspace(id)}
        onCreateWorkspace={handleCreateWorkspace}
        activeView={activeView}
        onChangeView={setActiveView}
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

          <main className="flex-1 min-h-0 overflow-hidden grid grid-cols-1 lg:grid-cols-[400px_minmax(0,1fr)_420px] xl:grid-cols-[420px_minmax(0,1fr)_440px]">
        <div
          className={
            mobilePane === "player" ? "flex flex-col min-h-0" : "hidden lg:flex lg:flex-col min-h-0"
          }
        >
          <PlayerPane
            ref={playerRef}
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
          />
        </div>

        <div
          className={
            mobilePane === "chat" ? "flex flex-col min-h-0" : "hidden lg:flex lg:flex-col min-h-0"
          }
        >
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
          />
        </div>

        <div
          className={
            mobilePane === "canvas" ? "flex flex-col min-h-0" : "hidden lg:flex lg:flex-col min-h-0"
          }
        >
          <CanvasPane
            artifacts={artifacts}
            activeArtifactId={activeArtifactId}
            onSelectArtifact={setActiveArtifactId}
            onSeek={handleSeek}
            defaultMediaId={activeMediaId ?? undefined}
          />
        </div>
          </main>
        </>
      )}
    </div>
  );
}

export default App;
