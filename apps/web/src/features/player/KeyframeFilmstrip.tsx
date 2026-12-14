import { useEffect, useState } from "react";
import { Film, Pin, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn, formatMs, keyframeUrl } from "@/lib/utils";
import type { KeyframeInfo, SelectedRange } from "@/types/pacific";

export interface KeyframeFilmstripProps {
  mediaId: string | null;
  durationMs: number;
  currentTimeMs: number;
  keyframes: KeyframeInfo[];
  onSeek: (ms: number) => void;
  onAttachRange: (range: SelectedRange) => void;
}

export function KeyframeFilmstrip({
  mediaId,
  durationMs,
  currentTimeMs,
  keyframes,
  onSeek,
  onAttachRange,
}: KeyframeFilmstripProps) {
  const [startMs, setStartMs] = useState(0);
  const [endMs, setEndMs] = useState(0);

  useEffect(() => {
    setStartMs(0);
    setEndMs(durationMs > 0 ? Math.min(durationMs, 30000) : 30000);
  }, [mediaId, durationMs]);

  const maxMs = Math.max(
    durationMs,
    keyframes.length > 0 ? keyframes[keyframes.length - 1].timestamp_ms : 0,
    1000,
  );

  const handleSetStart = () => {
    const nextStart = Math.min(currentTimeMs, maxMs);
    setStartMs(nextStart);
    if (nextStart > endMs) {
      setEndMs(Math.min(maxMs, nextStart + 10000));
    }
  };

  const handleSetEnd = () => {
    const nextEnd = Math.min(currentTimeMs, maxMs);
    setEndMs(nextEnd);
    if (nextEnd < startMs) {
      setStartMs(Math.max(0, nextEnd - 10000));
    }
  };

  const handleAttach = () => {
    if (!mediaId) return;
    const normalizedStart = Math.min(startMs, endMs);
    const normalizedEnd = Math.max(startMs, endMs);
    onAttachRange({
      media_id: mediaId,
      start_ms: normalizedStart,
      end_ms: normalizedEnd,
    });
  };

  return (
    <div className="border-b border-[#E4E4E7] p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-[#71717A] flex items-center gap-1.5">
          <Film className="w-3.5 h-3.5" />
          <span>Keyframes ({keyframes.length})</span>
        </span>
        {mediaId ? (
          <Button
            variant="outline"
            size="sm"
            onClick={handleAttach}
            title="Attach selected time range to chat"
          >
            <Plus className="w-3 h-3" />
            <span>Attach [{formatMs(startMs)}–{formatMs(endMs)}]</span>
          </Button>
        ) : null}
      </div>

      {keyframes.length === 0 ? (
        <p className="text-xs text-[#71717A]">No keyframes extracted yet.</p>
      ) : (
        <div className="flex gap-1.5 overflow-x-auto pb-1.5 bg-[#F4F4F5] p-1.5 rounded-md border border-[#E4E4E7]">
          {keyframes.map((kf, idx) => {
            const inRange = kf.timestamp_ms >= startMs && kf.timestamp_ms <= endMs;
            return (
              <button
                key={`${kf.timestamp_ms}-${idx}`}
                type="button"
                onClick={() => onSeek(kf.timestamp_ms)}
                className={cn(
                  "shrink-0 w-24 rounded-sm overflow-hidden border bg-[#FFFFFF] text-left cursor-pointer transition-colors",
                  inRange
                    ? "border-[#0F766E] ring-1 ring-[#0F766E]"
                    : "border-[#E4E4E7] hover:border-[#71717A]",
                )}
              >
                <img
                  src={keyframeUrl(kf.media_id, kf.thumb_path)}
                  alt={`Frame at ${formatMs(kf.timestamp_ms)}`}
                  loading="lazy"
                  className="w-24 h-14 object-cover bg-[#18181B]"
                />
                <div className="px-1.5 py-0.5 font-mono text-[11px] text-[#18181B] tabular-nums">
                  {formatMs(kf.timestamp_ms)}
                </div>
              </button>
            );
          })}
        </div>
      )}

      {mediaId ? (
        <div className="space-y-1.5 pt-0.5">
          <div className="flex items-center justify-between gap-2 text-xs">
            <Button variant="ghost" size="sm" onClick={handleSetStart} className="px-1.5">
              <Pin className="w-3 h-3 text-[#0F766E]" />
              <span>Start: {formatMs(startMs)}</span>
            </Button>
            <Button variant="ghost" size="sm" onClick={handleSetEnd} className="px-1.5">
              <Pin className="w-3 h-3 text-[#0F766E]" />
              <span>End: {formatMs(endMs)}</span>
            </Button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="range"
              aria-label="Range start"
              min={0}
              max={maxMs}
              step={1000}
              value={startMs}
              onChange={(e) => {
                const next = Number(e.target.value);
                setStartMs(Math.min(next, endMs));
              }}
              className="w-full accent-[#0F766E] cursor-pointer"
            />
            <input
              type="range"
              aria-label="Range end"
              min={0}
              max={maxMs}
              step={1000}
              value={endMs}
              onChange={(e) => {
                const next = Number(e.target.value);
                setEndMs(Math.max(next, startMs));
              }}
              className="w-full accent-[#0F766E] cursor-pointer"
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
