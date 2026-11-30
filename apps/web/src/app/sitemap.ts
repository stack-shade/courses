import type { MetadataRoute } from "next";
import { courseSlugs, getOutline } from "@/lib/content/course";
import { paths } from "@/lib/paths";
import { absoluteUrl } from "@/lib/site";

export const dynamic = "force-static";

export default function sitemap(): MetadataRoute.Sitemap {
  const urls: { path: string; priority: number }[] = [
    { path: "/", priority: 1 },
    { path: paths.search(), priority: 0.3 },
  ];
  for (const course of courseSlugs()) {
    const o = getOutline(course);
    urls.push({ path: paths.course(course), priority: 0.9 });
    if (o.hasGlossary) urls.push({ path: paths.glossary(course), priority: 0.5 });
    for (const l of o.lessons.filter((x) => x.available)) {
      urls.push({ path: paths.lesson(course, l.slug), priority: 0.8 });
      if (l.hasSlides) urls.push({ path: paths.lessonSlides(course, l.slug), priority: 0.4 });
    }
    for (const c of o.caseStudies.filter((x) => x.available)) {
      urls.push({ path: paths.caseStudy(course, c.slug), priority: 0.7 });
      if (c.hasSlides) urls.push({ path: paths.caseSlides(course, c.slug), priority: 0.4 });
    }
    for (const l of o.labs.filter((x) => x.available)) urls.push({ path: paths.lab(course, l.slug), priority: 0.6 });
    for (const p of o.projects.filter((x) => x.available)) urls.push({ path: paths.project(course, p.slug), priority: 0.6 });
    for (const cp of o.checkpoints.filter((x) => x.available)) urls.push({ path: paths.checkpoint(course, cp.number), priority: 0.5 });
  }
  return urls.map((u) => ({ url: absoluteUrl(u.path), priority: u.priority, changeFrequency: "weekly" }));
}
