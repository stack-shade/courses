import { courseSlugs, getCatalog, getOutline } from "@/lib/content/course";
import { paths } from "@/lib/paths";
import { SITE, absoluteUrl } from "@/lib/site";

export const dynamic = "force-static";

/** llms.txt (https://llmstxt.org): a Markdown map of the courses for language models. */
export function GET() {
  const lines: string[] = [
    "# StackShade Courses",
    "",
    `> ${SITE.description} Companion to the StackShade YouTube channel (${SITE.youtube}). Source: ${SITE.repo}.`,
    "",
    "Content status: lessons marked \"review\" or \"draft\" are new and not yet human-reviewed.",
    "",
  ];
  const catalog = getCatalog();
  lines.push("## Courses", "");
  for (const course of courseSlugs()) {
    const o = getOutline(course);
    const ready = o.lessons.filter((l) => l.available).length;
    lines.push(`- [${o.json.title}](${absoluteUrl(paths.course(course))}): ${o.json.tagline} ${ready} of ${o.lessons.length} lessons published.`);
  }
  lines.push(`- [Search](${absoluteUrl(paths.search())}) across every course`, `- [Sitemap](${absoluteUrl("/sitemap.xml")})`, "");
  for (const course of courseSlugs()) {
    const o = getOutline(course);
    const entry = catalog.courses.find((c) => c.slug === course);
    lines.push(`## ${o.json.title}`, "", `${o.json.tagline} ${o.json.description} Level: ${entry?.level ?? o.json.level}.`, "");
    lines.push(`- [Course overview](${absoluteUrl(paths.course(course))}): outcomes, audience and the full curriculum`);
    if (o.hasGlossary) lines.push(`- [Glossary](${absoluteUrl(paths.glossary(course))})`);
    lines.push("");
    for (const m of o.modules) {
      lines.push(`### Module ${m.number}: ${m.title}`, "", m.summary, "");
      for (const l of m.lessons) {
        if (l.available) lines.push(`- [Lesson ${l.number}: ${l.title}](${absoluteUrl(paths.lesson(course, l.slug))}): ${l.summary}`);
        else lines.push(`- Lesson ${l.number}: ${l.title} (coming soon)`);
      }
      if (m.checkpoint?.available) lines.push(`- [Checkpoint ${m.number}](${absoluteUrl(paths.checkpoint(course, m.number))})`);
      lines.push("");
    }
    const section = (title: string, list: { title: string; slug: string; available: boolean }[], route: (c: string, s: string) => string) => {
      if (!list.length) return;
      lines.push(`### ${title}`, "");
      for (const i of list) lines.push(i.available ? `- [${i.title}](${absoluteUrl(route(course, i.slug))})` : `- ${i.title} (coming soon)`);
      lines.push("");
    };
    section("Case studies", o.caseStudies, paths.caseStudy);
    section("Labs", o.labs, paths.lab);
    section("Projects", o.projects, paths.project);
  }
  return new Response(lines.join("\n"), { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
