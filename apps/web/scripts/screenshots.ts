/**
 * Screenshot pages of a running local server (bun scripts/serve.ts) in
 * desktop/mobile × light/dark, and report console errors.
 * Usage: bun scripts/screenshots.ts <outDir> [baseUrl] [path ...]
 */
import fs from "node:fs";
import path from "node:path";
import { launch } from "./mermaid";

const [outDir = "screenshots", base = "http://localhost:4600/courses", ...rest] = process.argv.slice(2);
const pages = rest.length ? rest : ["/"];
const VIEWPORTS = { desktop: { width: 1440, height: 900 }, mobile: { width: 390, height: 844 } } as const;

fs.mkdirSync(outDir, { recursive: true });
const browser = await launch();
try {
  for (const [vpName, viewport] of Object.entries(VIEWPORTS)) {
    for (const mode of ["light", "dark"] as const) {
      const context = await browser.newContext({ viewport, deviceScaleFactor: 1 });
      await context.addInitScript((m) => localStorage.setItem("stackshade-theme", m), mode);
      const page = await context.newPage();
      const errors: string[] = [];
      page.on("console", (msg) => msg.type() === "error" && errors.push(msg.text()));
      page.on("pageerror", (e) => errors.push(String(e)));
      for (const p of pages) {
        await page.goto(base + p, { waitUntil: "networkidle" });
        await page.waitForTimeout(400);
        const name = `${p.replace(/[^a-z0-9]+/gi, "_").replace(/^_|_$/g, "") || "home"}-${vpName}-${mode}.png`;
        const full = !p.includes("/slides/");
        await page.screenshot({ path: path.join(outDir, name), fullPage: full });
        console.log(name, errors.length ? "ERRORS: " + errors.join(" | ").slice(0, 400) : "");
        errors.length = 0;
      }
      await context.close();
    }
  }
} finally {
  await browser.close();
}
