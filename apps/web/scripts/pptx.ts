/**
 * Export every slides.md deck to a 16:9 .pptx with pptxgenjs. Each layout maps
 * to a slide design that mirrors the web presenter; speaker notes are kept and
 * mermaid diagrams are embedded as the PNGs rendered by scripts/mermaid.ts.
 */
import fs from "node:fs";
import path from "node:path";
import PptxGenJS from "pptxgenjs";
import { diagramFile, diagramHash } from "../src/lib/content/diagrams";
import { parseInline, plainInline, type Deck, type Slide } from "../src/lib/content/slides";
import { animCaptions } from "../src/lib/content/anim";
import { animPng } from "./anim";

type Pptx = InstanceType<typeof PptxGenJS>;
type PSlide = ReturnType<Pptx["addSlide"]>;
type TextRun = { text: string; options?: Record<string, unknown> };

const W = 13.333;
const H = 7.5;
const PAD = 0.75;
const FONT = "Arial";
const MONO = "Courier New";
const C = {
  ink: "1B1B1B",
  body: "333333",
  muted: "6B6B6B",
  faint: "F1F1F1",
  line: "D4D4D4",
  white: "FFFFFF",
  dark: "1B1B1B",
  darkMuted: "B9B9B9",
  success: "1F7A3A",
};

function runs(text: string, base: Record<string, unknown> = {}): TextRun[] {
  return parseInline(text).map((r) => ({
    text: r.text,
    options: {
      ...base,
      ...(r.type === "bold" ? { bold: true, color: (base.boldColor as string) ?? C.ink } : {}),
      ...(r.type === "em" ? { italic: true } : {}),
      ...(r.type === "code" ? { fontFace: MONO, color: (base.codeColor as string) ?? C.ink } : {}),
    },
  }));
}

function paragraphs(items: string[], base: Record<string, unknown>, bullet: unknown = true): TextRun[] {
  const out: TextRun[] = [];
  items.forEach((item) => {
    const r = runs(item, base);
    r.forEach((run, j) => {
      run.options = {
        ...run.options,
        bullet: j === 0 ? bullet : undefined,
        breakLine: j === r.length - 1,
        paraSpaceAfter: 10,
      };
    });
    out.push(...r);
  });
  return out;
}

function chrome(s: PSlide, deck: Deck, index: number, total: number, dark = false) {
  const color = dark ? C.darkMuted : C.muted;
  s.addText(deck.title, { x: PAD, y: H - 0.55, w: 8, h: 0.3, fontFace: FONT, fontSize: 11, color });
  s.addText(`${index + 1} / ${total}`, {
    x: W - PAD - 2,
    y: H - 0.55,
    w: 2,
    h: 0.3,
    fontFace: FONT,
    fontSize: 11,
    color,
    align: "right",
  });
  s.addShape("rect", { x: 0, y: H - 0.08, w: W, h: 0.08, fill: { color: dark ? "333333" : C.faint }, line: { type: "none" } });
  s.addShape("rect", {
    x: 0,
    y: H - 0.08,
    w: Math.max(0.05, (W * (index + 1)) / total),
    h: 0.08,
    fill: { color: dark ? C.white : C.ink },
    line: { type: "none" },
  });
}

function heading(s: PSlide, text: string, y = 0.6, size = 34) {
  s.addText(runs(text, { fontFace: FONT, fontSize: size, color: C.ink, bold: true }), {
    x: PAD,
    y,
    w: W - PAD * 2,
    h: 1.0,
    valign: "top",
    fit: "shrink",
  });
}

function kicker(s: PSlide, text: string, y: number, color = C.muted) {
  s.addText(text.toUpperCase(), { x: PAD, y, w: 8, h: 0.35, fontFace: FONT, fontSize: 13, bold: true, color, charSpacing: 2 });
}

function pngSize(file: string): { w: number; h: number } {
  const buf = fs.readFileSync(file);
  return { w: buf.readUInt32BE(16), h: buf.readUInt32BE(20) };
}

