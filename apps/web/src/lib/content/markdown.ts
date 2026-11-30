import matter from "gray-matter";
import { unified } from "unified";
import remarkParse from "remark-parse";
import remarkGfm from "remark-gfm";
import remarkRehype from "remark-rehype";
import rehypeSlug from "rehype-slug";
import { visit, SKIP } from "unist-util-visit";
import { toString as hastToString } from "hast-util-to-string";
import type { Root as MdRoot, Blockquote, Paragraph, Link, Heading, Code } from "mdast";
import type { Root as HastRoot, Element } from "hast";
import type { DocKind, TocItem } from "./types";
import { paths } from "../paths";
import { animCaptions, parseAnim } from "./anim";

/**
 * Markdown → HAST at build time. Supported extras (content-format.md):
 * GFM tables, GitHub alerts (`> [!NOTE]`), heading ids, mermaid fences,
 * Practice answers (`> [!TIP]` starting with **Answer:**), and relative
 * links between content files rewritten to site routes.
 */

const ALERTS = ["NOTE", "TIP", "IMPORTANT", "WARNING", "CAUTION"] as const;

function remarkAlerts() {
  return (tree: MdRoot) => {
    visit(tree, "blockquote", (node: Blockquote) => {
      const first = node.children[0] as Paragraph | undefined;
      if (!first || first.type !== "paragraph") return;
      const text = first.children[0];
      if (!text || text.type !== "text") return;
      const m = text.value.match(/^\[!(\w+)\][ \t]*\n?/);
      if (!m || !ALERTS.includes(m[1].toUpperCase() as (typeof ALERTS)[number])) return;
      text.value = text.value.slice(m[0].length);
      if (!text.value) first.children.shift();
      let isAnswer = false;
      const lead = first.children[0];
      if (lead && lead.type === "strong" && /^answer:?$/i.test(mdText(lead).trim())) {
        isAnswer = true;
        first.children.shift();
        const next = first.children[0];
        if (next && next.type === "text") next.value = next.value.replace(/^[:\s]+/, "");
      }
      if (first.children.length === 0) node.children.shift();
      node.data = {
        ...node.data,
        hName: "ss-alert",
        hProperties: { kind: m[1].toLowerCase(), answer: isAnswer ? "true" : "false" },
      };
    });
  };
}

function mdText(node: unknown): string {
  const n = node as { value?: string; children?: unknown[] };
  if (typeof n.value === "string") return n.value;
  return (n.children ?? []).map(mdText).join("");
}

const KIND_SEGMENTS: DocKind[] = ["lessons", "case-studies", "labs", "projects"];

