import { Play } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { cn, formatMs, keyframeUrl } from "@/lib/utils";
import type { KeyframeInfo } from "@/types/pacific";

export interface KeyframeFilmstripProps {
  keyframes: KeyframeInfo[];
  startMs: number;
  endMs: number;
  onSeek: (ms: number) => void;
}

export function KeyframeFilmstrip({
  keyframes,
  startMs,
  endMs,
  onSeek,
}: KeyframeFilmstripProps) {
  const { t } = useI18n();

  if (keyframes.length === 0) {
    return (
      <div className="py-6 px-3 rounded-lg bg-canvas border border-border text-center">
        <p className="text-xs text-muted">{t("keyframes.empty")}</p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 gap-2">
      {keyframes.map((kf, idx) => {
        const inRange = kf.timestamp_ms >= startMs && kf.timestamp_ms <= endMs;
        return (
          <button
            key={`${kf.timestamp_ms}-${idx}`}
            type="button"
            onClick={() => onSeek(kf.timestamp_ms)}
            className={cn(
              "group rounded-lg overflow-hidden border bg-surface text-left cursor-pointer transition-colors",
              inRange
                ? "border-accent ring-1 ring-accent/40"
                : "border-border hover:border-accent/60",
            )}
          >
            <div className="aspect-video w-full overflow-hidden bg-[#0B0D11]">
              <img
                src={keyframeUrl(kf.media_id, kf.thumb_path)}
                alt={`Frame at ${formatMs(kf.timestamp_ms)}`}
                loading="lazy"
                className="w-full h-full object-cover"
              />
            </div>
            <div
              className={cn(
                "px-2 py-1 border-t border-border flex items-center justify-between",
                inRange ? "bg-accent-tint" : "bg-surface",
              )}
            >
              <span
                className={cn(
                  "font-mono text-xs tabular-nums",
                  inRange ? "text-accent font-medium" : "text-ink",
                )}
              >
                [{formatMs(kf.timestamp_ms)}]
              </span>
              <Play className="w-2.5 h-2.5 text-muted group-hover:text-accent" />
            </div>
          </button>
        );
      })}
    </div>
  );
}
