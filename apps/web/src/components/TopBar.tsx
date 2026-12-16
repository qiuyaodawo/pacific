import { useEffect, useState, type FormEvent } from "react";
import {
  Copy,
  Globe,
  Minus,
  Monitor,
  Moon,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  Settings,
  Square,
  Sun,
  Waves,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import { desktopBridge } from "@/lib/bridge";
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
  canvasOpen: boolean;
  onToggleCanvas: () => void;
  artifactCount: number;
  isDesktop: boolean;
}

export function TopBar({
  workspaces,
  activeWorkspaceId,
  onSelectWorkspace,
  onCreateWorkspace,
  activeView,
  onChangeView,
  canvasOpen,
  onToggleCanvas,
  artifactCount,
  isDesktop,
}: TopBarProps) {
  const { t } = useI18n();
  const { resolvedTheme, toggleTheme } = useTheme();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isMaximized, setIsMaximized] = useState(false);

  useEffect(() => {
    if (!isDesktop) return;
    let active = true;
    void desktopBridge.isWindowMaximized().then((max) => {
      if (active) setIsMaximized(max);
    });
    return () => {
      active = false;
    };
  }, [isDesktop]);

  const handleToggleMaximize = async () => {
    const next = await desktopBridge.toggleMaximizeWindow();
    setIsMaximized(next);
  };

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
    <header
      onDoubleClick={isDesktop ? () => void handleToggleMaximize() : undefined}
      className={`min-h-13 shrink-0 bg-surface border-b border-border px-4 py-2 flex flex-wrap items-center justify-between gap-2.5${isDesktop ? " app-drag" : ""}`}
    >
      <div className="flex items-center gap-3 min-w-0 app-no-drag">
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

      <div className="flex items-center gap-2 shrink-0 app-no-drag">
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

        {!isSettings ? (
          <Button
            variant={canvasOpen ? "secondary" : "outline"}
            size="sm"
            onClick={onToggleCanvas}
            aria-pressed={canvasOpen}
            title={canvasOpen ? t("nav.closeCanvas") : t("nav.openCanvas")}
            className="hidden lg:inline-flex"
          >
            {canvasOpen ? (
              <PanelRightClose className="w-3.5 h-3.5" />
            ) : (
              <PanelRightOpen className="w-3.5 h-3.5" />
            )}
            <span>{canvasOpen ? t("nav.closeCanvas") : t("nav.openCanvas")}</span>
            {artifactCount > 0 ? (
              <span className="font-mono text-[11px] px-1 rounded bg-accent-tint text-accent tabular-nums">
                {artifactCount}
              </span>
            ) : null}
          </Button>
        ) : null}

        {isDesktop ? (
          <>
            <div className="h-4 w-px bg-border mx-0.5 shrink-0" />
            <div className="flex items-center gap-0.5" role="group" aria-label="Window controls">
              <button
                type="button"
                onClick={() => void desktopBridge.minimizeWindow()}
                title="Minimize"
                aria-label="Minimize"
                className="w-8 h-7 rounded-md flex items-center justify-center text-muted hover:text-ink hover:bg-panel transition-colors cursor-pointer"
              >
                <Minus className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => void handleToggleMaximize()}
                title={isMaximized ? "Restore" : "Maximize"}
                aria-label={isMaximized ? "Restore" : "Maximize"}
                className="w-8 h-7 rounded-md flex items-center justify-center text-muted hover:text-ink hover:bg-panel transition-colors cursor-pointer"
              >
                {isMaximized ? (
                  <Copy className="w-3 h-3" />
                ) : (
                  <Square className="w-3 h-3" />
                )}
              </button>
              <button
                type="button"
                onClick={() => void desktopBridge.closeWindow()}
                title="Close"
                aria-label="Close"
                className="w-8 h-7 rounded-md flex items-center justify-center text-muted hover:text-white hover:bg-[#DC2626] transition-colors cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </>
        ) : null}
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
