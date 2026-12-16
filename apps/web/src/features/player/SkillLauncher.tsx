import { Play, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { SkillManifest } from "@/types/pacific";

export interface SkillLauncherProps {
  skills: SkillManifest[];
  activeSkillId: string | null;
  onRunSkill: (skill: SkillManifest) => void;
  onReloadSkills: () => void;
  disabled?: boolean;
}

export function SkillLauncher({
  skills,
  activeSkillId,
  onRunSkill,
  onReloadSkills,
  disabled = false,
}: SkillLauncherProps) {
  const { t } = useI18n();

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-muted">
          {t("skills.heading")} ({skills.length})
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={onReloadSkills}
          disabled={disabled}
          title={t("skills.reloadTitle")}
          className="px-1.5 h-6"
        >
          <RefreshCw className="w-3.5 h-3.5 text-muted" />
        </Button>
      </div>

      {skills.length === 0 ? (
        <div className="py-6 px-3 rounded-lg bg-canvas border border-border text-center">
          <p className="text-xs text-muted">{t("skills.empty")}</p>
        </div>
      ) : (
        <div className="space-y-2">
          {skills.map((skill) => {
            const active = skill.id === activeSkillId;
            return (
              <button
                key={skill.id}
                type="button"
                disabled={disabled}
                onClick={() => onRunSkill(skill)}
                className={cn(
                  "w-full text-left p-2.5 rounded-lg border transition-colors cursor-pointer space-y-1",
                  "disabled:opacity-50 disabled:cursor-not-allowed",
                  active
                    ? "bg-accent-tint border-accent/40"
                    : "bg-surface border-border hover:bg-panel",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <Play
                      className={cn(
                        "w-3 h-3 shrink-0",
                        active ? "text-accent" : "text-muted",
                      )}
                    />
                    <span
                      className={cn(
                        "text-[13px] truncate",
                        active
                          ? "font-semibold text-accent"
                          : "font-medium text-ink",
                      )}
                    >
                      {skill.name}
                    </span>
                  </div>
                  <Badge variant={active ? "teal" : "default"} className="shrink-0">
                    {skill.artifact_renderer}
                  </Badge>
                </div>
                {skill.description ? (
                  <p className="text-xs text-muted line-clamp-2 leading-relaxed">
                    {skill.description}
                  </p>
                ) : null}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
