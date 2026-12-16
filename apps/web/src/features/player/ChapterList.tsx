import { useI18n } from "@/lib/i18n";
import { cn, formatMs } from "@/lib/utils";
import type { SemanticChapter } from "@/types/pacific";

export interface ChapterListProps {
  chapters: SemanticChapter[];
  currentTimeMs: number;
  onSeek: (ms: number) => void;
}

export function ChapterList({ chapters, currentTimeMs, onSeek }: ChapterListProps) {
  const { t } = useI18n();

  if (chapters.length === 0) {
    return (
      <div className="py-6 px-3 rounded-lg bg-canvas border border-border text-center">
        <p className="text-xs text-muted">{t("chapters.empty")}</p>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {chapters.map((chapter, idx) => {
        const active =
          currentTimeMs >= chapter.start_ms && currentTimeMs <= chapter.end_ms;
        return (
          <button
            key={`${chapter.start_ms}-${idx}`}
            type="button"
            onClick={() => onSeek(chapter.start_ms)}
            className={cn(
              "w-full text-left p-2.5 rounded-lg border transition-colors cursor-pointer",
              active
                ? "bg-accent-tint border-accent/40"
                : "bg-surface border-border hover:bg-panel",
            )}
          >
            <div className="flex items-center justify-between gap-2 mb-1">
              <span
                className={cn(
                  "text-[13px] truncate",
                  active
                    ? "font-semibold text-accent"
                    : "font-medium text-ink",
                )}
              >
                {chapter.title}
              </span>
              <span
                className={cn(
                  "font-mono text-xs tabular-nums shrink-0",
                  active ? "text-accent font-medium" : "text-muted",
                )}
              >
                [{formatMs(chapter.start_ms)}]
              </span>
            </div>
            {chapter.summary ? (
              <p
                className={cn(
                  "text-xs line-clamp-2 leading-relaxed",
                  active ? "text-ink/80" : "text-muted",
                )}
              >
                {chapter.summary}
              </p>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
