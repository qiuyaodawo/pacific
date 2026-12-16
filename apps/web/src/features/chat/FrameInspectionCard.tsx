import { useState } from "react";
import { ChevronDown, ChevronRight, Eye } from "lucide-react";
import { MarkdownContent } from "@/components/MarkdownContent";
import { Badge } from "@/components/ui/badge";
import { useI18n } from "@/lib/i18n";
import { formatMs, resolveApiUrl } from "@/lib/utils";
import type { FrameInspectedPayload } from "@/types/pacific";

export interface FrameInspectionCardProps {
  inspection: FrameInspectedPayload;
  onSeek: (ms: number, mediaId?: string) => void;
}

export function FrameInspectionCard({ inspection, onSeek }: FrameInspectionCardProps) {
  const { t } = useI18n();
  const [showObservation, setShowObservation] = useState(false);

  return (
    <div className="bg-surface border border-border rounded-lg p-3 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink">
          <Eye className="w-3.5 h-3.5 text-accent" />
          <span>{t("chat.frame.title")}</span>
        </div>
        <Badge variant="teal" className="font-mono tabular-nums">
          {formatMs(inspection.start_ms)}–{formatMs(inspection.end_ms)}
        </Badge>
      </div>

      {inspection.question ? (
        <p className="text-xs text-muted">
          <span className="font-medium text-ink">{t("chat.frame.query")}</span>{" "}
          {inspection.question}
        </p>
      ) : null}

      {inspection.frames.length > 0 ? (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {inspection.frames.map((frame, idx) => (
            <button
              key={`${frame.timestamp_ms}-${idx}`}
              type="button"
              onClick={() => onSeek(frame.timestamp_ms, inspection.media_id)}
              className="shrink-0 w-28 rounded-md overflow-hidden border border-border hover:border-accent bg-panel text-left cursor-pointer transition-colors"
              title={`${t("chat.frame.seekTo")} ${formatMs(frame.timestamp_ms)}`}
            >
              <img
                src={resolveApiUrl(frame.url)}
                alt={`Inspected frame at ${formatMs(frame.timestamp_ms)}`}
                className="w-28 h-16 object-cover bg-[#0B0D11]"
              />
              <div className="px-1.5 py-1 bg-surface font-mono text-xs text-accent tabular-nums">
                [{formatMs(frame.timestamp_ms)}]
              </div>
            </button>
          ))}
        </div>
      ) : null}

      {inspection.observation ? (
        <div className="space-y-1.5">
          <button
            type="button"
            onClick={() => setShowObservation((prev) => !prev)}
            aria-expanded={showObservation}
            className="inline-flex items-center gap-1 text-xs font-medium text-muted hover:text-ink transition-colors cursor-pointer"
          >
            {showObservation ? (
              <ChevronDown className="w-3.5 h-3.5 shrink-0" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 shrink-0" />
            )}
            <span>
              {showObservation
                ? t("chat.frame.hideObservation")
                : t("chat.frame.showObservation")}
            </span>
          </button>

          {showObservation ? (
            <div className="bg-canvas border border-border rounded-md p-3 text-[13px] text-ink">
              <MarkdownContent
                content={inspection.observation}
                onSeek={onSeek}
                defaultMediaId={inspection.media_id}
              />
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
