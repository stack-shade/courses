import { useId } from "react";
import type {
  AnimSpec,
  ArrayFrame,
  BarsFrame,
  GraphFrame,
  SequenceMessage,
  TableFrame,
  TerminalFrame,
} from "@/lib/content/anim";

/**
 * One frame of an anim block, as plain SVG/HTML styled by anim.css. No
 * client-only APIs: the article figure, the slide presenter and the .pptx
 * PNG renderer (react-dom/server in scripts/anim.ts) all use it.
 *
 * Motion is CSS: elements keep their identity between steps so positions,
 * colours and opacity transition; `prev` marks what is new in this step
 * (typed terminal lines). `motion` adds moving dots on active graph edges.
 */
export interface FrameProps {
  spec: AnimSpec;
  step: number;
  prev?: number;
  motion?: boolean;
}

const fmt = (v: number) => v.toLocaleString("en", { maximumFractionDigits: 2 });
const has = <T,>(list: T[] | undefined, v: T) => Boolean(list?.includes(v));

// --------------------------------------------------------------- array ---

function ArrayView({ frames, step }: { frames: ArrayFrame[]; step: number }) {
  const f = frames[step];
  const maxLen = Math.max(1, ...frames.flatMap((fr) => fr.values.map((v) => String(v).length)));
  const cell = Math.max(3, 0.62 * maxLen + 1.4);
  const count = Math.max(...frames.map((fr) => fr.values.length));
  // Every pointer that appears in any frame keeps its element, so it glides.
  const names = [...new Set(frames.flatMap((fr) => Object.keys(fr.pointers ?? {})))];
  const lastKnown = (name: string) => {
    for (let i = step; i >= 0; i--) if (frames[i].pointers?.[name] !== undefined) return frames[i].pointers![name];
    for (let i = step + 1; i < frames.length; i++) if (frames[i].pointers?.[name] !== undefined) return frames[i].pointers![name];
    return 0;
  };
  const stack = new Map<number, number>();
  const pointers = names.map((name) => {
    const here = f.pointers?.[name];
    const at = here ?? lastKnown(name);
    const level = here === undefined ? 0 : (stack.get(at) ?? 0);
    if (here !== undefined) stack.set(at, level + 1);
    return { name, at, level, visible: here !== undefined };
  });
  const levels = Math.max(1, ...pointers.map((p) => p.level + 1));
  return (
    <section
      className="ss-anim-array"
      style={{ "--cell": `${cell}em`, "--count": count, "--levels": levels } as React.CSSProperties}>
      <ol className="ss-anim-cells" aria-label="Array">
        {Array.from({ length: count }, (_, i) => {
          const present = i < f.values.length;
          const state = has(f.done, i) ? "done" : has(f.highlight, i) ? "highlight" : has(f.muted, i) ? "muted" : "idle";
          return (
            <li key={i} className="ss-anim-cell" data-state={state} data-absent={present ? undefined : "true"}>
              <span className="ss-anim-cell-value">{present ? String(f.values[i]) : ""}</span>
              <span className="ss-anim-cell-index">{i}</span>
            </li>
          );
        })}
      </ol>
      {pointers.length > 0 && (
        <span className="ss-anim-pointers" aria-hidden="true">
          {pointers.map((p) => (
            <span
              key={p.name}
              className="ss-anim-pointer"
              data-visible={p.visible ? "true" : "false"}
              style={{ "--at": p.at, "--level": p.level } as React.CSSProperties}>
              <span className="ss-anim-pointer-arrow">▲</span>
              <span className="ss-anim-pointer-name">{p.name}</span>
            </span>
          ))}
        </span>
      )}
      {pointers.some((p) => p.visible) && (
        <span className="ss-visually-hidden">
          Pointers: {pointers.filter((p) => p.visible).map((p) => `${p.name} at index ${p.at}`).join(", ")}.
        </span>
      )}
    </section>
  );
}

// --------------------------------------------------------------- graph ---

const G = { colW: 184, rowH: 104, nodeW: 140, nodeH: 46, pad: 24, top: 18 };

