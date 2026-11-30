/**
 * Build-time asset generation, run before `next build`:
 *   1. render every mermaid diagram in the course content to SVG + PNG (cached);
 *   2. export every slides.md deck to public/downloads/<course>/<deck>.pptx.
 * Content root: CONTENT_ROOT (default ../../courses).
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { CONTENT_ROOT } from "../src/lib/content/fs";
import { extractMermaid } from "../src/lib/content/diagrams";
import { courseSlugs, getDeck, listDecks } from "../src/lib/content/course";
import { renderDiagrams } from "./mermaid";
import { renderAnims } from "./anim";
import { renderOgImages } from "./og-image";
import { writePptx } from "./pptx";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const DOWNLOADS = path.join(ROOT, "public/downloads");

function walk(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) return walk(full);
    return e.name.endsWith(".md") ? [full] : [];
  });
}

async function main() {
  const started = Date.now();
  console.log(`[prebuild] content root: ${CONTENT_ROOT}`);
  const courses = courseSlugs();

  const codes = courses.flatMap((c) => walk(path.join(CONTENT_ROOT, c)).flatMap((f) => extractMermaid(fs.readFileSync(f, "utf8"))));
  const skip = process.env.SKIP_MERMAID === "1";
  if (skip) {
    console.log(`[prebuild] SKIP_MERMAID=1: ${codes.length} diagrams fall back to source`);
  } else {
    const stats = await renderDiagrams(codes);
    console.log(`[prebuild] mermaid: ${stats.total} unique, ${stats.rendered} rendered, ${stats.cached} cached, ${stats.failed.length} failed`);
    for (const f of stats.failed) {
      console.warn(`[prebuild]   ! ${f.hash}: ${f.error}\n${f.code.split("\n").slice(0, 3).map((l) => "      " + l).join("\n")}`);
    }
  }

  // Anim slides: final frame as PNG for the .pptx (articles animate in the browser).
  const animSpecs = courses.flatMap((course) =>
    listDecks(course).flatMap((ref) => (getDeck(course, ref.kind, ref.slug)?.slides ?? []).flatMap((s) => (s.anim ? [s.anim] : []))),
  );
  if (process.env.SKIP_ANIM === "1" || skip) {
    console.log(`[prebuild] SKIP_ANIM=1: ${animSpecs.length} anim slides export as text lists`);
  } else if (animSpecs.length) {
    const stats = await renderAnims(animSpecs);
    console.log(`[prebuild] anim: ${stats.total} unique, ${stats.rendered} rendered, ${stats.cached} cached, ${stats.failed.length} failed`);
    for (const f of stats.failed) console.warn(`[prebuild]   ! ${f.title}: ${f.error}`);
  }

  // One social card per course (public/og/<course>.png), cached by content.
  if (process.env.SKIP_OG === "1" || skip) console.log("[prebuild] SKIP_OG=1: course OG images not generated");
  else {
    const og = await renderOgImages(courses);
    console.log(`[prebuild] og images: ${og.rendered} rendered, ${og.cached} cached`);
  }

  fs.rmSync(DOWNLOADS, { recursive: true, force: true });
  let decks = 0;
  for (const course of courses) {
    for (const ref of listDecks(course)) {
      const deck = getDeck(course, ref.kind, ref.slug);
      if (!deck || deck.slides.length === 0) continue;
      await writePptx(deck, path.join(DOWNLOADS, course, `${ref.slug}.pptx`), {
        course,
        subject: ref.kind === "lessons" ? "Lesson slides" : "Case study slides",
      });
      decks++;
    }
  }
  console.log(`[prebuild] pptx: ${decks} decks → public/downloads`);
  console.log(`[prebuild] done in ${((Date.now() - started) / 1000).toFixed(1)}s`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
