import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { loadDiagram } from "@/lib/content/diagrams";

/**
 * A mermaid diagram pre-rendered at build time. Both colour modes ship as
 * inline SVG and CSS shows the one matching [data-theme]; if the render is
 * missing or failed, readers see the diagram source instead.
 */
export function Diagram({ code, label }: { code: string; label?: string }) {
  const rendered = loadDiagram(code);
  if (!rendered) {
    return <CodeBlock code={code} language="text" title="Diagram (mermaid source)" hasCopyButton />;
  }
  // Natural width from the viewBox: wide diagrams keep readable text and scroll sideways.
  const width = Number(rendered.light.match(/viewBox="[-\d.]+ [-\d.]+ ([\d.]+)/)?.[1] ?? 0);
  return (
    <figure
      className="ss-diagram"
      role="img"
      aria-label={label ?? "Diagram"}
      style={width ? ({ "--ss-diagram-width": `${Math.round(width)}px` } as React.CSSProperties) : undefined}>
      <span className="ss-diagram-light" dangerouslySetInnerHTML={{ __html: rendered.light }} />
      <span className="ss-diagram-dark" dangerouslySetInnerHTML={{ __html: rendered.dark }} />
    </figure>
  );
}