function clipToBox(cx: number, cy: number, dx: number, dy: number, gap: number) {
  const hw = G.nodeW / 2 + gap;
  const hh = G.nodeH / 2 + gap;
  const t = Math.min(dx ? hw / Math.abs(dx) : Infinity, dy ? hh / Math.abs(dy) : Infinity);
  return { x: cx + dx * t, y: cy + dy * t };
}

function GraphView({ spec, step, motion }: { spec: Extract<AnimSpec, { type: "graph" }>; step: number; motion?: boolean }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const f: GraphFrame = spec.frames[step];
  const nodes = spec.nodes;
  const minCol = Math.min(...nodes.map((n) => n.col));
  const minRow = Math.min(...nodes.map((n) => n.row));
  const maxCol = Math.max(...nodes.map((n) => n.col));
  const maxRow = Math.max(...nodes.map((n) => n.row));
  const width = G.pad * 2 + (maxCol - minCol) * G.colW + G.nodeW;
  const height = G.pad * 2 + G.top + (maxRow - minRow) * G.rowH + G.nodeH;
  const pos = new Map(
    nodes.map((n) => [n.id, { x: G.pad + G.nodeW / 2 + (n.col - minCol) * G.colW, y: G.pad + G.top + G.nodeH / 2 + (n.row - minRow) * G.rowH }]),
  );
  const pairs = new Set(spec.edges.map((e) => `${e.from}>${e.to}`));
  const activeEdges = new Set((f.edges ?? []).map(([a, b]) => `${a}>${b}`));

  const edges = spec.edges.map((e) => {
    const a = pos.get(e.from)!;
    const b = pos.get(e.to)!;
    let dx = b.x - a.x;
    let dy = b.y - a.y;
    const len = Math.hypot(dx, dy) || 1;
    // Two-way edges sit side by side instead of on top of each other.
    const off = pairs.has(`${e.to}>${e.from}`) ? 7 : 0;
    const ox = (-dy / len) * off;
    const oy = (dx / len) * off;
    dx /= len;
    dy /= len;
    const s = clipToBox(a.x, a.y, dx, dy, 2);
    const t = clipToBox(b.x, b.y, -dx, -dy, 6);
    const d = `M${(s.x + ox).toFixed(1)},${(s.y + oy).toFixed(1)} L${(t.x + ox).toFixed(1)},${(t.y + oy).toFixed(1)}`;
    return { key: `${e.from}>${e.to}`, d, label: e.label, mx: (s.x + t.x) / 2 + ox * 2, my: (s.y + t.y) / 2 + oy * 2 - 6, isActive: activeEdges.has(`${e.from}>${e.to}`) };
  });

  return (
    <svg className="ss-anim-graph" viewBox={`0 0 ${width} ${height}`} style={{ "--w": `${width}px` } as React.CSSProperties} role="img" aria-label={spec.title}>
      <defs>
        <marker id={`${uid}-a`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" className="ss-anim-head" />
        </marker>
        <marker id={`${uid}-b`} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" className="ss-anim-head" data-active="true" />
        </marker>
      </defs>
      {edges.map((e) => (
        <g key={e.key} className="ss-anim-edge" data-active={e.isActive ? "true" : "false"}>
          <path d={e.d} markerEnd={`url(#${uid}-${e.isActive ? "b" : "a"})`} />
          {e.label && (
            <text x={e.mx} y={e.my} textAnchor="middle" className="ss-anim-edge-label">
              {e.label}
            </text>
          )}
          {motion && e.isActive && (
            <circle r="4.5" className="ss-anim-travel">
              <animateMotion dur="1.3s" repeatCount="indefinite" path={e.d} />
            </circle>
          )}
        </g>
      ))}
      {nodes.map((n) => {
        const p = pos.get(n.id)!;
        const state = has(f.active, n.id) ? "active" : has(f.muted, n.id) ? "muted" : "idle";
        const status = f.status?.[n.id];
        const bw = status ? Math.max(40, status.length * 7.4 + 16) : 0;
        return (
          <g key={n.id} className="ss-anim-node" data-state={state}>
            <rect className="ss-anim-box" x={p.x - G.nodeW / 2} y={p.y - G.nodeH / 2} width={G.nodeW} height={G.nodeH} rx="10" />
            <text x={p.x} y={p.y} textAnchor="middle" dominantBaseline="central" fontSize={n.label.length > 16 ? 12 : 14}>
              {n.label}
            </text>
            <g className="ss-anim-badge" data-visible={status ? "true" : "false"}>
              <rect x={p.x + G.nodeW / 2 - bw + 8} y={p.y - G.nodeH / 2 - 13} width={bw} height="22" rx="11" />
              <text x={p.x + G.nodeW / 2 - bw / 2 + 8} y={p.y - G.nodeH / 2 - 2} textAnchor="middle" dominantBaseline="central">
                {status ?? ""}
              </text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}

// ---------------------------------------------------------------- bars ---

function BarsView({ spec, step }: { spec: Extract<AnimSpec, { type: "bars" }>; step: number }) {
  const f: BarsFrame = spec.frames[step];
  const labels = [...new Set(spec.frames.flatMap((fr) => fr.bars.map((b) => b.label)))];
  const max = spec.max ?? Math.max(1, ...spec.frames.flatMap((fr) => fr.bars.map((b) => b.value)));
  return (
    <ul className="ss-anim-bars" aria-label={`${spec.title} (${spec.unit})`}>
      {labels.map((label) => {
        const bar = f.bars.find((b) => b.label === label);
        const pct = bar ? Math.min(100, (bar.value / max) * 100) : 0;
        return (
          <li
            key={label}
            className="ss-anim-bar"
            data-state={bar ? (has(f.highlight, label) ? "highlight" : "idle") : "absent"}
            style={{ "--v": `${pct}%` } as React.CSSProperties}>
            <span className="ss-anim-bar-label">{label}</span>
            <span className="ss-anim-bar-track">
              <span className="ss-anim-bar-fill" />
            </span>
            <span className="ss-anim-bar-value">{bar ? `${fmt(bar.value)} ${spec.unit}` : ""}</span>
          </li>
        );
      })}
    </ul>
  );
}

// --------------------------------------------------------------- table ---

function TableView({ spec, step, motion }: { spec: Extract<AnimSpec, { type: "table" }>; step: number; motion?: boolean }) {
  const f: TableFrame = spec.frames[step];
  const rowCount = Math.max(...spec.frames.map((fr) => fr.rows.length));
  const hl = new Set((f.highlight ?? []).map(([r, c]) => `${r}:${c}`));
  return (
    <span className="ss-anim-table">
      <table>
        <thead>
          <tr>
            {spec.columns.map((c, i) => (
              <th key={i} scope="col">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: rowCount }, (_, r) => {
            const row = f.rows[r];
            return (
              <tr key={r} data-absent={row ? undefined : "true"} data-highlight={has(f.highlightRows, r) ? "true" : undefined}>
                {spec.columns.map((_, c) => {
                  const v = row ? String(row[c] ?? "") : "";
                  return (
                    <td key={c} data-highlight={hl.has(`${r}:${c}`) ? "true" : undefined}>
                      <span key={motion ? v : undefined} className="ss-anim-cellval">
                        {v}
                      </span>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </span>
  );
}

// ------------------------------------------------------------ terminal ---

function TerminalView({ frames, step, prev }: { frames: TerminalFrame[]; step: number; prev?: number }) {
  const lines = frames[step].lines.map(String);
  const before = prev !== undefined ? frames[prev].lines.map(String) : lines;
  let same = 0;
  while (same < lines.length && same < before.length && lines[same] === before[same]) same++;
  let delay = 0;
  return (
    <pre className="ss-anim-term" aria-label="Terminal">
      {lines.map((line, i) => {
        const isCmd = /^[$#] /.test(line);
        const isNew = i >= same;
        const len = Math.max(1, line.length);
        const ms = isCmd ? Math.min(1200, len * 26) : 140;
        const style = isNew ? ({ "--len": len, "--dur": `${ms}ms`, "--delay": `${delay}ms` } as React.CSSProperties) : undefined;
        if (isNew) delay += ms + (isCmd ? 180 : 40);
        return (
          <span key={isNew ? `${step}-${i}` : `k-${i}`} className="ss-anim-line" data-cmd={isCmd ? "true" : undefined} data-new={isNew ? (isCmd ? "type" : "show") : undefined} style={style}>
            {isCmd ? (
              <>
                <span className="ss-anim-prompt">{line.slice(0, 1)}</span>
                {line.slice(1)}
              </>
            ) : (
              line || " "
            )}
          </span>
        );
      })}
    </pre>
  );
}

// ------------------------------------------------------------ sequence ---

const S = { colW: 200, boxW: 136, boxH: 38, pad: 20, rowH: 54, first: 40 };

function SequenceView({ spec, step }: { spec: Extract<AnimSpec, { type: "sequence" }>; step: number }) {
  const ps = spec.participants;
  const width = S.pad * 2 + (ps.length - 1) * S.colW + S.boxW;
  const height = S.pad * 2 + S.boxH + S.first + (spec.messages.length - 1) * S.rowH + 30;
  const x = (name: string) => S.pad + S.boxW / 2 + ps.indexOf(name) * S.colW;
  const lifeTop = S.pad + S.boxH;
  return (
    <svg className="ss-anim-seq" viewBox={`0 0 ${width} ${height}`} style={{ "--w": `${width}px` } as React.CSSProperties} role="img" aria-label={spec.title}>
      {ps.map((p) => (
        <g key={p} className="ss-anim-actor">
          <line x1={x(p)} x2={x(p)} y1={lifeTop} y2={height - S.pad} className="ss-anim-life" />
          <rect x={x(p) - S.boxW / 2} y={S.pad} width={S.boxW} height={S.boxH} rx="10" />
          <text x={x(p)} y={S.pad + S.boxH / 2} textAnchor="middle" dominantBaseline="central" fontSize={p.length > 16 ? 12 : 14}>
            {p}
          </text>
        </g>
      ))}
      {spec.messages.map((m: SequenceMessage, i) => {
        const y = lifeTop + S.first + i * S.rowH;
        const x1 = x(m.from);
        const x2 = x(m.to);
        const self = m.from === m.to;
        const dir = x2 >= x1 ? 1 : -1;
        const d = self ? `M${x1},${y - 8} h40 v22 h-36` : `M${x1},${y} L${x2 - dir * 4},${y}`;
        const tip = self ? { x: x1 + 2, y: y + 14, dir: -1 } : { x: x2 - dir * 2, y, dir };
        const head = `M${tip.x},${tip.y} l${-tip.dir * 10},-5 l0,10 z`;
        const state = i < step ? "past" : i === step ? "current" : "future";
        return (
          <g key={i} className="ss-anim-msg" data-state={state}>
            <path d={d} pathLength={1} className="ss-anim-msg-line" />
            <path d={head} className="ss-anim-msg-head" />
            <text x={self ? x1 + 48 : (x1 + x2) / 2} y={self ? y + 3 : y - 9} textAnchor={self ? "start" : "middle"} className="ss-anim-msg-label">
              {m.label}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/** The visual for one step of any anim type. */
export function AnimFrame({ spec, step, prev, motion = false }: FrameProps) {
  switch (spec.type) {
    case "array":
      return <ArrayView frames={spec.frames} step={step} />;
    case "graph":
      return <GraphView spec={spec} step={step} motion={motion} />;
    case "bars":
      return <BarsView spec={spec} step={step} />;
    case "table":
      return <TableView spec={spec} step={step} motion={motion} />;
    case "terminal":
      return <TerminalView frames={spec.frames} step={step} prev={motion ? prev : undefined} />;
    case "sequence":
      return <SequenceView spec={spec} step={step} />;
  }
}
