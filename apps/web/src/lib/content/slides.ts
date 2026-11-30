import matter from "gray-matter";
import { normalizeMermaid } from "./mermaid-source";

/**
 * Parser for slides.md decks (content-format.md, "Slide deck"). Pure and
 * dependency-light so both the web presenter and the .pptx exporter use it.
 */

export const LAYOUTS = [
  "title",
  "section",
  "bullets",
  "statement",
  "numbers",
  "compare",
  "diagram",
  "code",
  "quiz",
  "recap",
] as const;
export type Layout = (typeof LAYOUTS)[number];

export interface Column {
  title: string;
  bullets: string[];
}

export interface Slide {
  index: number;
  layout: Layout;
  title: string;
  /** Plain lines that are not headings, bullets or code (subtitle, caption). */
  lines: string[];
  bullets: string[];
  numbers: { value: string; label: string }[];
  columns: Column[];
  code?: { language: string; code: string };
  mermaid?: string;
  options: { text: string; correct: boolean }[];
  notes: string;
}

export interface Deck {
  title: string;
  subtitle: string;
  slides: Slide[];
}

/** Split on lines that are exactly `---`, ignoring ones inside code fences. */
function splitSlides(body: string): string[] {
  const chunks: string[][] = [[]];
  let fence: string | null = null;
  for (const line of body.split("\n")) {
    const f = line.match(/^\s*(`{3,}|~{3,})/);
    if (f) fence = fence === null ? f[1] : line.trim().startsWith(fence) ? null : fence;
    if (fence === null && /^---\s*$/.test(line)) chunks.push([]);
    else chunks[chunks.length - 1].push(line);
  }
  return chunks.map((c) => c.join("\n").trim()).filter(Boolean);
}

function parseSlide(chunk: string, index: number): Slide {
  const lines = chunk.split("\n");
  let layout: Layout = "bullets";
  const slide: Slide = {
    index,
    layout,
    title: "",
    lines: [],
    bullets: [],
    numbers: [],
    columns: [],
    options: [],
    notes: "",
  };

  let fence: { marker: string; lang: string; body: string[] } | null = null;
  let inNotes = false;
  const notes: string[] = [];

  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    if (inNotes) {
      notes.push(line);
      continue;
    }
    if (fence) {
      if (line.trim().startsWith(fence.marker) && line.trim().replace(/[`~]/g, "") === "") {
        const code = fence.body.join("\n");
        if (fence.lang === "mermaid") slide.mermaid = normalizeMermaid(code);
        else slide.code = { language: fence.lang || "text", code: code.replace(/\s+$/, "") };
        fence = null;
      } else {
        fence.body.push(raw);
      }
      continue;
    }
    const layoutMatch = line.match(/^<!--\s*layout:\s*([a-z-]+)\s*-->$/i);
    if (layoutMatch) {
      const name = layoutMatch[1].toLowerCase() as Layout;
      layout = (LAYOUTS as readonly string[]).includes(name) ? name : "bullets";
      continue;
    }
    if (line.trim() === "???") {
      inNotes = true;
      continue;
    }
    const open = line.match(/^\s*(`{3,}|~{3,})\s*([\w+#-]*)/);
    if (open) {
      fence = { marker: open[1], lang: open[2].toLowerCase(), body: [] };
      continue;
    }
    if (/^#\s+/.test(line)) {
      slide.title = line.replace(/^#\s+/, "").trim();
      continue;
    }
    if (/^##\s+/.test(line)) {
      slide.columns.push({ title: line.replace(/^##\s+/, "").trim(), bullets: [] });
      continue;
    }
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    if (bullet) {
      const text = bullet[1].trim();
      if (slide.columns.length) slide.columns[slide.columns.length - 1].bullets.push(text);
      else slide.bullets.push(text);
      continue;
    }
    if (line.trim()) slide.lines.push(line.trim());
  }

  slide.layout = layout;
  slide.notes = notes.join("\n").trim();

  if (layout === "numbers") {
    slide.numbers = slide.bullets.map((b) => {
      const m = b.match(/^\*\*(.+?)\*\*\s*(.*)$/);
      return m ? { value: m[1], label: m[2] } : { value: "", label: b };
    });
  }
  if (layout === "quiz") {
    slide.options = slide.bullets.map((b) => {
      const correct = /\s*\(correct\)\s*$/i.test(b);
      return { text: b.replace(/\s*\(correct\)\s*$/i, ""), correct };
    });
  }
  return slide;
}

export function parseDeck(source: string, fallbackTitle = ""): Deck {
  const { data, content } = matter(source.replace(/\r\n/g, "\n"));
  const slides = splitSlides(content).map(parseSlide);
  const first = slides[0];
  return {
    title: String(data.title ?? first?.title ?? fallbackTitle),
    subtitle: String(data.subtitle ?? (first?.layout === "title" ? first.lines[0] ?? "" : "")),
    slides,
  };
}

export { parseInline, plainInline, type InlineRun } from "./inline";
