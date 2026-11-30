/**
 * Render the final frame of every ```anim block used on a slide to PNG with
 * the same headless Chromium as the mermaid renderer, cached by content hash
 * in .cache/anim. The .pptx exporter embeds these images; if one is missing
 * it falls back to a native list of the step captions.
 */
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { animKey, animSteps, type AnimSpec } from "../src/lib/content/anim";
import { AnimFrame } from "../src/components/anim/frames";
import { fontFaces, launch } from "./mermaid";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const ANIM_CACHE = path.join(ROOT, ".cache/anim");
const ANIM_CSS = path.join(ROOT, "src/components/anim/anim.css");

/** Bump to invalidate every cached render (renderer or style change). */
const RENDER_VERSION = "a2";

export function animHash(spec: AnimSpec): string {
  const css = fs.existsSync(ANIM_CSS) ? fs.readFileSync(ANIM_CSS, "utf8") : "";
  return crypto
    .createHash("sha256")
    .update(RENDER_VERSION + "\n" + crypto.createHash("sha1").update(css).digest("hex") + "\n" + animKey(spec))
    .digest("hex")
    .slice(0, 16);
}

export function animPng(spec: AnimSpec): string {
  return path.join(ANIM_CACHE, `${animHash(spec)}.png`);
}

/** Light-mode values of the Astryx neutral tokens that anim.css uses. */
const TOKENS = `
  --color-text-primary:#1b1b1b; --color-text-secondary:#474747; --color-border:#e6e6e6;
  --color-border-emphasized:#d4d4d4; --color-background-card:#ffffff; --color-background-body:#f1f1f1;
  --color-background-muted:#f1f1f1; --color-info:#0074e2; --color-success:#198100;
  --color-success-muted:#bce0bb; --color-text-success:#2f7d33;
  --font-family-body:Figtree,ui-sans-serif,system-ui,sans-serif;
  --font-family-code:"DejaVu Sans Mono",ui-monospace,Menlo,Consolas,monospace;
  --radius-container:12px; --radius-inner:6px; --font-size-sm:14px;
  --spacing-1:4px; --spacing-2:8px; --spacing-3:12px; --spacing-4:16px; --spacing-6:24px;`;

export interface AnimStats {
  total: number;
  rendered: number;
  cached: number;
  failed: { title: string; error: string }[];
}

export async function renderAnims(specs: AnimSpec[]): Promise<AnimStats> {
  fs.mkdirSync(ANIM_CACHE, { recursive: true });
  const unique = [...new Map(specs.map((s) => [animHash(s), s])).entries()];
  const todo = unique.filter(([hash]) => !fs.existsSync(path.join(ANIM_CACHE, `${hash}.png`)));
  const stats: AnimStats = { total: unique.length, rendered: 0, cached: unique.length - todo.length, failed: [] };
  if (todo.length === 0) return stats;

  const css = fs.readFileSync(ANIM_CSS, "utf8");
  const browser = await launch();
  try {
    const context = await browser.newContext({ deviceScaleFactor: 2, viewport: { width: 1280, height: 900 } });
    const page = await context.newPage();
    await page.setContent(
      `<!doctype html><html data-theme="light"><head><meta charset="utf-8"><style>${fontFaces()}
       :root{${TOKENS}}
       *{box-sizing:border-box} body{margin:0;background:#fff;font-family:var(--font-family-body);font-size:18px}
       #shot{display:inline-block;padding:20px;background:#fff;min-width:480px;max-width:1240px}
       #shot .ss-anim{border:0;padding:0;background:transparent}
       #shot .ss-anim-stage{overflow:visible;padding:0}
       #shot :is(.ss-anim-graph,.ss-anim-seq){width:var(--w);max-width:none;min-width:0}
       #shot .ss-anim-bars{min-width:760px}
       #shot .ss-anim-term{min-width:760px}
       </style><style>${css}</style></head><body><div id="shot"></div></body></html>`,
    );
    await page.evaluate(() => document.fonts.ready);
    for (const [hash, spec] of todo) {
      try {
        const frame = renderToStaticMarkup(createElement(AnimFrame, { spec, step: animSteps(spec) - 1 }));
        const html = `<figure class="ss-anim" data-type="${spec.type}" data-ready="true"><section class="ss-anim-stage">${frame}</section></figure>`;
        await page.evaluate((h) => {
          document.getElementById("shot")!.innerHTML = h;
        }, html);
        await page.evaluate(() => document.fonts.ready);
        const png = await page.locator("#shot").screenshot({ type: "png" });
        fs.writeFileSync(path.join(ANIM_CACHE, `${hash}.png`), png);
        stats.rendered++;
      } catch (error) {
        stats.failed.push({ title: spec.title, error: String((error as Error).message ?? error).split("\n")[0] });
      }
    }
  } finally {
    await browser.close();
  }
  return stats;
}
