import { useState } from "react";
import { Download, FileText, PanelRightClose } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { ComparisonMatrixView } from "@/features/canvas/ComparisonMatrixView";
import { MarkdownView } from "@/features/canvas/MarkdownView";
import { StructuredReportView } from "@/features/canvas/StructuredReportView";
import { StudyDeckView } from "@/features/canvas/StudyDeckView";
import { api } from "@/lib/api";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import type { ArtifactRecord, ExportFormat } from "@/types/pacific";

export interface CanvasPaneProps {
  artifacts: ArtifactRecord[];
  activeArtifactId: string | null;
  onSelectArtifact: (artifactId: string) => void;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
  onClose?: () => void;
}

const EXPORTERS: Array<{ id: ExportFormat; labelKey: TranslationKey }> = [
  { id: "markdown_with_frames", labelKey: "canvas.exporter.markdown" },
  { id: "obsidian_note", labelKey: "canvas.exporter.obsidian" },
  { id: "json_export", labelKey: "canvas.exporter.json" },
];

export function CanvasPane({
  artifacts,
  activeArtifactId,
  onSelectArtifact,
  onSeek,
  defaultMediaId,
  onClose,
}: CanvasPaneProps) {
  const { t } = useI18n();
  const [selectedExporter, setSelectedExporter] =
    useState<ExportFormat>("markdown_with_frames");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const activeArtifact =
    artifacts.find((a) => a.id === activeArtifactId) ??
    artifacts[artifacts.length - 1] ??
    null;

  const handleExport = async () => {
    if (!activeArtifact) return;
    setExporting(true);
    setExportError(null);
    try {
      const result = await api.exportArtifact(activeArtifact.id, selectedExporter);
      const blob = new Blob([result.content], { type: result.mime_type });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = result.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : t("canvas.exportFailed"));
    } finally {
      setExporting(false);
    }
  };

  return (
    <aside className="flex flex-col flex-1 bg-surface border-l border-border min-h-0 min-w-0 overflow-hidden">
      <div className="h-11 shrink-0 px-4 bg-surface border-b border-border flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 shrink-0">
          <FileText className="w-4 h-4 text-accent shrink-0" />
          <span className="text-[13px] font-semibold text-ink whitespace-nowrap">
            {t("canvas.heading")}
          </span>
        </div>

        <div className="flex items-center gap-1.5 min-w-0">
          {artifacts.length > 0 && activeArtifact ? (
            <Select
              aria-label={t("canvas.versionAria")}
              value={activeArtifact.id}
              onChange={(e) => onSelectArtifact(e.target.value)}
              className="h-7 text-xs max-w-[190px]"
            >
              {artifacts.map((art) => (
                <option key={art.id} value={art.id}>
                  v{art.version} · {art.skill_id}
                </option>
              ))}
            </Select>
          ) : null}
          {onClose ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={onClose}
              title={t("nav.closeCanvas")}
              aria-label={t("nav.closeCanvas")}
              className="hidden lg:inline-flex px-1.5 shrink-0"
            >
              <PanelRightClose className="w-3.5 h-3.5 text-muted" />
            </Button>
          ) : null}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto pane-scroll p-5 space-y-4">
        {activeArtifact ? (
          <div className="flex flex-wrap items-center justify-end gap-1.5">
            <Select
              aria-label={t("canvas.exportFormatAria")}
              value={selectedExporter}
              onChange={(e) => setSelectedExporter(e.target.value as ExportFormat)}
              className="h-7 text-xs"
            >
              {EXPORTERS.map((exp) => (
                <option key={exp.id} value={exp.id}>
                  {t(exp.labelKey)}
                </option>
              ))}
            </Select>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void handleExport()}
              disabled={exporting}
            >
              <Download className="w-3.5 h-3.5" />
              <span>{exporting ? t("canvas.exporting") : t("canvas.export")}</span>
            </Button>
          </div>
        ) : null}

        {exportError ? (
          <p className="px-3 py-2 rounded-lg text-xs text-error bg-error-tint border border-error-border">
            {exportError}
          </p>
        ) : null}

        {!activeArtifact ? (
          <div className="mt-12 p-5 bg-surface border border-border rounded-lg text-center space-y-2">
            <FileText className="w-5 h-5 text-muted mx-auto" />
            <h3 className="text-sm font-semibold text-ink">
              {t("canvas.emptyTitle")}
            </h3>
            <p className="text-xs text-muted leading-relaxed">
              {t("canvas.emptyBody")}
            </p>
          </div>
        ) : activeArtifact.renderer_type === "study_deck" ? (
          <StudyDeckView
            content={activeArtifact.content_json}
            onSeek={onSeek}
            defaultMediaId={defaultMediaId}
          />
        ) : activeArtifact.renderer_type === "comparison_matrix" ? (
          <ComparisonMatrixView
            content={activeArtifact.content_json}
            onSeek={onSeek}
            defaultMediaId={defaultMediaId}
          />
        ) : activeArtifact.renderer_type === "markdown" ? (
          <MarkdownView
            content={activeArtifact.content_json}
            onSeek={onSeek}
            defaultMediaId={defaultMediaId}
          />
        ) : (
          <StructuredReportView
            content={activeArtifact.content_json}
            onSeek={onSeek}
            defaultMediaId={defaultMediaId}
          />
        )}
      </div>
    </aside>
  );
}
