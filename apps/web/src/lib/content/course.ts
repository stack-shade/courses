import path from "node:path";
import { contentPath, exists, listFiles, readJson, readText } from "./fs";
import { renderMarkdown, type RenderedMarkdown } from "./markdown";
import { parseDeck, type Deck } from "./slides";
import type {
  Catalog,
  Checkpoint,
  CourseJson,
  DocKind,
  GlossaryEntry,
  ItemJson,
  LessonJson,
  Quiz,
  Source,
  Status,
} from "./types";
import { SITE } from "../site";

/**
 * Content access for pages and build scripts. course.json is the single
 * source of truth for order, titles, slugs and status; a listed item whose
 * files do not exist yet is "coming soon" and never linked.
 */

const memo = new Map<string, unknown>();
function cached<T>(key: string, load: () => T): T {
  if (!memo.has(key)) memo.set(key, load());
  return memo.get(key) as T;
}

const MAIN_FILE: Record<DocKind, string> = {
  lessons: "index.md",
  "case-studies": "index.md",
  labs: "README.md",
  projects: "README.md",
};

export function docFile(course: string, kind: DocKind, slug: string): string {
  return contentPath(course, kind, slug, MAIN_FILE[kind]);
}

export function getCatalog(): Catalog {
  return cached("catalog", () => {
    const catalog = readJson<Catalog>(contentPath("catalog.json"));
    if (!catalog) throw new Error(`catalog.json not found under ${contentPath()}`);
    return catalog;
  });
}

export function courseSlugs(): string[] {
  return getCatalog()
    .courses.filter((c) => c.status !== "planned" && exists(contentPath(c.path)))
    .map((c) => c.slug);
}

export function getCourseJson(course: string): CourseJson {
  return cached("course:" + course, () => {
    const json = readJson<CourseJson>(contentPath(course, "course.json"));
    if (!json) throw new Error(`course.json missing for ${course}`);
    return json;
  });
}

// ---------------------------------------------------------------------------
// Resolved course outline
// ---------------------------------------------------------------------------

export interface LessonEntry extends LessonJson {
  available: boolean;
  hasSlides: boolean;
  hasQuiz: boolean;
  moduleNumber: number;
}

export interface ItemEntry extends ItemJson {
  kind: DocKind;
  available: boolean;
  hasSlides: boolean;
  afterLessonSlug?: string;
  afterLessonNumber?: number;
  number: number;
}

export interface CheckpointEntry {
  number: number;
  file: string;
  moduleSlug: string;
  moduleTitle: string;
  available: boolean;
}

export interface ModuleEntry {
  slug: string;
  number: number;
  title: string;
  summary: string;
  lessons: LessonEntry[];
  checkpoint?: CheckpointEntry;
}

export interface CourseOutline {
  json: CourseJson;
  modules: ModuleEntry[];
  lessons: LessonEntry[];
  caseStudies: ItemEntry[];
  labs: ItemEntry[];
  projects: ItemEntry[];
  checkpoints: CheckpointEntry[];
  hasGlossary: boolean;
}

