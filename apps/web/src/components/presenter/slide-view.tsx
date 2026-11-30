"use client";

import { Fragment, useEffect, useState } from "react";
import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { parseInline } from "@/lib/content/inline";
import type { Slide } from "@/lib/content/slides";
import { AnimStage } from "../anim/anim-figure";

export type DiagramMap = Record<string, { light: string; dark: string } | null>;

/** Inline Markdown on slides: **bold**, `code`, *emphasis*. */
export function Inline({ text }: { text: string }) {
  return (
    <>
      {parseInline(text).map((r, i) => (
        <Fragment key={i}>
          {r.type === "bold" ? <strong>{r.text}</strong> : r.type === "code" ? <code>{r.text}</code> : r.type === "em" ? <em>{r.text}</em> : r.text}
        </Fragment>
      ))}
    </>
  );
}

/**
 * Count a bold number up from zero ("10,000 QPS", "95%", "1.2 s"): the first
 * number in the text animates, the rest stays. Only on the live slide.
 */
function CountUp({ value, isAnimated }: { value: string; isAnimated: boolean }) {
  const m = value.match(/^([^\d]*?)(\d[\d,]*(?:\.\d+)?)(.*)$/s);
  const target = m ? Number(m[2].replace(/,/g, "")) : NaN;
  const [shown, setShown] = useState<number | null>(null);
  useEffect(() => {
    if (!isAnimated || !Number.isFinite(target) || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const start = performance.now();
    const dur = 400;
    let raf = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / dur);
      const eased = 1 - Math.pow(1 - t, 3);
      setShown(t >= 1 ? null : target * eased);
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [isAnimated, target]);
  if (!m || shown === null) return <>{value}</>;
  const decimals = m[2].split(".")[1]?.length ?? 0;
  const formatted = shown.toLocaleString("en", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
    useGrouping: m[2].includes(","),
  });
  return (
    <>
      {m[1]}
      {formatted}
      {m[3]}
    </>
  );
}

function Bullets({ items }: { items: string[] }) {
  return (
    <ul className="ss-slide-bullets" data-dense={items.length > 5 ? "true" : undefined}>
      {items.map((b, i) => (
        <li key={i} style={{ "--i": i } as React.CSSProperties}>
          <Inline text={b} />
        </li>
      ))}
    </ul>
  );
}

