import { useState } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { ClaimVerifiedPayload } from "@/types/pacific";

export function ClaimVerificationBadge({ report }: { report: ClaimVerifiedPayload }) {
  const [showIssues, setShowIssues] = useState(false);

  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-2 flex-wrap">
        <Badge variant={report.passed ? "verified" : "warning"}>
          {report.passed ? (
            <CheckCircle2 className="w-3 h-3" />
          ) : (
            <AlertTriangle className="w-3 h-3" />
          )}
          <span className="tabular-nums">
            Claims verified: {report.verified_claims}/{report.total_claims}
          </span>
        </Badge>

        {report.issues.length > 0 ? (
          <button
            type="button"
            onClick={() => setShowIssues((prev) => !prev)}
            className="text-xs text-[#B45309] hover:underline cursor-pointer"
          >
            {showIssues ? "Hide issues" : `View ${report.issues.length} issue(s)`}
          </button>
        ) : null}
      </div>

      {showIssues && report.issues.length > 0 ? (
        <ul className="text-xs text-[#B45309] bg-[#FFFBEB] border border-[#FDE68A] rounded-md p-2.5 space-y-1 list-disc list-inside">
          {report.issues.map((issue, idx) => (
            <li key={idx}>{issue}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
