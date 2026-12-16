import { MarkdownContent } from "@/components/MarkdownContent";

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

  return (
    <div className="bg-surface border border-border rounded-lg p-4">
      <MarkdownContent
        content={markdown}
        onSeek={onSeek}
        defaultMediaId={defaultMediaId}
      />
    </div>
  );
}