function addSlide(pptx: Pptx, deck: Deck, slide: Slide, total: number) {
  const s = pptx.addSlide();
  const dark = slide.layout === "title";
  s.background = { color: dark ? C.dark : slide.layout === "section" ? C.faint : C.white };

  switch (slide.layout) {
    case "title": {
      kicker(s, "StackShade Courses", 1.6, C.darkMuted);
      s.addText(runs(slide.title, { fontFace: FONT, fontSize: 52, bold: true, color: C.white, boldColor: C.white }), {
        x: PAD, y: 2.1, w: W - PAD * 2, h: 2.4, valign: "top", fit: "shrink",
      });
      if (slide.lines[0])
        s.addText(runs(slide.lines[0], { fontFace: FONT, fontSize: 24, color: C.darkMuted, codeColor: C.white }), {
          x: PAD, y: 4.6, w: W - PAD * 2, h: 1, valign: "top",
        });
      break;
    }
    case "section": {
      kicker(s, "Section", 2.4);
      s.addText(runs(slide.title, { fontFace: FONT, fontSize: 48, bold: true, color: C.ink }), {
        x: PAD, y: 2.8, w: W - PAD * 2, h: 1.6, valign: "top", fit: "shrink",
      });
      if (slide.lines[0])
        s.addText(runs(slide.lines[0], { fontFace: FONT, fontSize: 22, color: C.muted }), {
          x: PAD, y: 4.5, w: W - PAD * 2, h: 0.8,
        });
      break;
    }
    case "statement": {
      s.addText(runs(slide.title, { fontFace: FONT, fontSize: 44, bold: true, color: C.ink }), {
        x: PAD + 0.5, y: 1.6, w: W - PAD * 2 - 1, h: 2.8, align: "center", valign: "middle", fit: "shrink",
      });
      if (slide.lines[0])
        s.addText(runs(slide.lines[0], { fontFace: FONT, fontSize: 22, color: C.muted }), {
          x: PAD + 0.5, y: 4.5, w: W - PAD * 2 - 1, h: 1, align: "center", valign: "top",
        });
      break;
    }
    case "numbers": {
      heading(s, slide.title);
      const n = Math.max(1, slide.numbers.length);
      const gap = 0.3;
      const cw = (W - PAD * 2 - gap * (n - 1)) / n;
      slide.numbers.forEach((num, i) => {
        const x = PAD + i * (cw + gap);
        s.addShape("roundRect", { x, y: 2.2, w: cw, h: 3.6, fill: { color: C.faint }, line: { color: C.line, width: 1 }, rectRadius: 0.12 });
        s.addText(num.value, { x: x + 0.3, y: 2.5, w: cw - 0.6, h: 1.6, fontFace: FONT, fontSize: n > 3 ? 34 : 42, bold: true, color: C.ink, valign: "bottom", fit: "shrink" });
        s.addText(runs(num.label, { fontFace: FONT, fontSize: 18, color: C.muted }), { x: x + 0.3, y: 4.2, w: cw - 0.6, h: 1.4, valign: "top" });
      });
      break;
    }
    case "compare": {
      heading(s, slide.title);
      const cols = slide.columns.slice(0, 2);
      const gap = 0.4;
      const cw = (W - PAD * 2 - gap) / 2;
      cols.forEach((col, i) => {
        const x = PAD + i * (cw + gap);
        s.addShape("roundRect", { x, y: 1.9, w: cw, h: 4.6, fill: { color: i === 0 ? C.faint : C.white }, line: { color: C.line, width: 1 }, rectRadius: 0.12 });
        s.addText(runs(col.title, { fontFace: FONT, fontSize: 22, bold: true, color: C.ink }), { x: x + 0.35, y: 2.1, w: cw - 0.7, h: 0.6 });
        s.addText(paragraphs(col.bullets, { fontFace: FONT, fontSize: 18, color: C.body }), { x: x + 0.35, y: 2.8, w: cw - 0.7, h: 3.5, valign: "top", fit: "shrink" });
      });
      break;
    }
    case "diagram": {
      heading(s, slide.title);
      const hasCaption = Boolean(slide.lines[0]);
      const box = { x: PAD, y: 1.75, w: W - PAD * 2, h: hasCaption ? 4.4 : 4.9 };
      const png = slide.mermaid ? diagramFile(diagramHash(slide.mermaid), "png") : null;
      if (png && fs.existsSync(png)) {
        const { w, h } = pngSize(png);
        const scale = Math.min(box.w / w, box.h / h);
        const iw = w * scale;
        const ih = h * scale;
        s.addImage({ path: png, x: box.x + (box.w - iw) / 2, y: box.y + (box.h - ih) / 2, w: iw, h: ih });
      } else if (slide.mermaid) {
        s.addText(slide.mermaid, { ...box, fontFace: MONO, fontSize: 14, color: C.body, fill: { color: C.faint }, valign: "top" });
      }
      if (hasCaption)
        s.addText(runs(slide.lines[0], { fontFace: FONT, fontSize: 18, color: C.muted }), { x: PAD, y: 6.25, w: W - PAD * 2, h: 0.5, align: "center" });
      break;
    }
    case "anim": {
      // Final frame as an image (rendered by scripts/anim.ts); a native list of the steps if it is missing.
      heading(s, slide.title);
      const spec = slide.anim;
      const captions = spec ? animCaptions(spec) : [];
      const note = slide.lines[0];
      const box = { x: PAD, y: 1.7, w: W - PAD * 2, h: note ? 4.05 : 4.5 };
      const png = spec ? animPng(spec) : null;
      if (png && fs.existsSync(png)) {
        const { w, h } = pngSize(png);
        const scale = Math.min(box.w / w, box.h / h);
        const iw = w * scale;
        const ih = h * scale;
        s.addImage({ path: png, x: box.x + (box.w - iw) / 2, y: box.y + (box.h - ih) / 2, w: iw, h: ih, altText: spec?.title });
        s.addText(captions[captions.length - 1] ?? "", { x: PAD, y: box.y + box.h + 0.1, w: W - PAD * 2, h: 0.45, fontFace: FONT, fontSize: 16, color: C.body, align: "center" });
      } else if (captions.length) {
        const items = captions.map((c, i) => `${i + 1}. ${c}`);
        s.addText(paragraphs(items, { fontFace: FONT, fontSize: items.length > 6 ? 16 : 20, color: C.body }, false), {
          ...box, h: box.h + 0.5, valign: "top", fit: "shrink",
        });
      }
      if (note)
        s.addText(runs(note, { fontFace: FONT, fontSize: 16, color: C.muted }), { x: PAD, y: 6.4, w: W - PAD * 2, h: 0.4, align: "center" });
      break;
    }
    case "code": {
      heading(s, slide.title);
      const code = slide.code?.code ?? "";
      s.addShape("roundRect", { x: PAD, y: 1.8, w: W - PAD * 2, h: 4.8, fill: { color: C.dark }, line: { type: "none" }, rectRadius: 0.12 });
      if (slide.code?.language)
        s.addText(slide.code.language, { x: W - PAD - 2.2, y: 1.9, w: 2, h: 0.35, fontFace: MONO, fontSize: 12, color: C.darkMuted, align: "right" });
      s.addText(code, { x: PAD + 0.35, y: 2.15, w: W - PAD * 2 - 0.7, h: 4.3, fontFace: MONO, fontSize: code.split("\n").length > 10 ? 15 : 18, color: "F1F1F1", valign: "top", fit: "shrink" });
      if (slide.lines[0])
        s.addText(runs(slide.lines[0], { fontFace: FONT, fontSize: 16, color: C.muted }), { x: PAD, y: 6.65, w: W - PAD * 2, h: 0.35 });
      break;
    }
    case "quiz": {
      kicker(s, "Quick check", 0.55);
      s.addText(runs(slide.title, { fontFace: FONT, fontSize: 32, bold: true, color: C.ink }), { x: PAD, y: 0.9, w: W - PAD * 2, h: 1.2, valign: "top", fit: "shrink" });
      const opts = slide.options;
      const oh = Math.min(0.95, 4.2 / Math.max(1, opts.length));
      opts.forEach((opt, i) => {
        const y = 2.3 + i * (oh + 0.18);
        s.addShape("roundRect", { x: PAD, y, w: W - PAD * 2, h: oh, fill: { color: C.white }, line: { color: C.line, width: 1.25 }, rectRadius: 0.1 });
        s.addText(String.fromCharCode(65 + i), { x: PAD + 0.2, y: y + (oh - 0.55) / 2, w: 0.55, h: 0.55, fontFace: FONT, fontSize: 18, bold: true, color: C.ink, align: "center", valign: "middle", fill: { color: C.faint } });
        s.addText(runs(opt.text, { fontFace: FONT, fontSize: 20, color: C.body }), { x: PAD + 1, y, w: W - PAD * 2 - 1.2, h: oh, valign: "middle", fit: "shrink" });
      });
      break;
    }
    case "recap":
    case "bullets":
    default: {
      heading(s, slide.title);
      const items = slide.bullets.length ? slide.bullets : slide.lines;
      const bullet = slide.layout === "recap" ? { code: "2713" } : { indent: 24 };
      s.addText(paragraphs(items, { fontFace: FONT, fontSize: items.length > 5 ? 22 : 26, color: C.body }, bullet), {
        x: PAD, y: 1.8, w: W - PAD * 2, h: 4.7, valign: "top", fit: "shrink",
      });
      break;
    }
  }

  chrome(s, deck, slide.index, total, dark);
  let notes = slide.notes;
  if (slide.layout === "quiz") {
    const i = slide.options.findIndex((o) => o.correct);
    if (i >= 0) notes += `\n\nAnswer: ${String.fromCharCode(65 + i)}. ${plainInline(slide.options[i].text)}`;
  }
  if (slide.layout === "anim" && slide.anim) {
    const steps = animCaptions(slide.anim).map((c, i) => `${i + 1}. ${c}`);
    notes += `${notes ? "\n\n" : ""}Animation steps (${slide.anim.title}):\n${steps.join("\n")}`;
  }
  if (notes) s.addNotes(notes);
}

export async function writePptx(deck: Deck, file: string, meta: { course: string; subject: string }) {
  const pptx = new PptxGenJS();
  pptx.layout = "LAYOUT_WIDE";
  pptx.author = "StackShade";
  pptx.company = "StackShade";
  pptx.title = deck.title;
  pptx.subject = meta.subject;
  pptx.theme = { headFontFace: FONT, bodyFontFace: FONT };
  for (const slide of deck.slides) addSlide(pptx, deck, slide, deck.slides.length);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  await pptx.writeFile({ fileName: file, compression: true });
}
