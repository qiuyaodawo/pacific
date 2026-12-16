import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, Send, Sparkles, Square, X } from "lucide-react";
import { MarkdownContent } from "@/components/MarkdownContent";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CitationText } from "@/features/chat/CitationText";
import { ClaimVerificationBadge } from "@/features/chat/ClaimVerificationBadge";
import { FrameInspectionCard } from "@/features/chat/FrameInspectionCard";
import { PlanConfirmationCard } from "@/features/chat/PlanConfirmationCard";
import { ToolCallCard, type ToolCallEntry } from "@/features/chat/ToolCallCard";
import { useI18n } from "@/lib/i18n";
import { formatMs } from "@/lib/utils";
import type {
  ChatMessageRecord,
  ClaimVerifiedPayload,
  FrameInspectedPayload,
  PlanUpdatedPayload,
  RouteDecidedPayload,
  SelectedRange,
  SkillManifest,
} from "@/types/pacific";

export interface LiveTurnState {
  streaming: boolean;
  route: RouteDecidedPayload | null;
  plan: PlanUpdatedPayload | null;
  toolCalls: ToolCallEntry[];
  inspections: FrameInspectedPayload[];
  claimReport: ClaimVerifiedPayload | null;
  assistantText: string;
  error: string | null;
}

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
}: ChatPaneProps) {
  const { t } = useI18n();
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages.length, liveTurn.assistantText, liveTurn.toolCalls.length, liveTurn.inspections.length]);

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
    liveTurn.route !== null ||
    liveTurn.plan !== null ||
    liveTurn.toolCalls.length > 0 ||
    liveTurn.inspections.length > 0 ||
    liveTurn.claimReport !== null ||
    liveTurn.assistantText.length > 0 ||
    liveTurn.error !== null;

  return (
    <section className="flex flex-col flex-1 bg-canvas min-h-0 min-w-0 overflow-hidden">
      <div className="h-11 shrink-0 px-4 bg-surface border-b border-border flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Sparkles className="w-4 h-4 text-accent shrink-0" />
          <span className="text-[13px] font-semibold text-ink truncate">
            {t("chat.heading")}
          </span>
        </div>
        {liveTurn.route ? (
          <Badge variant="default" className="font-mono">
            {liveTurn.route.track}
          </Badge>
        ) : null}
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto pane-scroll p-4 space-y-4">
        {messages.length === 0 && !hasLiveArtifacts ? (
          <div className="max-w-lg mx-auto mt-12 p-5 bg-surface border border-border rounded-lg space-y-2">
            <h2 className="text-sm font-semibold text-ink">
              {t("chat.emptyTitle")}
            </h2>
            <p className="text-[13px] text-muted leading-relaxed">
              {t("chat.emptyBodyPrefix")}{" "}
              <span className="font-mono text-accent">[mm:ss]</span>{" "}
              {t("chat.emptyBodySuffix")}
            </p>
          </div>
        ) : null}

        {messages.map((msg) => (
          <div
            key={msg.id}
            className={
              msg.role === "user"
                ? "ml-auto max-w-[85%] bg-surface border border-border rounded-lg px-3.5 py-2.5"
                : "max-w-[95%] bg-surface border border-border rounded-lg px-4 py-3"
            }
          >
            <div className="flex items-center justify-between gap-2 mb-1">
              <span className="text-xs font-semibold text-muted">
                {msg.role === "user" ? t("chat.you") : "Pacific"}
              </span>
              {msg.selected_range ? (
                <span className="font-mono text-[11px] text-accent tabular-nums">
                  [{formatMs(msg.selected_range.start_ms)}–{formatMs(msg.selected_range.end_ms)}]
                </span>
              ) : null}
            </div>
            <div className="text-sm text-ink">
              {msg.role === "assistant" ? (
                <MarkdownContent
                  content={msg.content}
                  onSeek={onSeek}
                  defaultMediaId={msg.selected_range?.media_id ?? activeMediaId ?? undefined}
                />
              ) : (
                <CitationText
                  text={msg.content}
                  onSeek={onSeek}
                  defaultMediaId={msg.selected_range?.media_id ?? activeMediaId ?? undefined}
                />
              )}
            </div>
          </div>
        ))}

        {hasLiveArtifacts ? (
          <div className="space-y-3">
            {liveTurn.plan ? (
              <PlanConfirmationCard
                plan={liveTurn.plan}
                onApprove={(threadId, steps) => void onApprovePlan(threadId, steps)}
                disabled={liveTurn.streaming}
              />
            ) : null}

            {liveTurn.toolCalls.length > 0 ? (
              <div className="space-y-1.5">
                {liveTurn.toolCalls.map((tc) => (
                  <ToolCallCard key={tc.call_id} entry={tc} />
                ))}
              </div>
            ) : null}

            {liveTurn.inspections.map((inspection, idx) => (
              <FrameInspectionCard
                key={`${inspection.media_id}-${inspection.start_ms}-${idx}`}
                inspection={inspection}
                onSeek={onSeek}
              />
            ))}

            {liveTurn.assistantText ? (
              <div className="bg-surface border border-border rounded-lg px-4 py-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-muted">Pacific</span>
                  {liveTurn.streaming ? (
                    <span className="text-xs text-accent">{t("chat.streaming")}</span>
                  ) : null}
                </div>
                <div className="text-sm text-ink">
                  <MarkdownContent
                    content={liveTurn.assistantText}
                    onSeek={onSeek}
                    defaultMediaId={activeMediaId ?? undefined}
                  />
                </div>
              </div>
            ) : liveTurn.streaming ? (
              <div className="bg-surface border border-border rounded-lg px-4 py-3">
                <span className="text-xs text-muted">{t("chat.analyzing")}</span>
              </div>
            ) : null}

            {liveTurn.claimReport ? (
              <ClaimVerificationBadge report={liveTurn.claimReport} />
            ) : null}

            {liveTurn.error ? (
              <div className="flex items-start gap-2 p-3 rounded-lg bg-error-tint border border-error-border text-xs text-error">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{liveTurn.error}</span>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      <form
        onSubmit={handleSubmit}
        className="shrink-0 bg-surface border-t border-border p-3 space-y-2"
      >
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

        <div className="flex items-end gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={2}
            disabled={disabled || liveTurn.streaming}
            placeholder={t("chat.inputPlaceholder")}
            className="flex-1 resize-none px-3 py-2 text-sm bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent disabled:opacity-50"
          />
          {liveTurn.streaming ? (
            <Button variant="destructive" onClick={onStopStream} className="h-10 px-3">
              <Square className="w-3.5 h-3.5" />
              <span>{t("chat.stop")}</span>
            </Button>
          ) : (
            <Button
              type="submit"
              disabled={disabled || !input.trim()}
              className="h-10 px-3"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{t("chat.send")}</span>
            </Button>
          )}
        </div>
      </form>
    </section>
  );
}
