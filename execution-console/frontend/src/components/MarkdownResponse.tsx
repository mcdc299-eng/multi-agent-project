import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Only explicit HTTP(S) links can be followed. No relative or executable URLs. */
function safeLink(url: string): string {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : "";
  } catch {
    return "";
  }
}

/** Model output is untrusted text. Never render raw HTML or load model-provided images. */
export function MarkdownResponse({ text, className = "" }: { text: string; className?: string }) {
  return (
    <div className={`ec-markdown ${className}`}>
      <ReactMarkdown
        skipHtml
        remarkPlugins={[remarkGfm]}
        urlTransform={safeLink}
        components={{
          img: ({ alt }) => <span className="ec-markdown-image">[Image: {alt || "description unavailable"}; not loaded]</span>,
          a: ({ href, children }) => href
            ? <a href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{children}</a>
            : <span>{children}</span>,
          table: ({ children }) => <div className="ec-markdown-table"><table>{children}</table></div>,
          input: ({ checked }) => <input type="checkbox" checked={checked ?? false} disabled readOnly aria-label={checked ? "Completed task" : "Incomplete task"} />,
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
