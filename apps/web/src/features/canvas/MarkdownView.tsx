import { CitationText } from "@/features/chat/CitationText";

export interface MarkdownViewProps {
  content: Record<string, unknown>;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
}

export function MarkdownView({
  content,
  onSeek,
  defaultMediaId,
}: MarkdownViewProps) {
  const markdown =
    typeof content.markdown === "string"
      ? content.markdown
      : typeof content.content === "string"
        ? content.content
        : JSON.stringify(content, null, 2);

  const lines = markdown.split(/\r?\n/);

  return (
    <div className="bg-[#FFFFFF] border border-[#E4E4E7] rounded-lg p-4 space-y-2 text-sm text-[#18181B]">
      {lines.map((line, idx) => {
        if (line.startsWith("### ")) {
          return (
            <h3 key={idx} className="text-sm font-semibold text-[#18181B] pt-2">
              {line.slice(4)}
            </h3>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h2 key={idx} className="text-[16px] font-semibold text-[#18181B] pt-2">
              {line.slice(3)}
            </h2>
          );
        }
        if (line.startsWith("# ")) {
          return (
            <h1 key={idx} className="text-[18px] font-semibold text-[#18181B] pt-1">
              {line.slice(2)}
            </h1>
          );
        }
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <div key={idx} className="flex gap-2 pl-2">
              <span className="text-[#71717A]">•</span>
              <div className="flex-1">
                <CitationText
                  text={line.slice(2)}
                  onSeek={onSeek}
                  defaultMediaId={defaultMediaId}
                />
              </div>
            </div>
          );
        }
        if (line.trim() === "") {
          return <div key={idx} className="h-1" />;
        }
        return (
          <p key={idx}>
            <CitationText
              text={line}
              onSeek={onSeek}
              defaultMediaId={defaultMediaId}
            />
          </p>
        );
      })}
    </div>
  );
}
