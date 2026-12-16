import { Film, RefreshCw } from "lucide-react";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import { cn, formatMs } from "@/lib/utils";
import type { IngestStatus, MediaAsset } from "@/types/pacific";

export interface MediaListProps {
  mediaAssets: MediaAsset[];
  activeMediaId: string | null;
  onSelectMedia: (mediaId: string) => void;
  onRefresh: () => void;
  disabled?: boolean;
}

const STATUS_BADGE: Record<
  IngestStatus,
  { variant: BadgeVariant; labelKey: TranslationKey }
> = {
  ready: { variant: "verified", labelKey: "media.status.ready" },
  parsing: { variant: "teal", labelKey: "media.status.parsing" },
  pending: { variant: "warning", labelKey: "media.status.pending" },
  failed: { variant: "error", labelKey: "media.status.failed" },
};

export function MediaList({
  mediaAssets,
  activeMediaId,
  onSelectMedia,
  onRefresh,
  disabled = false,
}: MediaListProps) {
  const { t } = useI18n();

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-muted">
          {t("media.heading")} ({mediaAssets.length})
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={onRefresh}
          disabled={disabled}
          title={t("media.refreshTitle")}
          className="px-1.5 h-6"
        >
          <RefreshCw className="w-3.5 h-3.5 text-muted" />
        </Button>
      </div>

      {mediaAssets.length === 0 ? (
        <div className="py-6 px-3 rounded-lg bg-canvas border border-border text-center">
          <p className="text-xs text-muted leading-relaxed">{t("media.empty")}</p>
        </div>
      ) : (
        <div className="space-y-2">
          {mediaAssets.map((asset) => {
            const active = asset.id === activeMediaId;
            const statusInfo = STATUS_BADGE[asset.ingest_status] ?? STATUS_BADGE.pending;
            return (
              <button
                key={asset.id}
                type="button"
                onClick={() => onSelectMedia(asset.id)}
                className={cn(
                  "w-full text-left p-2.5 rounded-lg border flex items-center justify-between gap-2 transition-colors cursor-pointer",
                  active
                    ? "bg-accent-tint border-accent/40 text-ink"
                    : "bg-surface border-border text-ink hover:bg-panel",
                )}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <Film
                    className={cn(
                      "w-3.5 h-3.5 shrink-0",
                      active ? "text-accent" : "text-muted",
                    )}
                  />
                  <span
                    className={cn(
                      "text-[13px] truncate",
                      active ? "font-semibold text-accent" : "font-medium text-ink",
                    )}
                  >
                    {asset.title}
                  </span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {asset.duration_ms > 0 ? (
                    <span className="font-mono text-xs text-muted tabular-nums">
                      {formatMs(asset.duration_ms)}
                    </span>
                  ) : null}
                  <Badge variant={statusInfo.variant}>{t(statusInfo.labelKey)}</Badge>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
