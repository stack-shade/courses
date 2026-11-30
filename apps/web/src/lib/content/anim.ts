/**
 * ```anim blocks (shared/standards/animations.md): types, parsing and
 * validation. Pure and dependency-free so the server, the client bundle and
 * the build scripts (.pptx export, PNG renderer) all share it.
 */

export const ANIM_TYPES = ["array", "graph", "bars", "table", "terminal", "sequence"] as const;
export type AnimType = (typeof ANIM_TYPES)[number];

type Cell = string | number;

export interface ArrayFrame {
  values: Cell[];
  highlight?: number[];
  muted?: number[];
  done?: number[];
  pointers?: Record<string, number>;
  caption: string;
}
export interface GraphNode {
  id: string;
  label: string;
  col: number;
  row: number;
}
export interface GraphEdge {
  from: string;
  to: string;
  label?: string;
}
export interface GraphFrame {
  active?: string[];
  edges?: [string, string][];
  status?: Record<string, string>;
  muted?: string[];
  caption: string;
}
export interface BarsFrame {
  bars: { label: string; value: number }[];
  highlight?: string[];
  caption: string;
}
export interface TableFrame {
  rows: Cell[][];
  highlight?: [number, number][];
  highlightRows?: number[];
  caption: string;
}
export interface TerminalFrame {
  lines: string[];
  caption: string;
}
export interface SequenceMessage {
  from: string;
  to: string;
  label: string;
  caption: string;
}

interface Base {
  title: string;
  interval?: number;
  caption?: string;
}

export type AnimSpec =
  | (Base & { type: "array"; frames: ArrayFrame[] })
  | (Base & { type: "graph"; nodes: GraphNode[]; edges: GraphEdge[]; frames: GraphFrame[] })
  | (Base & { type: "bars"; unit: string; max?: number; frames: BarsFrame[] })
  | (Base & { type: "table"; columns: string[]; frames: TableFrame[] })
  | (Base & { type: "terminal"; frames: TerminalFrame[] })
  | (Base & { type: "sequence"; participants: string[]; messages: SequenceMessage[] });

export class AnimError extends Error {}

/** Number of steps (frames, or messages for a sequence). */
export function animSteps(spec: AnimSpec): number {
  return spec.type === "sequence" ? spec.messages.length : spec.frames.length;
}

export function animCaptions(spec: AnimSpec): string[] {
  const steps: { caption?: string }[] = spec.type === "sequence" ? spec.messages : spec.frames;
  return steps.map((s) => String(s.caption ?? "").trim());
}

/** Milliseconds per step, clamped to the 800–4000 range of the spec. */
export function animInterval(spec: AnimSpec): number {
  const n = Number(spec.interval ?? 1800);
  return Number.isFinite(n) ? Math.min(4000, Math.max(800, n)) : 1800;
}

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const list = <T = unknown>(v: unknown): T[] => (Array.isArray(v) ? (v as T[]) : []);

/**
 * Parse and check one anim block. Throws AnimError with a message that names
 * `where` (file and line) so a broken block fails the build clearly.
 */
export function parseAnim(source: string, where = "anim block"): AnimSpec {
  let data: unknown;
  try {
    data = JSON.parse(source);
  } catch (error) {
    throw new AnimError(`${where}: anim block is not valid JSON (${(error as Error).message})`);
  }
  const fail = (msg: string): never => {
    throw new AnimError(`${where}: anim block ${msg}`);
  };
  if (!isObj(data)) fail("must be a JSON object");
  const d = data as Record<string, unknown>;
  const type = d.type as AnimType;
  if (!(ANIM_TYPES as readonly string[]).includes(String(type))) fail(`has unknown type "${String(d.type)}" (use ${ANIM_TYPES.join(", ")})`);
  if (typeof d.title !== "string" || !d.title.trim()) fail("needs a title");
  const steps = type === "sequence" ? d.messages : d.frames;
  if (!Array.isArray(steps) || steps.length < 2 || steps.length > 12)
    fail(`needs 2 to 12 ${type === "sequence" ? "messages" : "frames"}`);
  (steps as unknown[]).forEach((s, i) => {
    if (!isObj(s)) fail(`step ${i + 1} must be an object`);
  });
  const frames = steps as Record<string, unknown>[];

  switch (type) {
    case "array":
      frames.forEach((f, i) => {
        if (!Array.isArray(f.values) || f.values.length === 0) fail(`step ${i + 1}: "values" must be a non-empty list`);
      });
      break;
    case "graph": {
      const nodes = list<Record<string, unknown>>(d.nodes);
      if (nodes.length < 2) fail("graph needs at least 2 nodes");
      const ids = new Set(nodes.map((n) => String(n.id)));
      for (const n of nodes) {
        if (typeof n.col !== "number" || typeof n.row !== "number") fail(`node "${String(n.id)}" needs numeric col and row`);
      }
      const edges = list<Record<string, unknown>>(d.edges);
      for (const e of edges) {
        if (!ids.has(String(e.from)) || !ids.has(String(e.to))) fail(`edge ${String(e.from)} → ${String(e.to)} uses an unknown node`);
      }
      break;
    }
    case "bars":
      if (typeof d.unit !== "string") fail('bars needs a "unit"');
      frames.forEach((f, i) => {
        if (!list(f.bars).length) fail(`step ${i + 1}: "bars" must be a non-empty list`);
      });
      break;
    case "table": {
      const cols = list(d.columns);
      if (!cols.length) fail('table needs "columns"');
      frames.forEach((f, i) => {
        const rows = list<unknown[]>(f.rows);
        if (!rows.length || rows.some((r) => !Array.isArray(r))) fail(`step ${i + 1}: "rows" must be a list of rows`);
      });
      break;
    }
    case "terminal":
      frames.forEach((f, i) => {
        if (!list(f.lines).length) fail(`step ${i + 1}: "lines" must be a non-empty list`);
      });
      break;
    case "sequence": {
      const ps = list<string>(d.participants).map(String);
      if (ps.length < 2) fail("sequence needs at least 2 participants");
      frames.forEach((m, i) => {
        if (!ps.includes(String(m.from)) || !ps.includes(String(m.to))) fail(`message ${i + 1}: from/to must be participants`);
      });
      break;
    }
  }
  return data as AnimSpec;
}

/** Stable text for hashing (render cache key). */
export function animKey(spec: AnimSpec): string {
  return JSON.stringify(spec);
}

/** Find every ```anim fence in a Markdown file, with its 1-based line. */
export function extractAnim(markdown: string): { source: string; line: number }[] {
  const found: { source: string; line: number }[] = [];
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  let inside: { fence: string; body: string[]; line: number } | null = null;
  lines.forEach((line, i) => {
    if (!inside) {
      const open = line.match(/^\s*(`{3,}|~{3,})\s*anim\s*$/);
      if (open) inside = { fence: open[1], body: [], line: i + 1 };
      return;
    }
    if (line.trim().startsWith(inside.fence) && line.trim().replace(/[`~]/g, "") === "") {
      found.push({ source: inside.body.join("\n"), line: inside.line });
      inside = null;
    } else inside.body.push(line);
  });
  return found;
}
