import { ListChecks, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import type { PlanUpdatedPayload } from "@/types/pacific";

export interface PlanConfirmationCardProps {
  plan: PlanUpdatedPayload;
  onApprove: (threadId: string, planSteps: string[]) => void;
  disabled?: boolean;
}

export function PlanConfirmationCard({
  plan,
  onApprove,
  disabled = false,
}: PlanConfirmationCardProps) {
  const { t } = useI18n();
  return (
    <div className="bg-surface border border-accent/40 rounded-lg p-3.5 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[13px] font-semibold text-ink">
          <ListChecks className="w-4 h-4 text-accent" />
          <span>{t("chat.plan.title")}</span>
        </div>
        {plan.awaiting_confirmation ? (
          <span className="text-xs font-medium text-accent">
            {t("chat.plan.awaiting")}
          </span>
        ) : null}
      </div>

      <ol className="space-y-1 text-[13px] text-ink list-decimal list-inside">
        {plan.plan_steps.map((step, idx) => (
          <li key={idx}>{step}</li>
        ))}
      </ol>

      {plan.awaiting_confirmation && plan.thread_id ? (
        <div className="flex justify-end pt-1">
          <Button
            size="sm"
            disabled={disabled}
            onClick={() => onApprove(plan.thread_id as string, plan.plan_steps)}
          >
            <Play className="w-3.5 h-3.5" />
            <span>{t("chat.plan.approve")}</span>
          </Button>
        </div>
      ) : null}
    </div>
  );
}
