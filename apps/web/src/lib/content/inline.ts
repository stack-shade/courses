/** Inline Markdown allowed on slides: **bold**, `code`, *emphasis*. */
export type InlineRun = { type: "text" | "bold" | "code" | "em"; text: string };

export function parseInline(text: string): InlineRun[] {
  const runs: InlineRun[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index! > last) runs.push({ type: "text", text: text.slice(last, m.index) });
    const token = m[0];
    if (token.startsWith("**")) runs.push({ type: "bold", text: token.slice(2, -2) });
    else if (token.startsWith("`")) runs.push({ type: "code", text: token.slice(1, -1) });
    else runs.push({ type: "em", text: token.slice(1, -1) });
    last = m.index! + token.length;
  }
  if (last < text.length) runs.push({ type: "text", text: text.slice(last) });
  return runs;
}

export function plainInline(text: string): string {
  return parseInline(text)
    .map((r) => r.text)
    .join("");
}
