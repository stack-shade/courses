import { courseSlugs, getDoc, getGlossary, getOutline } from "./course";
import { paths } from "../paths";
import { shortTitle } from "../nav";
import type { DocKind } from "./types";

export interface SearchDoc {
  id: string;
  kind: "Lesson" | "Case study" | "Lab" | "Project" | "Glossary";
  title: string;
  section: string;
  text: string;
  url: string;
  /** Course slug and short name, for the course filter and result labels. */
  course: string;
  courseLabel: string;
}

const KIND_LABEL: Record<DocKind, SearchDoc["kind"]> = {
  lessons: "Lesson",
  "case-studies": "Case study",
  labs: "Lab",
  projects: "Project",
};

/** One search document per H2 section of every available page, plus glossary terms. */
export function buildSearchDocs(): SearchDoc[] {
  const docs: SearchDoc[] = [];
  for (const course of courseSlugs()) {
    const o = getOutline(course);
    const courseLabel = shortTitle(o.json.title);
    const sets: [DocKind, { slug: string; available: boolean }[], (c: string, s: string) => string][] = [
      ["lessons", o.lessons, paths.lesson],
      ["case-studies", o.caseStudies, paths.caseStudy],
      ["labs", o.labs, paths.lab],
      ["projects", o.projects, paths.project],
    ];
    for (const [kind, list, route] of sets) {
      for (const item of list.filter((i) => i.available)) {
        const doc = getDoc(course, kind, item.slug);
        if (!doc) continue;
        const base = route(course, item.slug);
        docs.push({
          id: `${course}:${kind}:${item.slug}`,
          course,
          courseLabel,
          kind: KIND_LABEL[kind],
          title: doc.title,
          section: "",
          text: doc.summary,
          url: base,
        });
        for (const s of doc.rendered.sections) {
          if (!s.heading) continue;
          docs.push({
            id: `${course}:${kind}:${item.slug}#${s.id}`,
            course,
            courseLabel,
            kind: KIND_LABEL[kind],
            title: doc.title,
            section: s.heading,
            text: s.text.replace(/\s+/g, " ").slice(0, 2000),
            url: `${base}#${s.id}`,
          });
        }
      }
    }
    for (const t of getGlossary(course)) {
      docs.push({
        id: `${course}:glossary:${t.term}`,
        course,
        courseLabel,
        kind: "Glossary",
        title: t.term,
        section: "",
        text: t.definition,
        url: paths.glossary(course) + "#term-" + t.term.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
      });
    }
  }
  return docs;
}
