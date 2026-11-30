import { getCatalog, courseSlugs, getOutline } from "./content/course";
import { paths } from "./paths";

/** Short nav labels: "System Design: From First Principles…" → "System Design". */
export function shortTitle(title: string) {
  return title.split(":")[0].trim();
}

export function courseNav() {
  const available = new Set(courseSlugs());
  return getCatalog()
    .courses.filter((c) => available.has(c.slug))
    .map((c) => ({ label: shortTitle(c.title), href: paths.course(c.slug), hasGlossary: getOutline(c.slug).hasGlossary }));
}
