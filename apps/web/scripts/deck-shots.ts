/** Screenshot every slide of a deck, the overview and presenter view. Usage: bun scripts/deck-shots.ts <outDir> <deckUrl> */
import path from "node:path";
import fs from "node:fs";
import { launch } from "./mermaid";

const [outDir, url] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });
const browser = await launch();
for (const mode of ["light", "dark"] as const) {
  const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  await ctx.addInitScript((m) => localStorage.setItem("stackshade-theme", m), mode);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => console.log("pageerror", String(e)));
  await page.goto(url + "#1", { waitUntil: "networkidle" });
  const total = await page.locator(".ss-deck-stage .ss-slide").getAttribute("aria-label").then((l) => Number(l?.match(/of (\d+)/)?.[1] ?? 1));
  for (let i = 1; i <= total; i++) {
    await page.waitForTimeout(150);
    await page.locator(".ss-deck-stage .ss-slide").screenshot({ path: path.join(outDir, `${mode}-slide-${String(i).padStart(2, "0")}.png`) });
    await page.keyboard.press("ArrowRight");
  }
  if (mode === "light") {
    await page.keyboard.press("o");
    await page.waitForTimeout(300);
    await page.screenshot({ path: path.join(outDir, `overview.png`) });
    await page.keyboard.press("Escape");
    await page.keyboard.press("n");
    await page.waitForTimeout(200);
    await page.screenshot({ path: path.join(outDir, `notes.png`) });
    const pv = await ctx.newPage();
    await pv.goto(url + "?view=presenter#3", { waitUntil: "networkidle" });
    await pv.waitForTimeout(300);
    await pv.screenshot({ path: path.join(outDir, `presenter-view.png`) });
    await page.emulateMedia({ media: "print" });
    await page.pdf({ path: path.join(outDir, "deck.pdf"), preferCSSPageSize: true, printBackground: true }).catch((e) => console.log("pdf", String(e).slice(0, 200)));
  }
  console.log(mode, total, "slides");
  await ctx.close();
}
await browser.close();
