import { useState } from "react";
import { ChevronDown, ChevronRight, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useI18n } from "@/lib/i18n";

export interface ToolCallEntry {
  call_id: string;
  tool: string;
  args: Record<string, unknown>;
  summary?: string;
}

export function ToolCallCard({
  entry,
  turnStreaming = true,
}: {
  entry: ToolCallEntry;
  turnStreaming?: boolean;
}) {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const completed = entry.summary !== undefined || !turnStreaming;

  return (
    <div className="text-xs">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="inline-flex items-center gap-1.5 py-1 text-muted hover:text-ink transition-colors cursor-pointer"
      >
        <Wrench className="w-3 h-3 shrink-0" />
        <span className="font-mono text-xs">{entry.tool}</span>
        <Badge variant={completed ? "verified" : "teal"} className="px-1.5 py-0 text-[10px]">
          {completed ? t("common.done") : t("common.running")}
        </Badge>
        {expanded ? (
          <ChevronDown className="w-3 h-3 shrink-0" />
        ) : (
          <ChevronRight className="w-3 h-3 shrink-0" />
        )}
      </button>

      {expanded ? (
        <div className="mt-1.5 p-3 rounded-lg border border-border bg-canvas space-y-2 text-xs">
          <div>
            <div className="text-[11px] font-medium text-muted mb-1">
              {t("chat.tool.arguments")}
            </div>
            <pre className="font-mono text-[11px] text-ink bg-surface border border-border rounded-sm p-2 overflow-x-auto">
              {JSON.stringify(entry.args, null, 2)}
            </pre>
          </div>
          {entry.summary !== undefined ? (
            <div>
              <div className="text-[11px] font-medium text-muted mb-1">
                {t("chat.tool.result")}
              </div>
              <p className="text-xs text-ink whitespace-pre-wrap">{entry.summary}</p>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
