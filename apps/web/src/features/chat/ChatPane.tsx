import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, ArrowUp, Cpu, Sparkles, Square, X } from "lucide-react";
import { MarkdownContent } from "@/components/MarkdownContent";
import { Badge } from "@/components/ui/badge";
import { CitationText } from "@/features/chat/CitationText";
import { ClaimVerificationBadge } from "@/features/chat/ClaimVerificationBadge";
import { FrameInspectionCard } from "@/features/chat/FrameInspectionCard";
import { PlanConfirmationCard } from "@/features/chat/PlanConfirmationCard";
import { ToolCallCard } from "@/features/chat/ToolCallCard";
import {
  hasTurnProjectionContent,
  reduceTurnEvents,
  type LiveTurnState,
  type TurnProjection,
} from "@/features/chat/turnReducer";
import { useI18n } from "@/lib/i18n";
import { formatMs } from "@/lib/utils";
import type {
  ChatMessageRecord,
  RuntimeModelOption,
  SelectedRange,
  SkillManifest,
} from "@/types/pacific";

export type { LiveTurnState };

export interface ChatPaneProps {
  messages: ChatMessageRecord[];
  liveTurn: LiveTurnState;
  selectedRange: SelectedRange | null;
  onClearRange: () => void;
  activeSkill: SkillManifest | null;
  onClearSkill: () => void;
  onSendMessage: (message: string) => Promise<void>;
  onStopStream: () => void;
  onApprovePlan: (threadId: string, planSteps: string[]) => Promise<void>;
  onSeek: (ms: number, mediaId?: string) => void;
  activeMediaId: string | null;
  disabled?: boolean;
  runtimeModels?: RuntimeModelOption[];
  selectedModel?: string;
  onSelectModel?: (modelId: string) => void;
}

function TurnTraceView({
  keyPrefix,
  projection,
  streaming,
  onApprovePlan,
  onSeek,
  defaultMediaId,
}: {
  keyPrefix: string;
  projection: TurnProjection;
  streaming: boolean;
  onApprovePlan?: (threadId: string, planSteps: string[]) => Promise<void>;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
}) {
  const { t } = useI18n();
  return (
    <div className="w-full space-y-3 text-sm text-ink">
      {projection.plan && onApprovePlan ? (
        <PlanConfirmationCard
          plan={projection.plan}
          onApprove={(threadId, steps) => void onApprovePlan(threadId, steps)}
          disabled={streaming}
        />
      ) : null}

      {projection.toolCalls.length > 0 ? (
        <div className="space-y-1">
          {projection.toolCalls.map((tc, idx) => (
            <ToolCallCard
              key={`${keyPrefix}-${tc.call_id || idx}`}
              entry={tc}
              turnStreaming={streaming}
            />
          ))}
        </div>
      ) : null}

      {projection.inspections.map((inspection, idx) => (
        <FrameInspectionCard
          key={`${keyPrefix}-${inspection.media_id}-${inspection.start_ms}-${idx}`}
          inspection={inspection}
          onSeek={onSeek}
        />
      ))}

      {projection.assistantText ? (
        <div className="w-full space-y-2">
          {streaming ? (
            <div className="text-xs text-muted">{t("chat.streaming")}</div>
          ) : null}
          <div className="text-sm text-ink">
            <MarkdownContent
              content={projection.assistantText}
              onSeek={onSeek}
              defaultMediaId={defaultMediaId}
            />
          </div>
        </div>
      ) : streaming ? (
        <div className="text-xs text-muted py-1">{t("chat.analyzing")}</div>
      ) : null}

      {projection.claimReport ? (
        <ClaimVerificationBadge report={projection.claimReport} />
      ) : null}

      {projection.error ? (
        <div className="flex items-start gap-2 p-3 rounded-xl bg-error-tint border border-error-border text-xs text-error">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{projection.error}</span>
        </div>
      ) : null}
    </div>
  );
}

