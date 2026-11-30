/** Regenerate public/og-image.png (1200×630 social card). Run by hand: bun scripts/og-image.ts */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { launch } from "./mermaid";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const font = (w: number) =>
  `@font-face{font-family:Figtree;font-weight:${w};src:url(data:font/woff2;base64,${fs
    .readFileSync(path.join(ROOT, `node_modules/@astryxdesign/theme-neutral/fonts/figtree-latin-${w}-normal.woff2`))
    .toString("base64")})}`;
const logo = fs.readFileSync(path.join(ROOT, "public/favicon.svg"), "utf8");
const html = `<!doctype html><meta charset="utf-8"><style>${font(400)}${font(700)}
body{margin:0;width:1200px;height:630px;background:#1b1b1b;color:#f1f1f1;font-family:Figtree,sans-serif;display:flex;flex-direction:column;justify-content:center;padding:0 96px;box-sizing:border-box}
.k{display:flex;align-items:center;gap:20px;font-size:30px;font-weight:700;letter-spacing:.02em}.k svg{width:64px;height:64px}
h1{font-size:76px;line-height:1.05;margin:44px 0 24px;letter-spacing:-.02em}p{font-size:32px;color:#b9b9b9;margin:0;max-width:900px;line-height:1.35}
.b{position:absolute;left:0;bottom:0;height:12px;width:100%;background:#f1f1f1}</style>
<div class="k">${logo}StackShade Courses</div><h1>Learn engineering one structured course at a time.</h1>
<p>System design and more: lessons, slide decks, labs, case studies and checkpoints. Free.</p><div class="b"></div>`;
const browser = await launch();
const ctx = await browser.newContext({ viewport: { width: 1200, height: 630 } });
const page = await ctx.newPage();
await page.setContent(html);
await page.evaluate(() => document.fonts.ready);
await page.screenshot({ path: path.join(ROOT, "public/og-image.png") });
await browser.close();
console.log("wrote public/og-image.png");
