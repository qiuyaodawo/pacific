import { Play, RefreshCw, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
  return (
    <div className="p-3 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-[#71717A] flex items-center gap-1.5">
          <Sparkles className="w-3.5 h-3.5" />
          <span>Skills ({skills.length})</span>
        </span>
        <Button
          variant="ghost"
          size="sm"
          onClick={onReloadSkills}
          disabled={disabled}
          title="Reload skills"
          className="px-1.5"
        >
          <RefreshCw className="w-3.5 h-3.5 text-[#71717A]" />
        </Button>
      </div>

      {skills.length === 0 ? (
        <p className="text-xs text-[#71717A]">No skills loaded.</p>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {skills.map((skill) => {
            const active = skill.id === activeSkillId;
            return (
              <button
                key={skill.id}
                type="button"
                disabled={disabled}
                onClick={() => onRunSkill(skill)}
                title={skill.description}
                className={cn(
                  "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-xs font-medium transition-colors cursor-pointer",
                  "disabled:opacity-50 disabled:cursor-not-allowed",
                  active
                    ? "bg-[#0F766E] text-white border-[#0F766E]"
                    : "bg-[#FFFFFF] text-[#18181B] border-[#E4E4E7] hover:bg-[#F4F4F5]",
                )}
              >
                <Play className="w-3 h-3 shrink-0" />
                <span>{skill.name}</span>
                <Badge
                  variant={active ? "default" : "default"}
                  className={cn(
                    "px-1 py-0 text-[10px]",
                    active ? "bg-white/20 text-white border-transparent" : "",
                  )}
                >
                  {skill.artifact_renderer}
                </Badge>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
