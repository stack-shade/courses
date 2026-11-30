/**
 * Social cards (1200×630).
 *   - renderOgImages(courses): one card per course at public/og/<course>.png,
 *     run by prebuild and cached by content in .cache/og.
 *   - `bun scripts/og-image.ts`: regenerate the site card public/og-image.png.
 */
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { launch } from "./mermaid";
import { getCatalog, getOutline } from "../src/lib/content/course";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const CACHE = path.join(ROOT, ".cache/og");
const OUT_DIR = path.join(ROOT, "public/og");

const font = (w: number) =>
  `@font-face{font-family:Figtree;font-weight:${w};src:url(data:font/woff2;base64,${fs
    .readFileSync(path.join(ROOT, `node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-${w}-normal.woff2`))
    .toString("base64")})}`;
const logo = () => fs.readFileSync(path.join(ROOT, "public/favicon.svg"), "utf8");
const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function card(title: string, text: string, foot = ""): string {
  return `<!doctype html><meta charset="utf-8"><style>${font(400)}${font(700)}
body{margin:0;width:1200px;height:630px;background:#1b1b1b;color:#f1f1f1;font-family:Figtree,sans-serif;display:flex;flex-direction:column;justify-content:center;padding:0 96px;box-sizing:border-box}
.k{display:flex;align-items:center;gap:20px;font-size:30px;font-weight:700;letter-spacing:.02em}.k svg{width:64px;height:64px}
h1{font-size:${title.length > 40 ? 64 : 76}px;line-height:1.05;margin:44px 0 24px;letter-spacing:-.02em}p{font-size:32px;color:#b9b9b9;margin:0;max-width:960px;line-height:1.35}
.f{margin-top:36px;font-size:24px;color:#8a8a8a;letter-spacing:.02em}
.b{position:absolute;left:0;bottom:0;height:12px;width:100%;background:#f1f1f1}</style>
<div class="k">${logo()}StackShade Courses</div><h1>${esc(title)}</h1>
<p>${esc(text)}</p>${foot ? `<div class="f">${esc(foot)}</div>` : ""}<div class="b"></div>`;
}

export async function renderOgImages(courses: string[]): Promise<{ rendered: number; cached: number }> {
  fs.mkdirSync(CACHE, { recursive: true });
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const catalog = getCatalog();
  const jobs = courses.map((course) => {
    const o = getOutline(course);
    const entry = catalog.courses.find((c) => c.slug === course);
    const html = card(
      o.json.title.split(":")[0].trim(),
      o.json.tagline,
      [entry?.category ?? o.json.category, o.json.level, `${o.lessons.length} lessons`, "Free"].join("  ·  "),
    );
    const hash = crypto.createHash("sha256").update(html).digest("hex").slice(0, 16);
    return { course, html, cached: path.join(CACHE, `${course}-${hash}.png`) };
  });
  const todo = jobs.filter((j) => !fs.existsSync(j.cached));
  if (todo.length) {
    const browser = await launch();
    try {
      const ctx = await browser.newContext({ viewport: { width: 1200, height: 630 } });
      const page = await ctx.newPage();
      for (const j of todo) {
        await page.setContent(j.html);
        await page.evaluate(() => document.fonts.ready);
        fs.writeFileSync(j.cached, await page.screenshot({ type: "png" }));
      }
    } finally {
      await browser.close();
    }
  }
  for (const j of jobs) fs.copyFileSync(j.cached, path.join(OUT_DIR, `${j.course}.png`));
  return { rendered: todo.length, cached: jobs.length - todo.length };
}

if (import.meta.main) {
  const browser = await launch();
  const ctx = await browser.newContext({ viewport: { width: 1200, height: 630 } });
  const page = await ctx.newPage();
  await page.setContent(
    card(
      "Learn engineering one structured course at a time.",
      "System design, LLM apps, Linux and DevOps, databases, and algorithms: lessons, slide decks, labs and checkpoints. Free.",
    ),
  );
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(ROOT, "public/og-image.png") });
  await browser.close();
  console.log("wrote public/og-image.png");
}
