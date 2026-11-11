import { Fragment, type ReactNode } from "react";

/**
 * A deliberately small Markdown renderer for user content.
 * It builds React elements (never raw HTML), so user input cannot inject markup.
 * Supports paragraphs, line breaks, ordered/unordered lists, **bold**, *italic*,
 * `code`, [links](https://…) and [n] citation markers.
 */

const INLINE = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\((?:https?:\/\/|\/)[^)\s]+\)|\[\d+\])/g;

function inline(text: string, onCite?: (n: number) => ReactNode): ReactNode[] {
  return text.split(INLINE).map((part, i) => {
    if (!part) return null;
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`") && part.endsWith("`")) return <code key={i}>{part.slice(1, -1)}</code>;
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) return <em key={i}>{part.slice(1, -1)}</em>;
    const cite = /^\[(\d+)\]$/.exec(part);
    if (cite) return onCite ? <Fragment key={i}>{onCite(Number(cite[1]))}</Fragment> : <sup key={i}>{part}</sup>;
    const link = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(part);
    if (link) {
      const external = link[2]!.startsWith("http");
      return (
        <a key={i} href={link[2]} {...(external ? { target: "_blank", rel: "noopener noreferrer nofollow" } : {})}>
          {link[1]}
        </a>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export function Markdown({ text, onCite }: { text: string; onCite?: (n: number) => ReactNode }) {
  const blocks = text.replace(/\r\n/g, "\n").split(/\n{2,}/);
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n").filter(Boolean);
        if (lines.length && lines.every((l) => /^\s*[-*]\s+/.test(l))) {
          return (
            <ul key={i}>
              {lines.map((l, j) => (
                <li key={j}>{inline(l.replace(/^\s*[-*]\s+/, ""), onCite)}</li>
              ))}
            </ul>
          );
        }
        if (lines.length && lines.every((l) => /^\s*\d+[.)]\s+/.test(l))) {
          return (
            <ol key={i}>
              {lines.map((l, j) => (
                <li key={j}>{inline(l.replace(/^\s*\d+[.)]\s+/, ""), onCite)}</li>
              ))}
            </ol>
          );
        }
        const heading = /^(#{2,4})\s+(.*)$/.exec(block);
        if (heading) return <h3 key={i}>{inline(heading[2]!, onCite)}</h3>;
        return (
          <p key={i}>
            {lines.map((l, j) => (
              <Fragment key={j}>
                {j > 0 && <br />}
                {inline(l, onCite)}
              </Fragment>
            ))}
          </p>
        );
      })}
    </>
  );
}
