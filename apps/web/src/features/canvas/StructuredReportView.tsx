import { CitationText } from "@/features/chat/CitationText";
import { useI18n } from "@/lib/i18n";

interface ReportSection {
  heading?: string;
  title?: string;
  body?: string;
  content?: string;
  bullets?: string[];
  citations?: Array<{ media_id?: string; start_ms?: number }>;
}

export interface StructuredReportViewProps {
  content: Record<string, unknown>;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
}

export function StructuredReportView({
  content,
  onSeek,
  defaultMediaId,
}: StructuredReportViewProps) {
  const { t } = useI18n();
  const title =
    typeof content.title === "string" ? content.title : t("canvas.report.defaultTitle");
  const summary = typeof content.summary === "string" ? content.summary : "";
  const sections = Array.isArray(content.sections)
    ? (content.sections as ReportSection[])
    : [];
  const takeaways = Array.isArray(content.key_takeaways)
    ? content.key_takeaways.filter((item): item is string => typeof item === "string")
    : [];

  return (
    <article className="space-y-4">
      <div className="space-y-1.5">
        <h2 className="text-[18px] font-semibold text-ink leading-snug">
          {title}
        </h2>
        {summary ? (
          <p className="text-sm text-muted leading-relaxed">
            <CitationText
              text={summary}
              onSeek={onSeek}
              defaultMediaId={defaultMediaId}
            />
          </p>
        ) : null}
      </div>

      {sections.map((section, idx) => {
        const heading =
          section.heading ?? section.title ?? `${t("canvas.report.section")} ${idx + 1}`;
        const body = section.body ?? section.content ?? "";
        const bullets = Array.isArray(section.bullets)
          ? section.bullets.filter((b): b is string => typeof b === "string")
          : [];

        return (
          <section
            key={idx}
            className="bg-surface border border-border rounded-lg p-3.5 space-y-2"
          >
            <h3 className="text-[13px] font-semibold text-ink">{heading}</h3>
            {body ? (
              <div className="text-sm text-ink">
                <CitationText
                  text={body}
                  onSeek={onSeek}
                  defaultMediaId={defaultMediaId}
                />
              </div>
            ) : null}
            {bullets.length > 0 ? (
              <ul className="space-y-1 text-sm text-ink list-disc list-inside">
                {bullets.map((item, bIdx) => (
                  <li key={bIdx}>
                    <CitationText
                      text={item}
                      onSeek={onSeek}
                      defaultMediaId={defaultMediaId}
                    />
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
        );
      })}

      {takeaways.length > 0 ? (
        <section className="bg-accent-tint border border-accent/20 border-l-4 border-l-accent rounded-lg p-4 space-y-1.5">
          <h3 className="text-[13px] font-semibold text-accent">
            {t("canvas.report.takeaways")}
          </h3>
          <ul className="space-y-1 text-sm text-ink list-disc list-inside">
            {takeaways.map((item, idx) => (
              <li key={idx}>
                <CitationText
                  text={item}
                  onSeek={onSeek}
                  defaultMediaId={defaultMediaId}
                />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </article>
  );
}
