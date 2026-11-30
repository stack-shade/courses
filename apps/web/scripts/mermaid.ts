/**
 * Render mermaid diagrams to static SVG (light + dark) and PNG with a headless
 * Chromium, caching by content hash in .cache/mermaid. Pages and the .pptx
 * exporter read the cache, so the site ships no mermaid JavaScript.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, type ChildProcess } from "node:child_process";
import { chromium, type Browser, type Page } from "playwright-core";
import { DIAGRAM_CACHE, diagramFile, diagramHash } from "../src/lib/content/diagrams";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const MERMAID_JS = path.join(ROOT, "node_modules/mermaid/dist/mermaid.min.js");
const FONT_DIR = path.join(ROOT, "node_modules/@astryxdesign/theme-neutral/fonts");

/** Greys from @astryxdesign/theme-neutral, so diagrams sit on the page like any card. */
const PALETTES = {
  light: {
    background: "transparent",
    primaryColor: "#ffffff",
    primaryTextColor: "#1b1b1b",
    primaryBorderColor: "#8a8a8a",
    secondaryColor: "#f1f1f1",
    tertiaryColor: "#f7f7f7",
    lineColor: "#525252",
    textColor: "#1b1b1b",
    mainBkg: "#ffffff",
    nodeBorder: "#8a8a8a",
    clusterBkg: "#f7f7f7",
    clusterBorder: "#d4d4d4",
    edgeLabelBackground: "#f1f1f1",
    actorBkg: "#ffffff",
    actorBorder: "#8a8a8a",
    actorTextColor: "#1b1b1b",
    actorLineColor: "#8a8a8a",
    signalColor: "#525252",
    signalTextColor: "#1b1b1b",
    labelBoxBkgColor: "#f1f1f1",
    labelBoxBorderColor: "#8a8a8a",
    labelTextColor: "#1b1b1b",
    loopTextColor: "#1b1b1b",
    noteBkgColor: "#f1f1f1",
    noteBorderColor: "#bdbdbd",
    noteTextColor: "#1b1b1b",
    activationBkgColor: "#f1f1f1",
    activationBorderColor: "#8a8a8a",
    sequenceNumberColor: "#ffffff",
    stateBkg: "#ffffff",
    stateLabelColor: "#1b1b1b",
    compositeBackground: "#f7f7f7",
    altBackground: "#f1f1f1",
    transitionColor: "#525252",
    transitionLabelColor: "#1b1b1b",
    specialStateColor: "#525252",
  },
  dark: {
    background: "transparent",
    primaryColor: "#262626",
    primaryTextColor: "#f1f1f1",
    primaryBorderColor: "#737373",
    secondaryColor: "#303030",
    tertiaryColor: "#1f1f1f",
    lineColor: "#b9b9b9",
    textColor: "#f1f1f1",
    mainBkg: "#262626",
    nodeBorder: "#737373",
    clusterBkg: "#1f1f1f",
    clusterBorder: "#525252",
    edgeLabelBackground: "#303030",
    actorBkg: "#262626",
    actorBorder: "#737373",
    actorTextColor: "#f1f1f1",
    actorLineColor: "#737373",
    signalColor: "#b9b9b9",
    signalTextColor: "#f1f1f1",
    labelBoxBkgColor: "#303030",
    labelBoxBorderColor: "#737373",
    labelTextColor: "#f1f1f1",
    loopTextColor: "#f1f1f1",
    noteBkgColor: "#303030",
    noteBorderColor: "#5c5c5c",
    noteTextColor: "#f1f1f1",
    activationBkgColor: "#303030",
    activationBorderColor: "#737373",
    sequenceNumberColor: "#1b1b1b",
    stateBkg: "#262626",
    stateLabelColor: "#f1f1f1",
    compositeBackground: "#1f1f1f",
    altBackground: "#303030",
    transitionColor: "#b9b9b9",
    transitionLabelColor: "#f1f1f1",
    specialStateColor: "#b9b9b9",
  },
};

export function fontFaces(): string {
  return [400, 500, 600]
    .flatMap((w) =>
      ["latin", "latin-ext"].map((sub) => {
        const file = path.join(FONT_DIR, `figtree-${sub}-${w}-normal.woff2`);
        if (!fs.existsSync(file)) return "";
        const b64 = fs.readFileSync(file).toString("base64");
        return `@font-face{font-family:'Figtree';font-weight:${w};src:url(data:font/woff2;base64,${b64}) format('woff2');}`;
      }),
    )
    .join("\n");
}

/**
 * Start Chromium with a CDP port and connect over WebSocket. Playwright's
 * default pipe transport does not work under Bun, so we spawn the browser
 * ourselves. CHROMIUM_PATH overrides the Playwright-managed browser.
 */
export async function launch(): Promise<Browser & { proc?: ChildProcess }> {
  const executablePath = process.env.CHROMIUM_PATH || chromium.executablePath();
  if (!fs.existsSync(executablePath)) {
    throw new Error(
      `Chromium not found at ${executablePath}. Run \`bunx playwright-core install chromium\` or set CHROMIUM_PATH.`,
    );
  }
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "ss-chromium-"));
  const proc = spawn(
    executablePath,
    [
      "--headless=new",
      "--no-sandbox",
      "--disable-gpu",
      "--disable-dev-shm-usage",
      "--no-first-run",
      "--hide-scrollbars",
      "--remote-debugging-port=0",
      `--user-data-dir=${profile}`,
      "about:blank",
    ],
    { stdio: ["ignore", "ignore", "pipe"] },
  );
  const wsUrl = await new Promise<string>((resolve, reject) => {
    let buffer = "";
    const timer = setTimeout(() => reject(new Error("Chromium did not start within 30 s")), 30_000);
    proc.stderr!.on("data", (chunk: Buffer) => {
      buffer += chunk.toString();
      const m = buffer.match(/DevTools listening on (ws:\/\/\S+)/);
      if (m) {
        clearTimeout(timer);
        resolve(m[1]);
      }
    });
    proc.on("exit", (code) => reject(new Error(`Chromium exited early (${code}): ${buffer.slice(-400)}`)));
  });
  const browser = (await chromium.connectOverCDP(wsUrl)) as Browser & { proc?: ChildProcess };
  const close = browser.close.bind(browser);
  browser.close = async () => {
    await close().catch(() => {});
    proc.kill("SIGKILL");
    fs.rmSync(profile, { recursive: true, force: true });
  };
  return browser;
}

