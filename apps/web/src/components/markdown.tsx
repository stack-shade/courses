import { Fragment } from "react";
import { jsx, jsxs } from "react/jsx-runtime";
import { toJsxRuntime, type Components } from "hast-util-to-jsx-runtime";
import { toString as hastToString } from "hast-util-to-string";
import type { Element, Root } from "hast";
import { Banner } from "@astryxdesign/core/Banner";
import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { Diagram } from "./diagram";
import { AnimFigure } from "./anim/anim-figure";
import type { AnimSpec } from "@/lib/content/anim";
import { externalLinks } from "@/lib/content/markdown";

type WithNode = { node?: Element; children?: React.ReactNode };

const ALERT: Record<string, { status: "info" | "success" | "warning" | "error"; title: string }> = {
  note: { status: "info", title: "Note" },
  tip: { status: "success", title: "Tip" },
  important: { status: "info", title: "Important" },
  warning: { status: "warning", title: "Warning" },
  caution: { status: "error", title: "Caution" },
};

function Pre({ node, children }: WithNode) {
  const code = node?.children.find((c): c is Element => c.type === "element" && c.tagName === "code");
  if (!code) return <pre>{children}</pre>;
  const classes = (code.properties?.className as string[] | undefined) ?? [];
  const language = classes.find((c) => c.startsWith("language-"))?.slice(9) ?? "text";
  const text = hastToString(code).replace(/\n$/, "");
  if (language === "mermaid") return <Diagram code={text} />;
  return <CodeBlock code={text} language={language} hasCopyButton hasLanguageLabel={language !== "text"} width="100%" />;
}

function Alert({ node, children }: WithNode) {
  const kind = String(node?.properties?.kind ?? "note");
  const isAnswer = String(node?.properties?.answer) === "true";
  if (isAnswer) {
    return (
      <Banner status="success" title="Show answer" className="ss-answer">
        <section className="ss-prose ss-banner-body">{children}</section>
      </Banner>
    );
  }
  const alert = ALERT[kind] ?? ALERT.note;
  return (
    <Banner
      status={alert.status}
      title={alert.title}
      description={<section className="ss-prose ss-banner-body">{children}</section>}
    />
  );
}

function Table({ children }: WithNode) {
  return (
    <figure className="ss-table">
      <table>{children}</table>
    </figure>
  );
}

function Anim({ node }: WithNode) {
  const spec = JSON.parse(String(node?.properties?.spec ?? "null")) as AnimSpec | null;
  return spec ? <AnimFigure spec={spec} /> : null;
}

const components = {
  pre: Pre,
  "ss-anim": Anim,
  "ss-alert": Alert,
  table: Table,
} as unknown as Components;

/** Render a HAST tree produced by renderMarkdown() as React (server component). */
export function Markdown({ tree }: { tree: Root }) {
  return toJsxRuntime(externalLinks(tree), {
    Fragment,
    jsx: jsx as never,
    jsxs: jsxs as never,
    components,
    passNode: true,
  });
}
