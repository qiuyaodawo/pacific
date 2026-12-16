import { useState, type FormEvent } from "react";
import { Globe, Monitor, Moon, Plus, Settings, Sun, Waves } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { useI18n } from "@/lib/i18n";
import { useTheme } from "@/lib/theme";
import type { Workspace } from "@/types/pacific";

export type AppView = "workbench" | "settings";

export interface TopBarProps {
  workspaces: Workspace[];
  activeWorkspaceId: string | null;
  onSelectWorkspace: (workspaceId: string) => void;
  onCreateWorkspace: (name: string, description: string | null) => Promise<void>;
  activeView: AppView;
  onChangeView: (view: AppView) => void;
  isDesktop: boolean;
}

export function TopBar({
  workspaces,
  activeWorkspaceId,
  onSelectWorkspace,
  onCreateWorkspace,
  activeView,
  onChangeView,
  isDesktop,
}: TopBarProps) {
  const { t } = useI18n();
  const { resolvedTheme, toggleTheme } = useTheme();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setError(t("workspace.nameRequired"));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onCreateWorkspace(trimmed, description.trim() || null);
      setName("");
      setDescription("");
      setDialogOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("workspace.createFailed"));
    } finally {
      setSubmitting(false);
    }
  };

  const isSettings = activeView === "settings";

  return (
    <header className="min-h-13 shrink-0 bg-surface border-b border-border px-4 py-2 flex flex-wrap items-center justify-between gap-2.5">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={() => onChangeView("workbench")}
          className="flex items-center gap-2 shrink-0 cursor-pointer rounded-md focus-visible:outline-2 focus-visible:outline-accent"
          title={t("nav.workbench")}
        >
          <div className="w-7 h-7 rounded-md bg-accent-tint border border-accent-border flex items-center justify-center text-accent">
            <Waves className="w-4 h-4" />
          </div>
          <span className="text-[18px] font-semibold tracking-tight text-ink">
            Pacific
          </span>
        </button>

        <div className="h-4 w-px bg-border shrink-0" />

        <div className="flex items-center gap-1.5">
          <Select
            aria-label={t("nav.workspace")}
            value={activeWorkspaceId ?? ""}
            onChange={(e) => onSelectWorkspace(e.target.value)}
            className="min-w-[160px] max-w-[220px]"
          >
            {workspaces.length === 0 ? (
              <option value="">{t("nav.noWorkspaces")}</option>
            ) : (
              workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))
            )}
          </Select>

          <Button
            variant="outline"
            size="sm"
            onClick={() => setDialogOpen(true)}
            title={t("nav.newWorkspace")}
          >
            <Plus className="w-3.5 h-3.5" />
            <span>{t("nav.newWorkspace")}</span>
          </Button>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <Button
          variant="outline"
          size="sm"
          onClick={toggleTheme}
          title={t("nav.themeToggle")}
          aria-label={t("nav.themeToggle")}
          className="px-2"
        >
          {resolvedTheme === "dark" ? (
            <Sun className="w-3.5 h-3.5" />
          ) : (
            <Moon className="w-3.5 h-3.5" />
          )}
        </Button>

        <Button
          variant={isSettings ? "default" : "outline"}
          size="sm"
          onClick={() => onChangeView(isSettings ? "workbench" : "settings")}
          aria-pressed={isSettings}
          title={t("nav.settings")}
        >
          <Settings className="w-3.5 h-3.5" />
          <span>{t("nav.settings")}</span>
        </Button>

        <Badge variant={isDesktop ? "teal" : "default"}>
          {isDesktop ? (
            <>
              <Monitor className="w-3 h-3" />
              <span>{t("nav.desktop")}</span>
            </>
          ) : (
            <>
              <Globe className="w-3 h-3" />
              <span>{t("nav.web")}</span>
            </>
          )}
        </Badge>
      </div>

      <Dialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        title={t("workspace.createTitle")}
        description={t("workspace.createDescription")}
      >
        <form onSubmit={handleCreate} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-ink mb-1">
              {t("workspace.nameLabel")}
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={t("workspace.namePlaceholder")}
              className="w-full h-9 px-3 text-sm bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent"
              autoFocus
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-ink mb-1">
              {t("workspace.descLabel")}
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              placeholder={t("workspace.descPlaceholder")}
              className="w-full px-3 py-2 text-sm bg-surface border border-border rounded-md focus-visible:outline-2 focus-visible:outline-accent"
            />
          </div>
          {error ? <p className="text-xs text-error">{error}</p> : null}
          <div className="flex justify-end gap-2 pt-1">
            <Button
              variant="outline"
              onClick={() => setDialogOpen(false)}
              disabled={submitting}
            >
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? t("workspace.creating") : t("workspace.create")}
            </Button>
          </div>
        </form>
      </Dialog>
    </header>
  );
}
