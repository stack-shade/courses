import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { normalizeMermaid } from "./mermaid-source";

export { normalizeMermaid };

/**
 * Mermaid diagrams are rendered to static SVG (light and dark) and PNG by
 * scripts/prebuild.ts and cached here by content hash. Pages read the cache;
 * if a diagram is missing or failed, the page shows its source instead.
 */
export const DIAGRAM_CACHE = path.resolve(process.cwd(), ".cache/mermaid");

/** Bump to invalidate every cached render (theme or renderer change). */
export const RENDER_VERSION = "v3";

export function diagramHash(code: string): string {
  return crypto
    .createHash("sha256")
    .update(RENDER_VERSION + "\n" + normalizeMermaid(code))
    .digest("hex")
    .slice(0, 16);
}

export interface RenderedDiagram {
  hash: string;
  light: string;
  dark: string;
}

export function diagramFile(hash: string, variant: "light.svg" | "dark.svg" | "png" | "err"): string {
  return path.join(DIAGRAM_CACHE, `${hash}.${variant}`);
}

export function loadDiagram(code: string): RenderedDiagram | null {
  const hash = diagramHash(code);
  try {
    return {
      hash,
      light: fs.readFileSync(diagramFile(hash, "light.svg"), "utf8"),
      dark: fs.readFileSync(diagramFile(hash, "dark.svg"), "utf8"),
    };
  } catch {
    return null;
  }
}

/** Find every ```mermaid fence in a Markdown file. */
export function extractMermaid(markdown: string): string[] {
  const found: string[] = [];
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  let inside: { indent: string; fence: string; body: string[] } | null = null;
  for (const line of lines) {
    if (!inside) {
      const open = line.match(/^(\s*)(`{3,}|~{3,})\s*mermaid\s*$/);
      if (open) inside = { indent: open[1], fence: open[2], body: [] };
      continue;
    }
    if (line.trim().startsWith(inside.fence) && line.trim().replace(/[`~]/g, "") === "") {
      found.push(normalizeMermaid(inside.body.join("\n")));
      inside = null;
    } else {
      inside.body.push(line);
    }
  }
  return found;
}
