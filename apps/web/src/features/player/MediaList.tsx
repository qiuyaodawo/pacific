import { useState, type FormEvent } from "react";
import { Film, FolderOpen, Link2, RefreshCw } from "lucide-react";
import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { desktopBridge } from "@/lib/bridge";
import { cn, formatMs } from "@/lib/utils";
import type { IngestStatus, MediaAsset } from "@/types/pacific";

export interface MediaListProps {
  mediaAssets: MediaAsset[];
  activeMediaId: string | null;
  onSelectMedia: (mediaId: string) => void;
  onImportLocal: (filePath: string, title: string | null) => Promise<void>;
  onImportUrl: (url: string, title: string | null) => Promise<void>;
  onRefresh: () => void;
  disabled?: boolean;
}

const STATUS_BADGE: Record<IngestStatus, { variant: BadgeVariant; label: string }> = {
  ready: { variant: "verified", label: "ready" },
  parsing: { variant: "teal", label: "parsing" },
  pending: { variant: "warning", label: "pending" },
  failed: { variant: "error", label: "failed" },
};

export function MediaList({
  mediaAssets,
  activeMediaId,
  onSelectMedia,
  onImportLocal,
  onImportUrl,
  onRefresh,
  disabled = false,
}: MediaListProps) {
  const [localDialogOpen, setLocalDialogOpen] = useState(false);
  const [urlDialogOpen, setUrlDialogOpen] = useState(false);
  const [localPath, setLocalPath] = useState("");
  const [localTitle, setLocalTitle] = useState("");
  const [urlValue, setUrlValue] = useState("");
  const [urlTitle, setUrlTitle] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleImportLocalClick = async () => {
    setError(null);
    if (desktopBridge.isDesktop) {
      try {
        const picked = await desktopBridge.pickLocalVideos();
        if (picked.length === 0) return;
        setSubmitting(true);
        for (const item of picked) {
          await onImportLocal(item.path, item.fileName);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to pick local video");
      } finally {
        setSubmitting(false);
      }
      return;
    }
    setLocalDialogOpen(true);
  };

  const handleLocalSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = localPath.trim();
    if (!trimmed) {
      setError("File path is required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onImportLocal(trimmed, localTitle.trim() || null);
      setLocalPath("");
      setLocalTitle("");
      setLocalDialogOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import local file");
    } finally {
      setSubmitting(false);
    }
  };

  const handleUrlSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = urlValue.trim();
    if (!trimmed) {
      setError("Video URL is required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onImportUrl(trimmed, urlTitle.trim() || null);
      setUrlValue("");
      setUrlTitle("");
      setUrlDialogOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import URL");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="border-b border-[#E4E4E7] p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-[#71717A]">
          Media ({mediaAssets.length})
        </span>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            onClick={onRefresh}
            disabled={disabled}
            title="Refresh media status"
            className="px-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[#71717A]" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={handleImportLocalClick}
            disabled={disabled || submitting}
          >
            <FolderOpen className="w-3.5 h-3.5" />
            <span>Import Local</span>
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setError(null);
              setUrlDialogOpen(true);
            }}
            disabled={disabled || submitting}
          >
            <Link2 className="w-3.5 h-3.5" />
            <span>Import URL</span>
          </Button>
        </div>
      </div>

      {error ? <p className="text-xs text-[#B91C1C]">{error}</p> : null}

      {mediaAssets.length === 0 ? (
        <div className="py-4 px-3 rounded-md bg-[#F4F4F5] border border-[#E4E4E7] text-center">
          <p className="text-xs text-[#71717A]">
            No videos in this workspace yet. Import a local file or URL to begin.
          </p>
        </div>
      ) : (
        <div className="space-y-1 max-h-36 overflow-y-auto pr-0.5">
          {mediaAssets.map((asset) => {
            const active = asset.id === activeMediaId;
            const statusInfo = STATUS_BADGE[asset.ingest_status] ?? STATUS_BADGE.pending;
            return (
              <button
                key={asset.id}
                type="button"
                onClick={() => onSelectMedia(asset.id)}
                className={cn(
                  "w-full text-left px-2.5 py-1.5 rounded-md border flex items-center justify-between gap-2 transition-colors cursor-pointer",
                  active
                    ? "bg-[#F0FDFA] border-[#0F766E]/40 text-[#18181B]"
                    : "bg-[#FFFFFF] border-[#E4E4E7] text-[#18181B] hover:bg-[#F4F4F5]",
                )}
              >
                <div className="flex items-center gap-2 min-w-0">
                  <Film className="w-3.5 h-3.5 shrink-0 text-[#71717A]" />
                  <span className="text-[13px] font-medium truncate">{asset.title}</span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  {asset.duration_ms > 0 ? (
                    <span className="font-mono text-xs text-[#71717A] tabular-nums">
                      {formatMs(asset.duration_ms)}
                    </span>
                  ) : null}
                  <Badge variant={statusInfo.variant}>{statusInfo.label}</Badge>
                </div>
              </button>
            );
          })}
        </div>
      )}

      <Dialog
        open={localDialogOpen}
        onClose={() => setLocalDialogOpen(false)}
        title="Import Local Video"
        description="Enter a server-accessible file path to index and stream."
      >
        <form onSubmit={handleLocalSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-[#18181B] mb-1">
              File Path
            </label>
            <input
              type="text"
              value={localPath}
              onChange={(e) => setLocalPath(e.target.value)}
              placeholder="e.g. D:/videos/lecture01.mp4"
              className="w-full h-9 px-3 text-sm font-mono bg-[#FFFFFF] border border-[#E4E4E7] rounded-md focus-visible:outline-2 focus-visible:outline-[#0F766E]"
              autoFocus
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#18181B] mb-1">
              Title (optional)
            </label>
            <input
              type="text"
              value={localTitle}
              onChange={(e) => setLocalTitle(e.target.value)}
              placeholder="Defaults to filename"
              className="w-full h-9 px-3 text-sm bg-[#FFFFFF] border border-[#E4E4E7] rounded-md focus-visible:outline-2 focus-visible:outline-[#0F766E]"
            />
          </div>
          {error ? <p className="text-xs text-[#B91C1C]">{error}</p> : null}
          <div className="flex justify-end gap-2 pt-1">
            <Button
              variant="outline"
              onClick={() => setLocalDialogOpen(false)}
              disabled={submitting}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Importing..." : "Import"}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={urlDialogOpen}
        onClose={() => setUrlDialogOpen(false)}
        title="Import Video URL"
        description="Paste a Bilibili or YouTube URL to download and index."
      >
        <form onSubmit={handleUrlSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-[#18181B] mb-1">
              Video URL
            </label>
            <input
              type="url"
              value={urlValue}
              onChange={(e) => setUrlValue(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full h-9 px-3 text-sm bg-[#FFFFFF] border border-[#E4E4E7] rounded-md focus-visible:outline-2 focus-visible:outline-[#0F766E]"
              autoFocus
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#18181B] mb-1">
              Title (optional)
            </label>
            <input
              type="text"
              value={urlTitle}
              onChange={(e) => setUrlTitle(e.target.value)}
              placeholder="Optional display title"
              className="w-full h-9 px-3 text-sm bg-[#FFFFFF] border border-[#E4E4E7] rounded-md focus-visible:outline-2 focus-visible:outline-[#0F766E]"
            />
          </div>
          {error ? <p className="text-xs text-[#B91C1C]">{error}</p> : null}
          <div className="flex justify-end gap-2 pt-1">
            <Button
              variant="outline"
              onClick={() => setUrlDialogOpen(false)}
              disabled={submitting}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Importing..." : "Import"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
