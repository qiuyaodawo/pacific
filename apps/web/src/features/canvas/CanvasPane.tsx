import { useState } from "react";
import { Download, FileText } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { ComparisonMatrixView } from "@/features/canvas/ComparisonMatrixView";
import { MarkdownView } from "@/features/canvas/MarkdownView";
import { StructuredReportView } from "@/features/canvas/StructuredReportView";
import { StudyDeckView } from "@/features/canvas/StudyDeckView";
import { api } from "@/lib/api";
import type { ArtifactRecord, ExportFormat } from "@/types/pacific";

export interface CanvasPaneProps {
  artifacts: ArtifactRecord[];
  activeArtifactId: string | null;
  onSelectArtifact: (artifactId: string) => void;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
}

const EXPORTERS: Array<{ id: ExportFormat; label: string }> = [
  { id: "markdown_with_frames", label: "Markdown + Frames" },
  { id: "obsidian_note", label: "Obsidian Note" },
  { id: "json_export", label: "JSON Export" },
];

export function CanvasPane({
  artifacts,
  activeArtifactId,
  onSelectArtifact,
  onSeek,
  defaultMediaId,
}: CanvasPaneProps) {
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
      setExportError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(false);
    }
  };

  return (
    <aside className="flex flex-col bg-[#FAFAFA] border-l border-[#E4E4E7] min-h-0 min-w-0">
      <div className="h-10 shrink-0 px-3.5 bg-[#FFFFFF] border-b border-[#E4E4E7] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[13px] font-semibold text-[#18181B]">
            Artifact Canvas
          </span>
          {activeArtifact ? (
            <Badge variant="default">{activeArtifact.renderer_type}</Badge>
          ) : null}
        </div>

        {artifacts.length > 0 && activeArtifact ? (
          <div className="flex items-center gap-1.5 shrink-0">
            <Select
              aria-label="Artifact version"
              value={activeArtifact.id}
              onChange={(e) => onSelectArtifact(e.target.value)}
              className="h-7 text-xs"
            >
              {artifacts.map((art) => (
                <option key={art.id} value={art.id}>
                  v{art.version} · {art.skill_id}
                </option>
              ))}
            </Select>
          </div>
        ) : null}
      </div>

      {activeArtifact ? (
        <div className="px-3.5 py-2 bg-[#FFFFFF] border-b border-[#E4E4E7] flex items-center justify-between gap-2">
          <Select
            aria-label="Export format"
            value={selectedExporter}
            onChange={(e) => setSelectedExporter(e.target.value as ExportFormat)}
            className="h-7 text-xs"
          >
            {EXPORTERS.map((exp) => (
              <option key={exp.id} value={exp.id}>
                {exp.label}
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
            <span>{exporting ? "Exporting..." : "Export"}</span>
          </Button>
        </div>
      ) : null}

      {exportError ? (
        <p className="px-3.5 py-1.5 text-xs text-[#B91C1C] bg-[#FEF2F2] border-b border-[#FECACA]">
          {exportError}
        </p>
      ) : null}

      <div className="flex-1 overflow-y-auto p-4">
        {!activeArtifact ? (
          <div className="mt-12 p-5 bg-[#FFFFFF] border border-[#E4E4E7] rounded-lg text-center space-y-2">
            <FileText className="w-5 h-5 text-[#71717A] mx-auto" />
            <h3 className="text-sm font-semibold text-[#18181B]">
              No artifact generated yet
            </h3>
            <p className="text-xs text-[#71717A] leading-relaxed">
              Run a Skill or ask for a structured report, study deck, or cross-video
              comparison to populate this canvas.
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
