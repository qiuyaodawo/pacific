import { CitationText } from "@/features/chat/CitationText";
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
  const title = typeof content.title === "string" ? content.title : "Comparison Matrix";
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
        <h2 className="text-[18px] font-semibold text-[#18181B]">{title}</h2>
        {summary ? <p className="text-sm text-[#71717A]">{summary}</p> : null}
      </div>

      {matrix.length > 0 && videos.length > 0 ? (
        <div className="overflow-x-auto bg-[#FFFFFF] border border-[#E4E4E7] rounded-lg">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-[#F4F4F5] border-b border-[#E4E4E7]">
                <th className="px-3 py-2 font-semibold text-[#18181B] w-[130px] align-top">
                  Criterion
                </th>
                {videos.map((v) => (
                  <th
                    key={v.media_id}
                    className="px-3 py-2 font-semibold text-[#18181B] min-w-[160px] align-top break-words"
                  >
                    {v.title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {matrix.map((row, rIdx) => (
                <tr key={rIdx} className="border-b border-[#E4E4E7] last:border-b-0 align-top">
                  <td className="px-3 py-2.5 font-medium text-[#18181B] w-[130px] align-top break-words">
                    {row.criterion}
                  </td>
                  {videos.map((v) => {
                    const cell = row.cells?.find((c) => c.media_id === v.media_id);
                    if (!cell) {
                      return (
                        <td key={v.media_id} className="px-3 py-2.5 text-[#71717A]">
                          —
                        </td>
                      );
                    }
                    return (
                      <td key={v.media_id} className="px-3 py-2.5 text-[#18181B] space-y-1">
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
                            className="inline-flex items-center px-1.5 py-0.5 rounded bg-[#F0FDFA] text-[#0F766E] border border-[#CCFBF1] font-mono text-xs tabular-nums hover:bg-[#CCFBF1] cursor-pointer"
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
        <p className="text-xs text-[#71717A]">No comparison rows available.</p>
      ) : (
        <div className="overflow-x-auto bg-[#FFFFFF] border border-[#E4E4E7] rounded-lg">
          <table className="w-full text-left border-collapse text-[13px]">
            {columns.length > 0 ? (
              <thead>
                <tr className="bg-[#F4F4F5] border-b border-[#E4E4E7]">
                  {columns.map((col, idx) => (
                    <th
                      key={idx}
                      className="px-3 py-2 font-semibold text-[#18181B] whitespace-nowrap"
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
                    className="border-b border-[#E4E4E7] last:border-b-0 align-top"
                  >
                    {cells.map((cell, cIdx) => (
                      <td key={cIdx} className="px-3 py-2.5 text-[#18181B]">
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
        <div className="bg-[#FFFFFF] border border-[#E4E4E7] rounded-lg p-3 space-y-1">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-[#71717A]">
            Recommendation
          </h3>
          <p className="text-[13px] text-[#18181B] leading-relaxed">{recommendation}</p>
        </div>
      ) : null}
    </div>
  );
}
