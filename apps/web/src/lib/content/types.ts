/** Shapes of the files described in shared/standards/content-format.md (schema v2). */

export type Status = "planned" | "draft" | "review" | "published";

export interface CatalogEntry {
  slug: string;
  title: string;
  description: string;
  level: string;
  status: string;
  category: string;
  featured?: boolean;
  path: string;
  topics: string[];
  /** Course shape used by catalogue filters. */
  format?: "full-course" | "mini-course";
  /** Approximate learner time, not production time. */
  estimatedHours?: number;
  /** Editorial discovery and production-planning labels. */
  badges?: string[];
}

export interface Catalog {
  schemaVersion: number;
  channel: { name: string; youtube: string };
  courses: CatalogEntry[];
}

export interface ModuleJson {
  slug: string;
  number: number;
  title: string;
  summary: string;
  lessons: string[];
  checkpoint?: string;
}

export interface LessonJson {
  slug: string;
  number: number;
  module: string;
  title: string;
  summary: string;
  objectives: string[];
  estimatedMinutes: number;
  status: Status;
  youtube?: string | null;
}

export interface ItemJson {
  slug: string;
  title: string;
  level?: string;
  afterLesson?: number | string;
  status: Status;
  summary?: string;
}

export interface CourseJson {
  slug: string;
  title: string;
  tagline: string;
  description: string;
  level: string;
  category: string;
  status: string;
  estimatedHours: number;
  audience: string[];
  prerequisites: string[];
  outcomes: string[];
  modules: ModuleJson[];
  lessons: LessonJson[];
  caseStudies: ItemJson[];
  labs: ItemJson[];
  projects: ItemJson[];
}

export interface Source {
  title: string;
  url: string;
}

export interface QuizQuestion {
  id: string;
  type: "single";
  prompt: string;
  options: string[];
  answer: number;
  explanation: string;
}

export interface Quiz {
  questions: QuizQuestion[];
}

export interface Checkpoint extends Quiz {
  title?: string;
  designPrompt?: { title: string; prompt: string; rubric: string[] };
}

export interface GlossaryEntry {
  term: string;
  definition: string;
  lesson?: string;
}

export interface TocItem {
  id: string;
  label: string;
  level: number;
}

/** Kinds of document with their own folder under courses/<course>/. */
export type DocKind = "lessons" | "case-studies" | "labs" | "projects";