export function ChatPane({
  messages,
  liveTurn,
  selectedRange,
  onClearRange,
  activeSkill,
  onClearSkill,
  onSendMessage,
  onStopStream,
  onApprovePlan,
  onSeek,
  activeMediaId,
  disabled = false,
  runtimeModels = [],
  selectedModel = "",
  onSelectModel,
}: ChatPaneProps) {
  const { t } = useI18n();
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [
    messages.length,
    liveTurn.projection.assistantText,
    liveTurn.projection.toolCalls.length,
    liveTurn.projection.inspections.length,
  ]);

  const submitMessage = async () => {
    const trimmed = input.trim();
    if (!trimmed || liveTurn.streaming || disabled) return;
    setInput("");
    await onSendMessage(trimmed);
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void submitMessage();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submitMessage();
    }
  };

  const hasLiveArtifacts =
    liveTurn.streaming || hasTurnProjectionContent(liveTurn.projection);

  const historicalProjections = messages.map((msg) =>
    msg.role === "user" ? null : reduceTurnEvents(msg.events_json, msg.content),
  );
  const latestHistoricalRoute =
    [...historicalProjections].reverse().find((p) => p?.route !== null)?.route ?? null;
  const activeRoute = liveTurn.projection.route ?? latestHistoricalRoute;

  return (
    <section className="flex flex-col flex-1 bg-surface min-h-0 min-w-0 overflow-hidden">
      <div className="h-11 shrink-0 px-4 bg-surface border-b border-border flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Sparkles className="w-4 h-4 text-accent shrink-0" />
          <span className="text-[13px] font-semibold text-ink truncate">
            {t("chat.heading")}
          </span>
        </div>
        {activeRoute ? (
          <Badge variant="default" className="font-mono">
            {activeRoute.track}
          </Badge>
        ) : null}
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto pane-scroll px-5 pt-6 pb-3">
        <div className="max-w-3xl mx-auto space-y-6">
        {messages.length === 0 && !hasLiveArtifacts ? (
          <div className="max-w-lg mx-auto mt-16 text-center space-y-2">
            <h2 className="text-[15px] font-semibold text-ink">
              {t("chat.emptyTitle")}
            </h2>
            <p className="text-[13px] text-muted leading-relaxed">
              {t("chat.emptyBodyPrefix")}{" "}
              <span className="font-mono text-accent">[mm:ss]</span>{" "}
              {t("chat.emptyBodySuffix")}
            </p>
          </div>
        ) : null}

        {messages.map((msg, idx) =>
          msg.role === "user" ? (
            <div key={msg.id} className="flex flex-col items-end gap-1">
              {msg.selected_range ? (
                <span className="font-mono text-[11px] text-accent tabular-nums px-1">
                  [{formatMs(msg.selected_range.start_ms)}–{formatMs(msg.selected_range.end_ms)}]
                </span>
              ) : null}
              <div className="w-fit max-w-[82%] bg-panel/75 border border-border/80 rounded-2xl px-4 py-2.5 text-sm text-ink shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                <CitationText
                  text={msg.content}
                  onSeek={onSeek}
                  defaultMediaId={msg.selected_range?.media_id ?? activeMediaId ?? undefined}
                />
              </div>
            </div>
          ) : (
            <TurnTraceView
              key={msg.id}
              keyPrefix={msg.id}
              projection={historicalProjections[idx]!}
              streaming={false}
              onSeek={onSeek}
              defaultMediaId={msg.selected_range?.media_id ?? activeMediaId ?? undefined}
            />
          ),
        )}

        {hasLiveArtifacts ? (
          <TurnTraceView
            keyPrefix="live"
            projection={liveTurn.projection}
            streaming={liveTurn.streaming}
            onApprovePlan={onApprovePlan}
            onSeek={onSeek}
            defaultMediaId={activeMediaId ?? undefined}
          />
        ) : null}
        </div>
      </div>

      <form
        onSubmit={handleSubmit}
        className="shrink-0 px-5 pt-2 pb-4"
      >
        <div className="max-w-3xl mx-auto rounded-2xl bg-surface border border-border shadow-[0_4px_16px_rgba(0,0,0,0.06)] dark:shadow-[0_4px_20px_rgba(0,0,0,0.35)] focus-within:border-accent/60 transition-colors px-3.5 pt-3 pb-2.5 space-y-2">
          {selectedRange || activeSkill ? (
            <div className="flex flex-wrap items-center gap-1.5">
              {selectedRange ? (
                <Badge variant="teal" className="font-mono tabular-nums">
                  <span>
                    {t("chat.range")} [{formatMs(selectedRange.start_ms)}–{formatMs(selectedRange.end_ms)}]
                  </span>
                  <button
                    type="button"
                    onClick={onClearRange}
                    className="ml-1 hover:text-ink cursor-pointer"
                    aria-label={t("chat.removeRange")}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </Badge>
              ) : null}
              {activeSkill ? (
                <Badge variant="default">
                  <Sparkles className="w-3 h-3 text-accent" />
                  <span>{t("chat.skill")}: {activeSkill.name}</span>
                  <button
                    type="button"
                    onClick={onClearSkill}
                    className="ml-1 hover:text-ink cursor-pointer"
                    aria-label={t("chat.clearSkill")}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </Badge>
              ) : null}
            </div>
          ) : null}

          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={2}
            disabled={disabled || liveTurn.streaming}
            placeholder={t("chat.inputPlaceholder")}
            className="w-full resize-none bg-transparent text-sm text-ink placeholder:text-muted focus:outline-none disabled:opacity-50 leading-relaxed"
          />

          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 min-w-0">
              {runtimeModels.length > 0 && onSelectModel ? (
                <label className="inline-flex items-center gap-1.5 px-2 py-1 rounded-lg bg-canvas border border-border hover:border-accent/60 transition-colors text-xs text-muted max-w-[220px]">
                  <Cpu className="w-3.5 h-3.5 text-accent shrink-0" />
                  <select
                    aria-label={t("chat.model.label")}
                    value={selectedModel}
                    disabled={disabled || liveTurn.streaming}
                    onChange={(e) => onSelectModel(e.target.value)}
                    className="bg-transparent text-xs font-mono text-ink focus:outline-none cursor-pointer truncate pr-1 disabled:opacity-50"
                  >
                    <option value="">{t("chat.model.default")}</option>
                    {runtimeModels.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
            </div>

            {liveTurn.streaming ? (
              <button
                type="button"
                onClick={onStopStream}
                title={t("chat.stop")}
                aria-label={t("chat.stop")}
                className="w-8 h-8 rounded-full bg-error-tint text-error border border-error-border hover:bg-error-border/40 flex items-center justify-center transition-colors cursor-pointer"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={disabled || !input.trim()}
                title={t("chat.send")}
                aria-label={t("chat.send")}
                className="w-8 h-8 rounded-full bg-accent text-on-accent hover:bg-accent-hover disabled:opacity-35 disabled:pointer-events-none flex items-center justify-center transition-colors cursor-pointer"
              >
                <ArrowUp className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </form>
    </section>
  );
}
