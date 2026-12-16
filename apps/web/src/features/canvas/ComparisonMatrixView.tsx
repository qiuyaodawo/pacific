import { CitationText } from "@/features/chat/CitationText";
import { useI18n } from "@/lib/i18n";
import { formatMs } from "@/lib/utils";

export interface ComparisonMatrixViewProps {
  content: Record<string, unknown>;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
}

interface MatrixVideo {
  media_id: string;
  title: string;
  duration_ms?: number;
}

interface MatrixCell {
  media_id: string;
  value: string;
  score?: number;
  citation_ms?: number;
}

interface MatrixRow {
  criterion: string;
  cells: MatrixCell[];
}

export function ComparisonMatrixView({
  content,
  onSeek,
  defaultMediaId,
}: ComparisonMatrixViewProps) {
  const { t } = useI18n();
  const title =
    typeof content.title === "string" ? content.title : t("canvas.matrix.defaultTitle");
  const summary = typeof content.summary === "string" ? content.summary : "";
  const recommendation =
    typeof content.recommendation === "string" ? content.recommendation : "";

  const videos = Array.isArray(content.videos) ? (content.videos as MatrixVideo[]) : [];
  const matrix = Array.isArray(content.matrix) ? (content.matrix as MatrixRow[]) : [];

  const columns = Array.isArray(content.columns)
    ? content.columns.filter((c): c is string => typeof c === "string")
    : [];
  const rows = Array.isArray(content.rows)
    ? (content.rows as Array<Record<string, unknown> | unknown[]>)
    : [];

  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h2 className="text-[18px] font-semibold text-ink">{title}</h2>
        {summary ? <p className="text-sm text-muted">{summary}</p> : null}
      </div>

      {matrix.length > 0 && videos.length > 0 ? (
        <div className="overflow-x-auto bg-surface border border-border rounded-lg">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-panel border-b border-border">
                <th className="px-3 py-2 font-semibold text-ink w-[130px] align-top">
                  {t("canvas.matrix.criterion")}
                </th>
                {videos.map((v) => (
                  <th
                    key={v.media_id}
                    className="px-3 py-2 font-semibold text-ink min-w-[160px] align-top break-words"
                  >
                    {v.title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.map((row, rIdx) => (
                <tr key={rIdx} className="border-b border-border last:border-b-0 align-top">
                  <td className="px-3 py-2.5 font-medium text-ink w-[130px] align-top break-words">
                    {row.criterion}
                  </td>
                  {videos.map((v) => {
                    const cell = row.cells?.find((c) => c.media_id === v.media_id);
                    if (!cell) {
                      return (
                        <td key={v.media_id} className="px-3 py-2.5 text-muted">
                          —
                        </td>
                      );
                    }
                    return (
                      <td key={v.media_id} className="px-3 py-2.5 text-ink space-y-1">
                        <div>
                          <CitationText
                            text={cell.value}
                            onSeek={onSeek}
                            defaultMediaId={cell.media_id}
                          />
                        </div>
                        {typeof cell.citation_ms === "number" ? (
                          <button
                            type="button"
                            onClick={() => onSeek(cell.citation_ms ?? 0, cell.media_id)}
                            className="inline-flex items-center px-1.5 py-0.5 rounded bg-accent-tint text-accent border border-accent-border font-mono text-xs tabular-nums hover:bg-accent-border cursor-pointer"
                          >
                            [{formatMs(cell.citation_ms)}]
                          </button>
                        ) : null}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : columns.length === 0 && rows.length === 0 ? (
        <p className="text-xs text-muted">{t("canvas.matrix.empty")}</p>
      ) : (
        <div className="overflow-x-auto bg-surface border border-border rounded-lg">
          <table className="w-full text-left border-collapse text-[13px]">
            {columns.length > 0 ? (
              <thead>
                <tr className="bg-panel border-b border-border">
                  {columns.map((col, idx) => (
                    <th
                      key={idx}
                      className="px-3 py-2 font-semibold text-ink whitespace-nowrap"
                    >
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
            ) : null}
            <tbody>
              {rows.map((row, rIdx) => {
                const cells = Array.isArray(row)
                  ? row
                  : columns.map((col) => row[col] ?? "");
                const rowMediaId =
                  !Array.isArray(row) && typeof row.media_id === "string"
                    ? row.media_id
                    : defaultMediaId;

                return (
                  <tr
                    key={rIdx}
                    className="border-b border-border last:border-b-0 align-top"
                  >
                    {cells.map((cell, cIdx) => (
                      <td key={cIdx} className="px-3 py-2.5 text-ink">
                        <CitationText
                          text={String(cell ?? "")}
                          onSeek={onSeek}
                          defaultMediaId={rowMediaId}
                        />
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {recommendation ? (
        <div className="bg-surface border border-border rounded-lg p-3 space-y-1">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">
            {t("canvas.matrix.recommendation")}
          </h3>
          <p className="text-[13px] text-ink leading-relaxed">{recommendation}</p>
        </div>
      ) : null}
    </div>
  );
}