function frontStatus(file: string): Status | null {
  const text = readText(file);
  const m = text?.match(/^---[\s\S]*?\nstatus:\s*["']?(\w+)["']?/);
  return (m?.[1] as Status) ?? null;
}

export function getOutline(course: string): CourseOutline {
  return cached("outline:" + course, () => {
    const json = getCourseJson(course);
    const moduleNumber = new Map(json.modules.map((m) => [m.slug, m.number]));
    const lessons: LessonEntry[] = json.lessons.map((l) => {
      const file = docFile(course, "lessons", l.slug);
      const available = exists(file);
      return {
        ...l,
        status: (available && frontStatus(file)) || l.status,
        available,
        hasSlides: exists(contentPath(course, "lessons", l.slug, "slides.md")),
        hasQuiz: exists(contentPath(course, "lessons", l.slug, "quiz.json")),
        moduleNumber: moduleNumber.get(l.module) ?? 0,
      };
    });
    const bySlug = new Map(lessons.map((l) => [l.slug, l]));
    const byNumber = new Map(lessons.map((l) => [l.number, l]));

    const items = (kind: DocKind, list: ItemJson[] = []): ItemEntry[] =>
      list.map((item, i) => {
        const file = docFile(course, kind, item.slug);
        const available = exists(file);
        const after =
          typeof item.afterLesson === "number"
            ? byNumber.get(item.afterLesson)
            : typeof item.afterLesson === "string"
              ? bySlug.get(item.afterLesson)
              : undefined;
        const num = Number(item.slug.match(/^(\d+)-/)?.[1] ?? i + 1);
        return {
          ...item,
          kind,
          status: (available && frontStatus(file)) || item.status,
          available,
          hasSlides: exists(contentPath(course, kind, item.slug, "slides.md")),
          afterLessonSlug: after?.slug,
          afterLessonNumber: after?.number,
          number: num,
        };
      });

    const checkpoints: CheckpointEntry[] = json.modules
      .filter((m) => m.checkpoint)
      .map((m) => ({
        number: m.number,
        file: m.checkpoint!,
        moduleSlug: m.slug,
        moduleTitle: m.title,
        available: exists(contentPath(course, "checkpoints", m.checkpoint + ".json")),
      }));

    const modules: ModuleEntry[] = json.modules.map((m) => ({
      slug: m.slug,
      number: m.number,
      title: m.title,
      summary: m.summary,
      lessons: m.lessons.map((s) => bySlug.get(s)).filter((l): l is LessonEntry => Boolean(l)),
      checkpoint: checkpoints.find((c) => c.moduleSlug === m.slug),
    }));

    return {
      json,
      modules,
      lessons: modules.flatMap((m) => m.lessons),
      caseStudies: items("case-studies", json.caseStudies),
      labs: items("labs", json.labs),
      projects: items("projects", json.projects),
      checkpoints,
      hasGlossary: exists(contentPath(course, "glossary.json")),
    };
  });
}

// ---------------------------------------------------------------------------
// Documents
// ---------------------------------------------------------------------------

export interface DocPage {
  course: string;
  kind: DocKind;
  slug: string;
  title: string;
  summary: string;
  status: Status;
  data: Record<string, unknown>;
  sources: Source[];
  rendered: RenderedMarkdown;
  repoPath: string;
}

/** GitHub URL of a file in the course folder on the main branch. */
export function githubBlob(...parts: string[]): string {
  return `${SITE.repo}/blob/${SITE.branch}/courses/${parts.join("/")}`;
}

export function getDoc(course: string, kind: DocKind, slug: string): DocPage | null {
  return cached(`doc:${course}:${kind}:${slug}`, () => {
    const file = docFile(course, kind, slug);
    const source = readText(file);
    if (source === null) return null;
    const codeBase = kind === "labs" ? githubBlob(course, kind, slug) + "/" : undefined;
    const rendered = renderMarkdown(source, { course, kind, codeBase, file: path.relative(contentPath(".."), file) });
    const data = rendered.data;
    const outline = getOutline(course);
    const listed =
      kind === "lessons"
        ? outline.lessons.find((l) => l.slug === slug)
        : [...outline.caseStudies, ...outline.labs, ...outline.projects].find(
            (i) => i.kind === kind && i.slug === slug,
          );
    return {
      course,
      kind,
      slug,
      title: String(data.title ?? listed?.title ?? slug),
      summary: String(data.summary ?? listed?.summary ?? ""),
      status: (data.status as Status) ?? listed?.status ?? "draft",
      data,
      sources: Array.isArray(data.sources) ? (data.sources as Source[]) : [],
      rendered,
      repoPath: path.relative(contentPath(".."), file),
    };
  });
}

export function getQuiz(course: string, slug: string): Quiz | null {
  const quiz = readJson<Quiz>(contentPath(course, "lessons", slug, "quiz.json"));
  return quiz && Array.isArray(quiz.questions) ? quiz : null;
}

export function getDeck(course: string, kind: "lessons" | "case-studies", slug: string): Deck | null {
  return cached(`deck:${course}:${kind}:${slug}`, () => {
    const file = contentPath(course, kind, slug, "slides.md");
    const text = readText(file);
    return text === null ? null : parseDeck(text, slug, path.relative(contentPath(".."), file));
  });
}

export interface DeckRef {
  course: string;
  kind: "lessons" | "case-studies";
  slug: string;
  title: string;
}

/** Every deck that exists on disk, for static params and the .pptx export. */
export function listDecks(course: string): DeckRef[] {
  const outline = getOutline(course);
  return [
    ...outline.lessons
      .filter((l) => l.hasSlides)
      .map((l) => ({ course, kind: "lessons" as const, slug: l.slug, title: l.title })),
    ...outline.caseStudies
      .filter((c) => c.hasSlides)
      .map((c) => ({ course, kind: "case-studies" as const, slug: c.slug, title: c.title })),
  ];
}

export function getLabFiles(course: string, slug: string): { name: string; url: string }[] {
  return listFiles(contentPath(course, "labs", slug))
    .filter((name) => name !== "README.md" && !name.startsWith("."))
    .map((name) => ({ name, url: githubBlob(course, "labs", slug, name) }));
}

export function getCheckpoint(course: string, n: number): (Checkpoint & { entry: CheckpointEntry }) | null {
  const entry = getOutline(course).checkpoints.find((c) => c.number === n);
  if (!entry) return null;
  const data = readJson<Checkpoint>(contentPath(course, "checkpoints", entry.file + ".json"));
  if (!data || !Array.isArray(data.questions)) return null;
  return { ...data, entry };
}

export function getGlossary(course: string): GlossaryEntry[] {
  const raw = readJson<GlossaryEntry[] | { terms: GlossaryEntry[] }>(contentPath(course, "glossary.json"));
  const list = Array.isArray(raw) ? raw : (raw?.terms ?? []);
  return list
    .filter((t) => t && t.term && t.definition)
    .sort((a, b) => a.term.localeCompare(b.term, "en", { sensitivity: "base" }));
}

export function statusLabel(status: Status): string | null {
  switch (status) {
    case "published":
      return null;
    case "review":
      return "In review";
    case "draft":
      return "Draft";
    case "planned":
      return "Planned";
    default:
      return null;
  }
}
