import { useState } from "react";
import { ChevronDown, ChevronRight, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";

export interface ToolCallEntry {
  call_id: string;
  tool: string;
  args: Record<string, unknown>;
  summary?: string;
}

export function ToolCallCard({ entry }: { entry: ToolCallEntry }) {
  const [expanded, setExpanded] = useState(false);
  const completed = entry.summary !== undefined;

  return (
    <div className="bg-[#FFFFFF] border border-[#E4E4E7] rounded-md overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="w-full px-3 py-2 flex items-center justify-between gap-2 text-left hover:bg-[#F4F4F5] transition-colors cursor-pointer"
      >
        <div className="flex items-center gap-2 min-w-0">
          {expanded ? (
            <ChevronDown className="w-3.5 h-3.5 text-[#71717A] shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-[#71717A] shrink-0" />
          )}
          <Wrench className="w-3.5 h-3.5 text-[#71717A] shrink-0" />
          <span className="font-mono text-xs font-medium text-[#18181B] truncate">
            {entry.tool}
          </span>
        </div>
        <Badge variant={completed ? "verified" : "teal"}>
          {completed ? "done" : "running"}
        </Badge>
      </button>

      {expanded ? (
        <div className="px-3 py-2 border-t border-[#E4E4E7] bg-[#FAFAFA] space-y-2 text-xs">
          <div>
            <div className="text-[11px] font-medium text-[#71717A] mb-1">Arguments</div>
            <pre className="font-mono text-[11px] text-[#18181B] bg-[#FFFFFF] border border-[#E4E4E7] rounded-sm p-2 overflow-x-auto">
              {JSON.stringify(entry.args, null, 2)}
            </pre>
          </div>
          {entry.summary !== undefined ? (
            <div>
              <div className="text-[11px] font-medium text-[#71717A] mb-1">Result</div>
              <p className="text-xs text-[#18181B] whitespace-pre-wrap">{entry.summary}</p>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
