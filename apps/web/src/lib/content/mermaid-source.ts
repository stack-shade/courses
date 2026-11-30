/** Pure helpers shared by the server, scripts and client bundles. */

/** Strip common indentation and trailing whitespace so fences inside lists hash the same. */
export function normalizeMermaid(code: string): string {
  const lines = code.replace(/\r\n/g, "\n").replace(/\s+$/, "").split("\n");
  while (lines.length && lines[0].trim() === "") lines.shift();
  const indents = lines.filter((l) => l.trim()).map((l) => l.match(/^\s*/)![0].length);
  const cut = indents.length ? Math.min(...indents) : 0;
  return lines.map((l) => l.slice(cut)).join("\n");
}
