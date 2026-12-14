import { Fragment } from "react";

/** Model text is rendered as React text, never HTML. */
export function ReplyInline({ text }: { text: string }) {
  return <>{text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong>
      : part.startsWith("`") && part.endsWith("`") ? <code key={i}>{part.slice(1, -1)}</code>
        : <Fragment key={i}>{part}</Fragment>)}</>;
}

export function AssistantReply({ text }: { text: string }) {
  const blocks: { kind: "p" | "ul" | "ol"; lines: string[] }[] = [];
  let separated = true;
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) {
      separated = true;
      continue;
    }
    const bullet = trimmed.match(/^[-*•]\s+(.+)/);
    const numbered = trimmed.match(/^\d+[.)]\s+(.+)/);
    const heading = trimmed.match(/^#{1,6}\s+(.+)/);
    const kind = bullet ? "ul" : numbered ? "ol" : "p";
    const content = bullet?.[1] ?? numbered?.[1] ?? heading?.[1] ?? trimmed;
    const previous = blocks.at(-1);
    if (!heading && previous?.kind === kind && (kind !== "p" || !separated)) previous.lines.push(content);
    else blocks.push({ kind, lines: [content] });
    separated = !!heading;
  }
  return <>{blocks.map((block, i) => block.kind === "p"
    ? <p key={i}><ReplyInline text={block.lines.join(" ")} /></p>
    : block.kind === "ol"
      ? <ol className="assistant__points" key={i}>{block.lines.map((line, j) => <li key={j}><ReplyInline text={line} /></li>)}</ol>
      : <ul className="assistant__points" key={i}>{block.lines.map((line, j) => <li key={j}><ReplyInline text={line} /></li>)}</ul>)}</>;
}
