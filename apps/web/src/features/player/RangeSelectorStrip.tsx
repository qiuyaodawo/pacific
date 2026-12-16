import { Paperclip } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { formatMs } from "@/lib/utils";
import type { SelectedRange } from "@/types/pacific";

export interface RangeSelectorStripProps {
  mediaId: string | null;
  maxMs: number;
  currentTimeMs: number;
  startMs: number;
  endMs: number;
  onChangeStartMs: (ms: number) => void;
  onChangeEndMs: (ms: number) => void;
  onAttachRange: (range: SelectedRange) => void;
}

export function RangeSelectorStrip({
  mediaId,
  maxMs,
  currentTimeMs,
  startMs,
  endMs,
  onChangeStartMs,
  onChangeEndMs,
  onAttachRange,
}: RangeSelectorStripProps) {
  const { t } = useI18n();

  if (!mediaId) {
    return null;
  }

  const safeMax = Math.max(maxMs, 1000);
  const clampedStart = Math.min(Math.max(0, startMs), safeMax);
  const clampedEnd = Math.min(Math.max(clampedStart, endMs), safeMax);
  const leftPct = (clampedStart / safeMax) * 100;
  const rightPct = 100 - (clampedEnd / safeMax) * 100;

  const handlePinStart = () => {
    const nextStart = Math.min(currentTimeMs, safeMax);
    onChangeStartMs(nextStart);
    if (nextStart > clampedEnd) {
      onChangeEndMs(Math.min(safeMax, nextStart + 10000));
    }
  };

  const handlePinEnd = () => {
    const nextEnd = Math.min(currentTimeMs, safeMax);
    onChangeEndMs(nextEnd);
    if (nextEnd < clampedStart) {
      onChangeStartMs(Math.max(0, nextEnd - 10000));
    }
  };

  const handleAttach = () => {
    onAttachRange({
      media_id: mediaId,
      start_ms: Math.min(clampedStart, clampedEnd),
      end_ms: Math.max(clampedStart, clampedEnd),
    });
  };

  return (
    <div className="p-2 rounded-lg bg-canvas border border-border space-y-2">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handlePinStart}
            title={t("keyframes.rangeStartAria")}
            className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink cursor-pointer"
          >
            <span>{t("keyframes.start")}</span>
            <span className="px-1.5 py-0.5 rounded bg-surface border border-border font-mono text-[12px] text-ink tabular-nums hover:border-accent">
              {formatMs(clampedStart)}
            </span>
          </button>
          <button
            type="button"
            onClick={handlePinEnd}
            title={t("keyframes.rangeEndAria")}
            className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink cursor-pointer"
          >
            <span>{t("keyframes.end")}</span>
            <span className="px-1.5 py-0.5 rounded bg-surface border border-border font-mono text-[12px] text-ink tabular-nums hover:border-accent">
              {formatMs(clampedEnd)}
            </span>
          </button>
        </div>

        <button
          type="button"
          onClick={handleAttach}
          title={t("keyframes.attachTitle")}
          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-accent-tint border border-accent/30 text-accent hover:bg-accent hover:text-on-accent font-mono text-[12px] font-medium transition-colors tabular-nums cursor-pointer"
        >
          <Paperclip className="w-3 h-3" />
          <span>
            {t("keyframes.attach")} [{formatMs(clampedStart)}–{formatMs(clampedEnd)}]
          </span>
        </button>
      </div>

      {/* Visual dual-handle track */}
      <div className="relative h-2 bg-panel rounded-full flex items-center">
        <div
          className="absolute h-1.5 bg-accent rounded-full pointer-events-none"
          style={{ left: `${leftPct}%`, right: `${rightPct}%` }}
        />
        <div
          className="absolute -translate-x-1/2 w-2.5 h-2.5 rounded-full bg-surface border-2 border-accent pointer-events-none"
          style={{ left: `${leftPct}%` }}
        />
        <div
          className="absolute translate-x-1/2 w-2.5 h-2.5 rounded-full bg-surface border-2 border-accent pointer-events-none"
          style={{ right: `${rightPct}%` }}
        />
      </div>

      {/* Accessible range sliders */}
      <div className="grid grid-cols-2 gap-2">
        <input
          type="range"
          aria-label={t("keyframes.rangeStartAria")}
          min={0}
          max={safeMax}
          step={1000}
          value={clampedStart}
          onChange={(e) => {
            const next = Number(e.target.value);
            onChangeStartMs(Math.min(next, clampedEnd));
          }}
          className="w-full h-1.5 accent-accent cursor-pointer"
        />
        <input
          type="range"
          aria-label={t("keyframes.rangeEndAria")}
          min={0}
          max={safeMax}
          step={1000}
          value={clampedEnd}
          onChange={(e) => {
            const next = Number(e.target.value);
            onChangeEndMs(Math.max(next, clampedStart));
          }}
          className="w-full h-1.5 accent-accent cursor-pointer"
        />
      </div>
    </div>
  );
}
