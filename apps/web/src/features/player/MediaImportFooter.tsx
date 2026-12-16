import { useState, type FormEvent } from "react";
import { FolderOpen, Link2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { desktopBridge } from "@/lib/bridge";
import { useI18n } from "@/lib/i18n";

export interface MediaImportFooterProps {
  onImportLocal: (filePath: string, title: string | null) => Promise<void>;
  onImportUrl: (url: string, title: string | null) => Promise<void>;
  disabled?: boolean;
}

export function MediaImportFooter({
  onImportLocal,
  onImportUrl,
  disabled = false,
}: MediaImportFooterProps) {
  const { t } = useI18n();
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
        setError(err instanceof Error ? err.message : t("media.localDialog.pickFailed"));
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
      setError(t("media.localDialog.pathRequired"));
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
      setError(err instanceof Error ? err.message : t("media.localDialog.failed"));
    } finally {
      setSubmitting(false);
    }
  };

  const handleUrlSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = urlValue.trim();
    if (!trimmed) {
      setError(t("media.urlDialog.urlRequired"));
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
      setError(err instanceof Error ? err.message : t("media.urlDialog.failed"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="px-3 pt-2 pb-3 bg-surface shrink-0 space-y-1.5">
      {error && !localDialogOpen && !urlDialogOpen ? (
        <p className="text-xs text-error">{error}</p>
      ) : null}

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => void handleImportLocalClick()}
          disabled={disabled || submitting}
          className="flex-1 flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-lg border border-border bg-panel/60 hover:bg-panel text-xs font-medium text-ink shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors cursor-pointer disabled:opacity-50 disabled:pointer-events-none"
        >
          <FolderOpen className="w-3.5 h-3.5 text-muted" />
          <span>{t("media.importLocal")}</span>
        </button>

        <button
          type="button"
          onClick={() => {
            setError(null);
            setUrlDialogOpen(true);
          }}
          disabled={disabled || submitting}
          className="flex-1 flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-lg border border-border bg-panel/60 hover:bg-panel text-xs font-medium text-ink shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors cursor-pointer disabled:opacity-50 disabled:pointer-events-none"
        >
          <Link2 className="w-3.5 h-3.5 text-muted" />
          <span>{t("media.importUrl")}</span>
        </button>
      </div>

      <Dialog
        open={localDialogOpen}
        onClose={() => setLocalDialogOpen(false)}
        title={t("media.localDialog.title")}
        description={t("media.localDialog.description")}
      >
        <form onSubmit={handleLocalSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-ink mb-1">
              {t("media.localDialog.pathLabel")}
            </label>
            <input
              type="text"
              value={localPath}
              onChange={(e) => setLocalPath(e.target.value)}
              placeholder={t("media.localDialog.pathPlaceholder")}
              className="w-full h-9 px-3 text-sm font-mono bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent"
              autoFocus
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-ink mb-1">
              {t("media.localDialog.titleLabel")}
            </label>
            <input
              type="text"
              value={localTitle}
              onChange={(e) => setLocalTitle(e.target.value)}
              placeholder={t("media.localDialog.titlePlaceholder")}
              className="w-full h-9 px-3 text-sm bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent"
            />
          </div>
          {error ? <p className="text-xs text-error">{error}</p> : null}
          <div className="flex justify-end gap-2 pt-1">
            <Button
              variant="outline"
              onClick={() => setLocalDialogOpen(false)}
              disabled={submitting}
            >
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? t("media.importing") : t("media.import")}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={urlDialogOpen}
        onClose={() => setUrlDialogOpen(false)}
        title={t("media.urlDialog.title")}
        description={t("media.urlDialog.description")}
      >
        <form onSubmit={handleUrlSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-ink mb-1">
              {t("media.urlDialog.urlLabel")}
            </label>
            <input
              type="url"
              value={urlValue}
              onChange={(e) => setUrlValue(e.target.value)}
              placeholder={t("media.urlDialog.urlPlaceholder")}
              className="w-full h-9 px-3 text-sm bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent"
              autoFocus
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-ink mb-1">
              {t("media.urlDialog.titleLabel")}
            </label>
            <input
              type="text"
              value={urlTitle}
              onChange={(e) => setUrlTitle(e.target.value)}
              placeholder={t("media.urlDialog.titlePlaceholder")}
              className="w-full h-9 px-3 text-sm bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent"
            />
          </div>
          {error ? <p className="text-xs text-error">{error}</p> : null}
          <div className="flex justify-end gap-2 pt-1">
            <Button
              variant="outline"
              onClick={() => setUrlDialogOpen(false)}
              disabled={submitting}
            >
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? t("media.importing") : t("media.import")}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
