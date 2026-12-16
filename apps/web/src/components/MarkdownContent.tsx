import { Children, cloneElement, isValidElement, useMemo, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { CitationText } from "@/features/chat/CitationText";
import { cn } from "@/lib/utils";

export interface MarkdownContentProps {
  content: string;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
  className?: string;
}

function injectCitations(
  nodes: ReactNode,
  onSeek: (ms: number, mediaId?: string) => void,
  defaultMediaId?: string,
): ReactNode {
  return Children.map(nodes, (child, idx) => {
    if (typeof child === "string") {
      return (
        <CitationText
          key={idx}
          text={child}
          onSeek={onSeek}
          defaultMediaId={defaultMediaId}
          inline
        />
      );
    }
    if (isValidElement<{ children?: ReactNode }>(child)) {
      if (child.type === "code" || child.type === "pre") {
        return child;
      }
      if (child.props.children !== undefined) {
        return cloneElement(child, {
          children: injectCitations(child.props.children, onSeek, defaultMediaId),
        });
      }
    }
    return child;
  });
}

export function MarkdownContent({
  content,
  onSeek,
  defaultMediaId,
  className,
}: MarkdownContentProps) {
  const components = useMemo<Components>(() => {
    const withCitations = (children: ReactNode) =>
      injectCitations(children, onSeek, defaultMediaId);

    return {
      h1: ({ children }) => (
        <h1 className="text-[18px] font-semibold text-ink tracking-tight mt-4 mb-2 first:mt-0">
          {withCitations(children)}
        </h1>
      ),
      h2: ({ children }) => (
        <h2 className="text-[15px] font-semibold text-ink tracking-tight mt-3.5 mb-1.5 first:mt-0">
          {withCitations(children)}
        </h2>
      ),
      h3: ({ children }) => (
        <h3 className="text-[14px] font-semibold text-ink mt-3 mb-1 first:mt-0">
          {withCitations(children)}
        </h3>
      ),
      h4: ({ children }) => (
        <h4 className="text-[13px] font-semibold text-ink mt-2.5 mb-1 first:mt-0">
          {withCitations(children)}
        </h4>
      ),
      p: ({ children }) => (
        <p className="text-[14px] text-ink leading-relaxed my-2 first:mt-0 last:mb-0 break-words">
          {withCitations(children)}
        </p>
      ),
      ul: ({ children }) => (
        <ul className="list-disc pl-5 my-2 space-y-1 text-[14px] text-ink leading-relaxed">
          {children}
        </ul>
      ),
      ol: ({ children }) => (
        <ol className="list-decimal pl-5 my-2 space-y-1 text-[14px] text-ink leading-relaxed">
          {children}
        </ol>
      ),
      li: ({ children }) => (
        <li className="leading-relaxed break-words">{withCitations(children)}</li>
      ),
      blockquote: ({ children }) => (
        <blockquote className="my-2.5 pl-3 py-1 border-l-2 border-accent bg-accent-tint/40 rounded-r-md text-[13px] text-ink/90">
          {withCitations(children)}
        </blockquote>
      ),
      hr: () => <hr className="my-3 border-border" />,
      a: ({ href, children }) => (
        <a
          href={href}
          target="_blank"
          rel="noreferrer"
          className="text-accent underline underline-offset-2 hover:text-accent-hover break-all"
        >
          {withCitations(children)}
        </a>
      ),
      strong: ({ children }) => (
        <strong className="font-semibold text-ink">{withCitations(children)}</strong>
      ),
      em: ({ children }) => <em className="italic">{withCitations(children)}</em>,
      del: ({ children }) => (
        <del className="line-through text-muted">{withCitations(children)}</del>
      ),
      pre: ({ children }) => (
        <pre className="my-2.5 p-3 rounded-md bg-canvas border border-border overflow-x-auto pane-scroll font-mono text-[12px] leading-relaxed text-ink [&>code]:bg-transparent [&>code]:border-0 [&>code]:p-0 [&>code]:rounded-none">
          {children}
        </pre>
      ),
      code: ({ className: codeClassName, children, ...props }) => {
        const isBlock = Boolean(codeClassName?.includes("language-"));
        if (isBlock) {
          return (
            <code className={cn("font-mono text-[12px]", codeClassName)} {...props}>
              {children}
            </code>
          );
        }
        return (
          <code
            className="px-1 py-0.5 rounded bg-panel border border-border font-mono text-[12px] text-ink"
            {...props}
          >
            {children}
          </code>
        );
      },
      table: ({ children }) => (
        <div className="my-2.5 overflow-x-auto rounded-md border border-border bg-surface">
          <table className="w-full border-collapse text-left text-[13px]">
            {children}
          </table>
        </div>
      ),
      thead: ({ children }) => (
        <thead className="bg-panel border-b border-border">{children}</thead>
      ),
      tbody: ({ children }) => <tbody className="divide-y divide-border">{children}</tbody>,
      tr: ({ children }) => <tr className="align-top">{children}</tr>,
      th: ({ children }) => (
        <th className="px-3 py-2 font-semibold text-ink whitespace-nowrap">
          {withCitations(children)}
        </th>
      ),
      td: ({ children }) => (
        <td className="px-3 py-2 text-ink">{withCitations(children)}</td>
      ),
    };
  }, [onSeek, defaultMediaId]);

  return (
    <div className={cn("min-w-0 break-words", className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
