import { Fragment } from "react";
import { parseTimestampToMs } from "@/lib/utils";

export interface CitationTextProps {
  text: string;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
  inline?: boolean;
}

const CITATION_REGEX = /\[(\d{1,2}:\d{2}(?::\d{2})?)(?:@([a-zA-Z0-9-]+))?\]/g;

export function CitationText({
  text,
  onSeek,
  defaultMediaId,
  inline = false,
}: CitationTextProps) {
  const parts: Array<{ type: "text"; value: string } | { type: "citation"; label: string; ms: number; mediaId?: string }> = [];
  let lastIndex = 0;

  for (const match of text.matchAll(CITATION_REGEX)) {
    const index = match.index ?? 0;
    if (index > lastIndex) {
      parts.push({ type: "text", value: text.slice(lastIndex, index) });
    }
    const ts = match[1];
    const explicitMediaId = match[2];
    parts.push({
      type: "citation",
      label: `[${ts}]`,
      ms: parseTimestampToMs(ts),
      mediaId: explicitMediaId ?? defaultMediaId,
    });
    lastIndex = index + match[0].length;
  }

  if (lastIndex < text.length) {
    parts.push({ type: "text", value: text.slice(lastIndex) });
  }

  const rendered = parts.map((part, idx) =>
    part.type === "text" ? (
      <Fragment key={idx}>{part.value}</Fragment>
    ) : (
      <button
        key={idx}
        type="button"
        onClick={() => onSeek(part.ms, part.mediaId)}
        className="inline-flex items-center px-1.5 py-0.5 mx-0.5 rounded-sm bg-accent-tint text-accent border border-accent-border hover:bg-accent-border/60 font-mono text-xs tabular-nums cursor-pointer align-baseline"
        title={`Jump to ${part.label}`}
      >
        {part.label}
      </button>
    ),
  );

  if (inline) {
    return <>{rendered}</>;
  }

  return (
    <span className="whitespace-pre-wrap break-words leading-relaxed">
      {rendered}
    </span>
  );
}
