import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { courseSlugs, getDeck, getDoc, getOutline, listDecks } from "@/lib/content/course";
import { shortTitle } from "@/lib/nav";
import { loadDiagram } from "@/lib/content/diagrams";
import { PLACEHOLDER, nonEmpty, paths } from "@/lib/paths";
import { JsonLd, breadcrumbLd, pageMetadata } from "@/lib/seo";
import { Presenter } from "./presenter";
import type { DiagramMap } from "./slide-view";

type Kind = "lessons" | "case-studies";

export function deckStaticParams(kind: Kind) {
  const list = courseSlugs().flatMap((course) =>
    listDecks(course)
      .filter((d) => d.kind === kind)
      .map((d) => ({ course, slug: d.slug })),
  );
  return nonEmpty(list, { course: courseSlugs()[0] ?? "system-design", slug: PLACEHOLDER });
}

export function deckMetadata(kind: Kind, course: string, slug: string): Metadata {
  const deck = getDeck(course, kind, slug);
  if (!deck) return { title: "Not found", robots: { index: false } };
  const route = kind === "lessons" ? paths.lessonSlides(course, slug) : paths.caseSlides(course, slug);
  const short = shortTitle(getOutline(course).json.title);
  return pageMetadata({
    title: `Slides: ${deck.title} (${short})`,
    description: `${deck.slides.length}-slide deck${deck.subtitle ? ": " + deck.subtitle : ""}. Present it in the browser or download the .pptx.`,
    path: route,
    course,
    imageAlt: short,
  });
}

export function DeckPage({ kind, course, slug }: { kind: Kind; course: string; slug: string }) {
  const deck = getDeck(course, kind, slug);
  if (!deck || deck.slides.length === 0) notFound();
  const doc = getDoc(course, kind, slug);
  const diagrams: DiagramMap = {};
  for (const s of deck.slides) {
    if (s.mermaid) {
      const r = loadDiagram(s.mermaid);
      diagrams[s.mermaid] = r ? { light: r.light, dark: r.dark } : null;
    }
  }
  const back = kind === "lessons" ? paths.lesson(course, slug) : paths.caseStudy(course, slug);
  const route = kind === "lessons" ? paths.lessonSlides(course, slug) : paths.caseSlides(course, slug);
  return (
    <>
    <JsonLd
      data={breadcrumbLd([
        { name: "Courses", path: "/" },
        { name: shortTitle(getOutline(course).json.title), path: paths.course(course) },
        ...(doc ? [{ name: doc.title, path: back }] : []),
        { name: "Slides", path: route },
      ])}
    />
    <Presenter
      deck={deck}
      diagrams={diagrams}
      deckId={`${course}/${kind}/${slug}`}
      backHref={doc ? back : paths.course(course)}
      backLabel={doc ? (kind === "lessons" ? "Back to lesson" : "Back to case study") : "Back to course"}
      pptxHref={paths.pptx(course, slug)}
    />
    </>
  );
}
