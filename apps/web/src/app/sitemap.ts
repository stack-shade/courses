import type { MetadataRoute } from "next";
import { courseSlugs, docFile, getOutline } from "@/lib/content/course";
import { lastModified } from "@/lib/content/dates";
import { contentPath } from "@/lib/content/fs";
import { paths } from "@/lib/paths";
import { absoluteUrl } from "@/lib/site";

export const dynamic = "force-static";

/**
 * Every real page of every course. "Coming soon" items (no file yet), the
 * empty placeholder routes and the legacy redirect pages are left out.
 * lastModified comes from git in CI, else file mtime (lib/content/dates.ts).
 */
export default function sitemap(): MetadataRoute.Sitemap {
  const urls: { path: string; priority: number; files: string[] }[] = [];
  const all: string[] = [];
  for (const course of courseSlugs()) {
    const o = getOutline(course);
    const courseFiles: string[] = [contentPath(course, "course.json")];
    const add = (path: string, priority: number, files: string[]) => {
      urls.push({ path, priority, files });
      courseFiles.push(...files);
    };
    if (o.hasGlossary) add(paths.glossary(course), 0.5, [contentPath(course, "glossary.json")]);
    for (const l of o.lessons.filter((x) => x.available)) {
      add(paths.lesson(course, l.slug), 0.8, [docFile(course, "lessons", l.slug), contentPath(course, "lessons", l.slug, "quiz.json")]);
      if (l.hasSlides) add(paths.lessonSlides(course, l.slug), 0.4, [contentPath(course, "lessons", l.slug, "slides.md")]);
    }
    for (const c of o.caseStudies.filter((x) => x.available)) {
      add(paths.caseStudy(course, c.slug), 0.7, [docFile(course, "case-studies", c.slug)]);
      if (c.hasSlides) add(paths.caseSlides(course, c.slug), 0.4, [contentPath(course, "case-studies", c.slug, "slides.md")]);
    }
    for (const l of o.labs.filter((x) => x.available)) add(paths.lab(course, l.slug), 0.6, [docFile(course, "labs", l.slug)]);
    for (const p of o.projects.filter((x) => x.available)) add(paths.project(course, p.slug), 0.6, [docFile(course, "projects", p.slug)]);
    for (const cp of o.checkpoints.filter((x) => x.available))
      add(paths.checkpoint(course, cp.number), 0.5, [contentPath(course, "checkpoints", cp.file + ".json")]);
    // The course page changes whenever anything in the course does.
    urls.push({ path: paths.course(course), priority: 0.9, files: courseFiles });
    all.push(...courseFiles);
  }
  urls.unshift({ path: "/", priority: 1, files: [contentPath("catalog.json"), ...all] }, { path: paths.search(), priority: 0.3, files: all });
  return urls.map((u) => {
    const modified = lastModified(...u.files);
    return {
      url: absoluteUrl(u.path),
      ...(modified ? { lastModified: modified } : {}),
      priority: u.priority,
      changeFrequency: "weekly" as const,
    };
  });
}
