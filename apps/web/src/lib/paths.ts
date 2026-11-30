/** Route builders. Every route ends in "/" (trailingSlash export). */
export const paths = {
  home: () => "/",
  search: () => "/search/",
  course: (c: string) => `/${c}/`,
  lesson: (c: string, s: string) => `/${c}/lessons/${s}/`,
  lessonSlides: (c: string, s: string) => `/${c}/lessons/${s}/slides/`,
  caseStudy: (c: string, s: string) => `/${c}/case-studies/${s}/`,
  caseSlides: (c: string, s: string) => `/${c}/case-studies/${s}/slides/`,
  lab: (c: string, s: string) => `/${c}/labs/${s}/`,
  project: (c: string, s: string) => `/${c}/projects/${s}/`,
  checkpoint: (c: string, n: number) => `/${c}/checkpoints/${n}/`,
  glossary: (c: string) => `/${c}/glossary/`,
  pptx: (c: string, deck: string) => `/downloads/${c}/${deck}.pptx`,
};

/**
 * `output: "export"` refuses a dynamic route whose generateStaticParams()
 * returns nothing, which happens while content is still being written. Such
 * routes emit one placeholder page that renders the 404 view.
 */
export const PLACEHOLDER = "coming-soon";

export function nonEmpty<T extends Record<string, string>>(list: T[], placeholder: T): T[] {
  return list.length > 0 ? list : [placeholder];
}
