import { ArrowLeft, Check, Cpu, Database, Languages, Monitor, Moon, Sun } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useI18n, type AppLanguage } from "@/lib/i18n";
import { useTheme, type AppTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import type { RetrieverInfo, RuntimeInfo } from "@/types/pacific";

export interface SettingsPageProps {
  runtimes: RuntimeInfo[];
  selectedRuntime: string;
  onSelectRuntime: (runtimeId: string) => void;
  retrievers: RetrieverInfo[];
  selectedRetriever: string;
  onSelectRetriever: (retrieverId: string) => void;
  onBack: () => void;
}

const LANGUAGE_OPTIONS: Array<{
  id: AppLanguage;
  code: string;
  nameKey: "settings.language.en.name" | "settings.language.zh.name";
  detailKey: "settings.language.en.detail" | "settings.language.zh.detail";
}> = [
  {
    id: "en",
    code: "EN",
    nameKey: "settings.language.en.name",
    detailKey: "settings.language.en.detail",
  },
  {
    id: "zh",
    code: "ZH",
    nameKey: "settings.language.zh.name",
    detailKey: "settings.language.zh.detail",
  },
];

const THEME_OPTIONS: Array<{
  id: AppTheme;
  icon: typeof Sun;
  nameKey: "settings.theme.light.name" | "settings.theme.dark.name" | "settings.theme.system.name";
  detailKey:
    | "settings.theme.light.detail"
    | "settings.theme.dark.detail"
    | "settings.theme.system.detail";
}> = [
  {
    id: "light",
    icon: Sun,
    nameKey: "settings.theme.light.name",
    detailKey: "settings.theme.light.detail",
  },
  {
    id: "dark",
    icon: Moon,
    nameKey: "settings.theme.dark.name",
    detailKey: "settings.theme.dark.detail",
  },
  {
    id: "system",
    icon: Monitor,
    nameKey: "settings.theme.system.name",
    detailKey: "settings.theme.system.detail",
  },
];

export function SettingsPage({
  runtimes,
  selectedRuntime,
  onSelectRuntime,
  retrievers,
  selectedRetriever,
  onSelectRetriever,
  onBack,
}: SettingsPageProps) {
  const { lang, setLang, t } = useI18n();
  const { theme, setTheme } = useTheme();

  return (
    <main className="flex-1 min-h-0 overflow-y-auto bg-canvas">
      <div className="max-w-3xl mx-auto px-6 py-8 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-5">
          <div className="space-y-1">
            <h1 className="text-[18px] font-semibold tracking-tight text-ink">
              {t("settings.title")}
            </h1>
            <p className="text-[13px] text-muted">{t("settings.subtitle")}</p>
          </div>
          <Button variant="outline" size="sm" onClick={onBack}>
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>{t("nav.backToWorkbench")}</span>
          </Button>
        </div>

        {/* Application Language */}
        <section className="bg-surface border border-border rounded-lg p-5 space-y-4">
          <div className="flex items-start gap-2.5">
            <div className="w-7 h-7 rounded-md bg-panel border border-border flex items-center justify-center text-ink shrink-0 mt-0.5">
              <Languages className="w-3.5 h-3.5" />
            </div>
            <div className="space-y-0.5">
              <h2 className="text-[14px] font-semibold text-ink">
                {t("settings.language.title")}
              </h2>
              <p className="text-[13px] text-muted">
                {t("settings.language.description")}
              </p>
            </div>
          </div>

          <div
            role="radiogroup"
            aria-label={t("settings.language.title")}
            className="grid grid-cols-1 sm:grid-cols-2 gap-3"
          >
            {LANGUAGE_OPTIONS.map((opt) => {
              const selected = lang === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => setLang(opt.id)}
                  className={cn(
                    "text-left p-3.5 rounded-md border transition-colors cursor-pointer flex items-start justify-between gap-3",
                    selected
                      ? "bg-accent-tint border-accent"
                      : "bg-surface border-border hover:bg-panel",
                  )}
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-[14px] font-medium text-ink">
                        {t(opt.nameKey)}
                      </span>
                      <span className="font-mono text-[12px] text-muted">
                        {opt.code}
                      </span>
                    </div>
                    <p className="text-[12px] text-muted">{t(opt.detailKey)}</p>
                  </div>
                  <div
                    className={cn(
                      "w-4 h-4 rounded-full border flex items-center justify-center shrink-0 mt-0.5",
                      selected
                        ? "bg-accent border-accent text-on-accent"
                        : "border-border bg-surface",
                    )}
                  >
                    {selected ? <Check className="w-2.5 h-2.5" /> : null}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Appearance Theme */}
        <section className="bg-surface border border-border rounded-lg p-5 space-y-4">
          <div className="flex items-start gap-2.5">
            <div className="w-7 h-7 rounded-md bg-panel border border-border flex items-center justify-center text-ink shrink-0 mt-0.5">
              <Moon className="w-3.5 h-3.5" />
            </div>
            <div className="space-y-0.5">
              <h2 className="text-[14px] font-semibold text-ink">
                {t("settings.theme.title")}
              </h2>
              <p className="text-[13px] text-muted">
                {t("settings.theme.description")}
              </p>
            </div>
          </div>

          <div
            role="radiogroup"
            aria-label={t("settings.theme.title")}
            className="grid grid-cols-1 sm:grid-cols-3 gap-3"
          >
            {THEME_OPTIONS.map((opt) => {
              const selected = theme === opt.id;
              const Icon = opt.icon;
              return (
                <button
                  key={opt.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => setTheme(opt.id)}
                  className={cn(
                    "text-left p-3.5 rounded-md border transition-colors cursor-pointer flex items-start justify-between gap-2.5",
                    selected
                      ? "bg-accent-tint border-accent"
                      : "bg-surface border-border hover:bg-panel",
                  )}
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex items-center gap-1.5">
                      <Icon className="w-3.5 h-3.5 text-accent shrink-0" />
                      <span className="text-[14px] font-medium text-ink">
                        {t(opt.nameKey)}
                      </span>
                    </div>
                    <p className="text-[12px] text-muted">{t(opt.detailKey)}</p>
                  </div>
                  <div
                    className={cn(
                      "w-4 h-4 rounded-full border flex items-center justify-center shrink-0 mt-0.5",
                      selected
                        ? "bg-accent border-accent text-on-accent"
                        : "border-border bg-surface",
                    )}
                  >
                    {selected ? <Check className="w-2.5 h-2.5" /> : null}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Agent Runtime */}
        <section className="bg-surface border border-border rounded-lg p-5 space-y-4">
          <div className="flex items-start gap-2.5">
            <div className="w-7 h-7 rounded-md bg-panel border border-border flex items-center justify-center text-ink shrink-0 mt-0.5">
              <Cpu className="w-3.5 h-3.5" />
            </div>
            <div className="space-y-0.5">
              <h2 className="text-[14px] font-semibold text-ink">
                {t("settings.runtime.title")}
              </h2>
              <p className="text-[13px] text-muted">
                {t("settings.runtime.description")}
              </p>
            </div>
          </div>

          <div
            role="radiogroup"
            aria-label={t("settings.runtime.title")}
            className="space-y-2.5"
          >
            {runtimes.map((rt) => {
              const selected = selectedRuntime === rt.id;
              const disabled = !rt.available;
              return (
                <button
                  key={rt.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  disabled={disabled}
                  onClick={() => onSelectRuntime(rt.id)}
                  className={cn(
                    "w-full text-left p-3.5 rounded-md border transition-colors flex items-start justify-between gap-3",
                    disabled
                      ? "bg-canvas border-border opacity-60 cursor-not-allowed"
                      : selected
                        ? "bg-accent-tint border-accent cursor-pointer"
                        : "bg-surface border-border hover:bg-panel cursor-pointer",
                  )}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[14px] font-medium text-ink">
                        {rt.name}
                      </span>
                      <span className="font-mono text-[12px] text-muted">
                        {rt.id}
                      </span>
                      <Badge variant={rt.available ? "verified" : "warning"}>
                        {rt.available ? t("common.available") : t("common.unavailable")}
                      </Badge>
                    </div>
                    {!rt.available && rt.reason ? (
                      <p className="text-[12px] text-warning">{rt.reason}</p>
                    ) : null}
                  </div>
                  <div
                    className={cn(
                      "w-4 h-4 rounded-full border flex items-center justify-center shrink-0 mt-0.5",
                      selected
                        ? "bg-accent border-accent text-on-accent"
                        : "border-border bg-surface",
                    )}
                  >
                    {selected ? <Check className="w-2.5 h-2.5" /> : null}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Retriever Strategy */}
        <section className="bg-surface border border-border rounded-lg p-5 space-y-4">
          <div className="flex items-start gap-2.5">
            <div className="w-7 h-7 rounded-md bg-panel border border-border flex items-center justify-center text-ink shrink-0 mt-0.5">
              <Database className="w-3.5 h-3.5" />
            </div>
            <div className="space-y-0.5">
              <h2 className="text-[14px] font-semibold text-ink">
                {t("settings.retriever.title")}
              </h2>
              <p className="text-[13px] text-muted">
                {t("settings.retriever.description")}
              </p>
            </div>
          </div>

          <div
            role="radiogroup"
            aria-label={t("settings.retriever.title")}
            className="space-y-2.5"
          >
            {retrievers.map((ret) => {
              const selected = selectedRetriever === ret.id;
              return (
                <button
                  key={ret.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => onSelectRetriever(ret.id)}
                  className={cn(
                    "w-full text-left p-3.5 rounded-md border transition-colors cursor-pointer flex items-start justify-between gap-3",
                    selected
                      ? "bg-accent-tint border-accent"
                      : "bg-surface border-border hover:bg-panel",
                  )}
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[14px] font-medium text-ink">
                        {ret.name}
                      </span>
                      <span className="font-mono text-[12px] text-muted">
                        {ret.id}
                      </span>
                    </div>
                    {ret.description ? (
                      <p className="text-[12px] text-muted leading-relaxed">
                        {ret.description}
                      </p>
                    ) : null}
                  </div>
                  <div
                    className={cn(
                      "w-4 h-4 rounded-full border flex items-center justify-center shrink-0 mt-0.5",
                      selected
                        ? "bg-accent border-accent text-on-accent"
                        : "border-border bg-surface",
                    )}
                  >
                    {selected ? <Check className="w-2.5 h-2.5" /> : null}
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        <p className="text-[12px] text-muted">{t("settings.savedHint")}</p>
      </div>
    </main>
  );
}
