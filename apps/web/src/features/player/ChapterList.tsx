import { ListTree } from "lucide-react";
import { cn, formatMs } from "@/lib/utils";
import type { SemanticChapter } from "@/types/pacific";

export interface ChapterListProps {
  chapters: SemanticChapter[];
  currentTimeMs: number;
  onSeek: (ms: number) => void;
}

export function ChapterList({ chapters, currentTimeMs, onSeek }: ChapterListProps) {
  return (
    <div className="border-b border-[#E4E4E7] p-3 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-[#71717A] flex items-center gap-1.5">
          <ListTree className="w-3.5 h-3.5" />
          <span>Chapters ({chapters.length})</span>
        </span>
      </div>

      {chapters.length === 0 ? (
        <p className="text-xs text-[#71717A]">
          No semantic chapters indexed yet.
        </p>
      ) : (
        <div className="space-y-1 max-h-44 overflow-y-auto pr-0.5">
          {chapters.map((chapter, idx) => {
            const active =
              currentTimeMs >= chapter.start_ms && currentTimeMs <= chapter.end_ms;
            return (
              <button
                key={`${chapter.start_ms}-${idx}`}
                type="button"
                onClick={() => onSeek(chapter.start_ms)}
                className={cn(
                  "w-full text-left px-2.5 py-1.5 rounded-md border transition-colors cursor-pointer",
                  active
                    ? "bg-[#F0FDFA] border-[#0F766E]/40"
                    : "bg-[#FFFFFF] border-[#E4E4E7] hover:bg-[#F4F4F5]",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-medium text-[#18181B] truncate">
                    {chapter.title}
                  </span>
                  <span className="font-mono text-xs text-[#0F766E] tabular-nums shrink-0">
                    [{formatMs(chapter.start_ms)}]
                  </span>
                </div>
                {chapter.summary ? (
                  <p className="text-xs text-[#71717A] line-clamp-2 mt-0.5">
                    {chapter.summary}
                  </p>
                ) : null}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