/** Map a relative link between content files to a site route. */
export function rewriteContentLink(url: string, course: string, kind: DocKind): string {
  if (/^([a-z]+:|#|\/)/i.test(url)) return url;
  const [target, hash] = url.split("#");
  const parts = target.split("/").filter((p) => p && p !== "." && p !== "..");
  const file = parts[parts.length - 1] ?? "";
  if (!/\.(md|json)$/i.test(file) && parts.length > 0 && file.includes(".")) {
    // A code file next to a lab: link to GitHub.
    return url;
  }
  const folders = /\.(md)$/i.test(file) ? parts.slice(0, -1) : parts;
  const slug = folders[folders.length - 1];
  const kindSeg = folders.find((p) => (KIND_SEGMENTS as string[]).includes(p)) as DocKind | undefined;
  const k = kindSeg ?? kind;
  const suffix = hash ? "#" + hash : "";
  if (file.toLowerCase() === "glossary.json" || slug === "glossary") return paths.glossary(course) + suffix;
  if (!slug) return paths.course(course) + suffix;
  switch (k) {
    case "lessons":
      return paths.lesson(course, slug) + suffix;
    case "case-studies":
      return paths.caseStudy(course, slug) + suffix;
    case "labs":
      return paths.lab(course, slug) + suffix;
    case "projects":
      return paths.project(course, slug) + suffix;
  }
}

function remarkLinks(options: { course: string; kind: DocKind; codeBase?: string }) {
  return (tree: MdRoot) => {
    visit(tree, "link", (node: Link) => {
      const url = node.url;
      if (/^([a-z]+:|#|\/)/i.test(url)) return;
      const file = url.split("#")[0].split("/").pop() ?? "";
      if (options.codeBase && file.includes(".") && !/\.(md|json)$/i.test(file)) {
        node.url = options.codeBase + url.replace(/^\.\//, "");
        return;
      }
      node.url = rewriteContentLink(url, options.course, options.kind);
    });
  };
}

/**
 * ```anim fences become <ss-anim spec="…"> elements rendered by AnimFigure.
 * Invalid JSON fails the build with the file and line.
 */
function remarkAnim(options: { file?: string }) {
  return (tree: MdRoot) => {
    visit(tree, "code", (node: Code) => {
      if (node.lang !== "anim") return;
      const where = `${options.file ?? "markdown"}:${node.position?.start.line ?? "?"}`;
      const spec = parseAnim(node.value, where);
      node.data = { ...node.data, hName: "ss-anim", hProperties: { spec: JSON.stringify(spec) }, hChildren: [] };
    });
  };
}

/** Drop a leading H1 (front matter already provides the title). */
function remarkDropH1() {
  return (tree: MdRoot) => {
    const first = tree.children.find((n) => n.type !== "yaml");
    if (first && first.type === "heading" && (first as Heading).depth === 1) {
      tree.children.splice(tree.children.indexOf(first), 1);
    }
  };
}

export interface RenderedMarkdown {
  data: Record<string, unknown>;
  tree: HastRoot;
  toc: TocItem[];
  /** Plain text per H2 section, for the search index. */
  sections: { id: string; heading: string; text: string }[];
  wordCount: number;
}

export function renderMarkdown(
  source: string,
  options: { course: string; kind: DocKind; codeBase?: string; file?: string },
): RenderedMarkdown {
  const { data, content } = matter(source.replace(/\r\n/g, "\n"));
  const processor = unified()
    .use(remarkParse)
    .use(remarkGfm)
    .use(remarkDropH1)
    .use(remarkAlerts)
    .use(remarkLinks, options)
    .use(remarkAnim, options)
    .use(remarkRehype)
    .use(rehypeSlug);
  const tree = processor.runSync(processor.parse(content)) as HastRoot;

  const toc: TocItem[] = [];
  const sections: RenderedMarkdown["sections"] = [];
  let current: { id: string; heading: string; text: string[] } = { id: "", heading: "", text: [] };
  for (const node of tree.children) {
    if (node.type !== "element") continue;
    const el = node as Element;
    if (el.tagName === "h2" || el.tagName === "h3") {
      const id = String(el.properties?.id ?? "");
      const label = hastToString(el);
      toc.push({ id, label, level: el.tagName === "h2" ? 2 : 3 });
      if (el.tagName === "h2") {
        if (current.text.length || current.heading) sections.push({ ...current, text: current.text.join(" ") });
        current = { id, heading: label, text: [] };
        continue;
      }
    }
    if (el.tagName === "pre") {
      const code = el.children[0] as Element | undefined;
      const cls = (code?.properties?.className as string[] | undefined) ?? [];
      if (cls.includes("language-mermaid")) continue;
    }
    if (el.tagName === "ss-anim") {
      const spec = JSON.parse(String(el.properties?.spec ?? "{}"));
      current.text.push([spec.title, ...animCaptions(spec)].join(" "));
      continue;
    }
    current.text.push(hastToString(el));
  }
  if (current.text.length || current.heading) sections.push({ ...current, text: current.text.join(" ") });

  const wordCount = content.split(/\s+/).filter(Boolean).length;
  return { data, tree, toc, sections, wordCount };
}

/** Mark external links so they open in a new tab. */
export function externalLinks(tree: HastRoot): HastRoot {
  visit(tree, "element", (el: Element) => {
    if (el.tagName === "a" && typeof el.properties?.href === "string" && /^https?:/.test(el.properties.href)) {
      el.properties.target = "_blank";
      el.properties.rel = ["noopener", "noreferrer"];
    }
    if (el.tagName === "pre") return SKIP;
  });
  return tree;
}