async function preparePage(browser: Browser): Promise<Page> {
  const context = await browser.newContext({ deviceScaleFactor: 2, viewport: { width: 1600, height: 1000 } });
  const page = await context.newPage();
  await page.setContent(
    `<!doctype html><html><head><meta charset="utf-8"><style>${fontFaces()}
     body{margin:0;font-family:Figtree,sans-serif;background:#fff}
     #png{display:inline-block;padding:24px;background:#fff}
     #png svg{display:block}</style></head><body><div id="png"></div></body></html>`,
  );
  await page.addScriptTag({ path: MERMAID_JS });
  await page.evaluate(() => document.fonts.ready);
  return page;
}

/** Make the SVG safe to inline: drop fixed backgrounds, keep responsive width. */
function cleanSvg(svg: string): string {
  return svg
    .replace(/<svg([^>]*?)\sstyle="([^"]*)"/, (_m, attrs: string, style: string) => {
      const kept = style
        .split(";")
        .filter((rule) => rule.trim() && !/background/i.test(rule))
        .join(";");
      return `<svg${attrs} style="${kept}"`;
    })
    .replace(/<br>/g, "<br/>");
}

export interface RenderStats {
  total: number;
  rendered: number;
  cached: number;
  failed: { hash: string; error: string; code: string }[];
}

export async function renderDiagrams(codes: string[]): Promise<RenderStats> {
  fs.mkdirSync(DIAGRAM_CACHE, { recursive: true });
  const unique = [...new Map(codes.map((c) => [diagramHash(c), c])).entries()];
  const stats: RenderStats = { total: unique.length, rendered: 0, cached: 0, failed: [] };
  const todo = unique.filter(([hash]) => {
    const done =
      fs.existsSync(diagramFile(hash, "light.svg")) &&
      fs.existsSync(diagramFile(hash, "dark.svg")) &&
      fs.existsSync(diagramFile(hash, "png"));
    if (done) stats.cached++;
    // A diagram that failed keeps its .err until its source changes (new hash); retry with FORCE_MERMAID=1.
    if (!done && fs.existsSync(diagramFile(hash, "err")) && process.env.FORCE_MERMAID !== "1") {
      stats.failed.push({ hash, error: fs.readFileSync(diagramFile(hash, "err"), "utf8"), code: unique.find(([h]) => h === hash)![1] });
      return false;
    }
    return !done;
  });
  if (todo.length === 0) return stats;

  const browser = await launch();
  try {
    const page = await preparePage(browser);
    for (const [hash, code] of todo) {
      try {
        const out: Record<string, string> = {};
        for (const mode of ["light", "dark"] as const) {
          out[mode] = await page.evaluate(
            async ({ id, code, vars }) => {
              const m = (window as unknown as { mermaid: typeof import("mermaid").default }).mermaid;
              m.initialize({
                startOnLoad: false,
                securityLevel: "strict",
                theme: "base",
                fontFamily: "Figtree, ui-sans-serif, system-ui, sans-serif",
                themeVariables: { ...vars, fontFamily: "Figtree, ui-sans-serif, system-ui, sans-serif", fontSize: "15px" },
                flowchart: { htmlLabels: false, curve: "basis", padding: 12 },
                sequence: { useMaxWidth: true, mirrorActors: false },
              });
              await m.parse(code);
              const { svg } = await m.render(id, code);
              return svg;
            },
            { id: `mmd-${hash}-${mode}`, code, vars: PALETTES[mode] },
          );
        }
        const light = cleanSvg(out.light);
        const dark = cleanSvg(out.dark);
        // PNG for slides exports: light palette on white, 2x scale.
        await page.evaluate((svg) => {
          document.getElementById("png")!.innerHTML = svg;
          const el = document.querySelector("#png svg") as SVGSVGElement;
          const box = el.viewBox.baseVal;
          if (box && box.width) {
            el.setAttribute("width", String(Math.ceil(box.width)));
            el.setAttribute("height", String(Math.ceil(box.height)));
            el.style.maxWidth = "none";
          }
        }, light);
        const png = await page.locator("#png").screenshot({ type: "png" });
        fs.writeFileSync(diagramFile(hash, "light.svg"), light);
        fs.writeFileSync(diagramFile(hash, "dark.svg"), dark);
        fs.writeFileSync(diagramFile(hash, "png"), png);
        fs.rmSync(diagramFile(hash, "err"), { force: true });
        stats.rendered++;
      } catch (error) {
        const message = String((error as Error).message ?? error).split("\n").slice(0, 3).join(" ");
        fs.writeFileSync(diagramFile(hash, "err"), message);
        stats.failed.push({ hash, error: message, code });
        // Mermaid leaves its error element in the DOM; clear it for the next diagram.
        await page.evaluate(() => document.querySelectorAll("body > [id^='dmmd-']").forEach((n) => n.remove()));
      }
    }
  } finally {
    await browser.close();
  }
  return stats;
}
