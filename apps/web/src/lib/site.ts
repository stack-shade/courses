/** Site-wide constants. The site is served from https://stack-shade.github.io/courses/. */
export const SITE = {
  name: "StackShade Courses",
  origin: "https://stack-shade.github.io",
  basePath: "/courses",
  url: "https://stack-shade.github.io/courses",
  mainSite: "https://stack-shade.github.io",
  youtube: "https://www.youtube.com/@StackShade",
  repo: "https://github.com/stack-shade/courses",
  branch: "main",
  description:
    "Free, structured engineering courses from StackShade: lessons, slide decks, labs, case studies and checkpoints.",
} as const;

/** Absolute URL for a site path such as "/system-design/". */
export function absoluteUrl(path: string): string {
  return SITE.url + (path.startsWith("/") ? path : "/" + path);
}

/** Path with the GitHub Pages base path, for plain anchors and fetch(). */
export function withBase(path: string): string {
  return SITE.basePath + (path.startsWith("/") ? path : "/" + path);
}