function Body({ slide, diagrams, animStep, animPrev, isAnimated }: { slide: Slide; diagrams: DiagramMap; animStep?: number; animPrev?: number; isAnimated: boolean }) {
  const title = (
    <h2 className="ss-slide-title">
      <Inline text={slide.title} />
    </h2>
  );
  const lead = slide.lines[0] ? (
    <p className="ss-slide-lead">
      <Inline text={slide.lines[0]} />
    </p>
  ) : null;

  switch (slide.layout) {
    case "title":
      return (
        <>
          <p className="ss-slide-kicker">StackShade Courses</p>
          <h1 className="ss-slide-title">
            <Inline text={slide.title} />
          </h1>
          {lead}
        </>
      );
    case "section":
      return (
        <>
          <p className="ss-slide-kicker">Section</p>
          {title}
          {lead}
        </>
      );
    case "statement":
      return (
        <>
          {title}
          {lead}
        </>
      );
    case "numbers":
      return (
        <>
          {title}
          <section className="ss-slide-numbers" data-count={slide.numbers.length}>
            {slide.numbers.map((n, i) => (
              <figure key={i} className="ss-slide-number" style={{ "--i": i } as React.CSSProperties}>
                <strong className="ss-slide-number-value">
                  <CountUp value={n.value} isAnimated={isAnimated} />
                </strong>
                <p className="ss-slide-number-label">
                  <Inline text={n.label} />
                </p>
              </figure>
            ))}
          </section>
        </>
      );
    case "compare":
      return (
        <>
          {title}
          <section className="ss-slide-compare">
            {slide.columns.slice(0, 2).map((c, i) => (
              <section key={i} className="ss-slide-column">
                <h3>
                  <Inline text={c.title} />
                </h3>
                <Bullets items={c.bullets} />
              </section>
            ))}
          </section>
        </>
      );
    case "diagram": {
      const svg = slide.mermaid ? diagrams[slide.mermaid] : null;
      return (
        <>
          {title}
          <figure className="ss-slide-figure">
            {svg ? (
              <span className="ss-slide-diagram" role="img" aria-label={slide.title}>
                <span className="ss-diagram-light" dangerouslySetInnerHTML={{ __html: svg.light }} />
                <span className="ss-diagram-dark" dangerouslySetInnerHTML={{ __html: svg.dark }} />
              </span>
            ) : (
              <pre className="ss-slide-source">{slide.mermaid}</pre>
            )}
          </figure>
          {slide.lines[0] && (
            <p className="ss-slide-caption">
              <Inline text={slide.lines[0]} />
            </p>
          )}
        </>
      );
    }
    case "anim":
      return (
        <>
          {title}
          {slide.anim ? (
            <AnimStage spec={slide.anim} step={animStep} prev={animPrev} isAnimated={isAnimated} />
          ) : (
            <p className="ss-slide-lead">Animation missing.</p>
          )}
          {slide.lines[0] && (
            <p className="ss-slide-caption ss-slide-anim-note">
              <Inline text={slide.lines[0]} />
            </p>
          )}
        </>
      );
    case "code":
      return (
        <>
          {title}
          <figure className="ss-slide-code">
            <CodeBlock
              code={slide.code?.code ?? ""}
              language={slide.code?.language ?? "text"}
              hasLanguageLabel={Boolean(slide.code?.language && slide.code.language !== "text")}
              hasCopyButton={false}
              width="100%"
            />
          </figure>
          {lead}
        </>
      );
    case "quiz":
      return (
        <>
          <p className="ss-slide-kicker">Quick check</p>
          {title}
          <ol className="ss-slide-options">
            {slide.options.map((o, i) => (
              <li key={i} className="ss-slide-option" data-correct={o.correct ? "true" : "false"} style={{ "--i": i } as React.CSSProperties}>
                <span className="ss-slide-option-letter">{String.fromCharCode(65 + i)}</span>
                <span>
                  <Inline text={o.text} />
                </span>
              </li>
            ))}
          </ol>
        </>
      );
    case "recap":
    case "bullets":
    default:
      return (
        <>
          {title}
          <Bullets items={slide.bullets.length ? slide.bullets : slide.lines} />
        </>
      );
  }
}

/** One 16:9 slide. Sizes scale with its width (CSS container units). */
export function SlideView({
  slide,
  total,
  deckTitle,
  diagrams,
  isRevealed = false,
  hasChrome = true,
  isAnimated = false,
  animStep,
  animPrev,
}: {
  slide: Slide;
  total: number;
  deckTitle: string;
  diagrams: DiagramMap;
  isRevealed?: boolean;
  hasChrome?: boolean;
  /** The live slide: entrance transitions, count-up numbers and anim motion. */
  isAnimated?: boolean;
  /** Current step of an `anim` slide; undefined shows the final frame (overview, print). */
  animStep?: number;
  animPrev?: number;
}) {
  return (
    <section
      className="ss-slide"
      data-layout={slide.layout}
      data-animated={isAnimated ? "true" : undefined}
      data-revealed={isRevealed ? "true" : undefined}
      aria-roledescription="slide"
      aria-label={`Slide ${slide.index + 1} of ${total}: ${slide.title}`}>
      <article className="ss-slide-inner">
        <Body slide={slide} diagrams={diagrams} animStep={animStep} animPrev={animPrev} isAnimated={isAnimated} />
      </article>
      {hasChrome && (
        <>
          <footer className="ss-slide-footer">
            <span>{deckTitle}</span>
            <span>
              {slide.index + 1} / {total}
            </span>
          </footer>
          <span className="ss-slide-progress" style={{ width: `${((slide.index + 1) / total) * 100}%` }} />
        </>
      )}
    </section>
  );
}
