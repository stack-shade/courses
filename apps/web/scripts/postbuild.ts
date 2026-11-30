/**
 * After `next build`: sanity-check the static export (base path, key pages,
 * downloads) so a broken deploy fails in CI instead of on GitHub Pages.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../out");
const must = ["index.html", "404.html", "sitemap.xml", "robots.txt", "llms.txt", "search-index.json", "search/index.html"];
const missing = must.filter((f) => !fs.existsSync(path.join(OUT, f)));
const html = fs.readFileSync(path.join(OUT, "index.html"), "utf8");
const problems: string[] = missing.map((f) => `missing out/${f}`);
if (!html.includes('/courses/_next/')) problems.push("index.html does not reference /courses/_next/ (basePath)");
// GitHub Pages runs Jekyll unless told not to; Jekyll drops the _next folder.
fs.writeFileSync(path.join(OUT, ".nojekyll"), "");
const pages = (dir: string): number =>
  fs.readdirSync(dir, { withFileTypes: true }).reduce((n, e) => n + (e.isDirectory() ? pages(path.join(dir, e.name)) : e.name.endsWith(".html") ? 1 : 0), 0);
const pptx = fs.existsSync(path.join(OUT, "downloads")) ? fs.readdirSync(path.join(OUT, "downloads"), { recursive: true }).filter((f) => String(f).endsWith(".pptx")).length : 0;
console.log(`[postbuild] ${pages(OUT)} HTML pages, ${pptx} .pptx downloads`);
if (problems.length) {
  console.error("[postbuild] " + problems.join("\n[postbuild] "));
  process.exit(1);
}
