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

export function ToolCallCard({ entry }: { entry: ToolCallEntry }) {
  const { t } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const completed = entry.summary !== undefined;

  return (
    <div className="bg-surface border border-border rounded-md overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full px-3 py-2 flex items-center justify-between gap-2 text-left hover:bg-panel transition-colors cursor-pointer"
      >
        <div className="flex items-center gap-2 min-w-0">
          {expanded ? (
            <ChevronDown className="w-3.5 h-3.5 text-muted shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-muted shrink-0" />
          )}
          <Wrench className="w-3.5 h-3.5 text-muted shrink-0" />
          <span className="font-mono text-xs font-medium text-ink truncate">
            {entry.tool}
          </span>
        </div>
        <Badge variant={completed ? "verified" : "teal"}>
          {completed ? t("common.done") : t("common.running")}
        </Badge>
      </button>

      {expanded ? (
        <div className="px-3 py-2 border-t border-border bg-canvas space-y-2 text-xs">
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
