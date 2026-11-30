import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { legacyRedirects } from "@/lib/legacy";
import { getOutline } from "@/lib/content/course";
import { absoluteUrl, withBase } from "@/lib/site";

/**
 * Static redirect pages for URLs of the previous site
 * (/courses/system-design/…): meta refresh + canonical + a script that keeps
 * the #hash, so old links and bookmarks land on the new pages.
 */
type Params = { path?: string[] };

function isAvailable(kind: string, slug: string) {
  const o = getOutline("system-design");
  if (kind === "lessons") return o.lessons.some((l) => l.slug === slug && l.available);
  if (kind === "checkpoints") return o.checkpoints.some((c) => String(c.number) === slug && c.available);
  const list = kind === "case-studies" ? o.caseStudies : kind === "labs" ? o.labs : o.projects;
  return list.some((i) => i.slug === slug && i.available);
}

function target(path: string[] = []) {
  return legacyRedirects(isAvailable).find((r) => r.from.join("/") === path.join("/"))?.to;
}

export function generateStaticParams(): Params[] {
  return legacyRedirects(isAvailable).map((r) => ({ path: r.from }));
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { path } = await params;
  const to = target(path);
  if (!to) return {};
  return { title: "Moved", alternates: { canonical: absoluteUrl(to) }, robots: { index: false, follow: true } };
}

export default async function LegacyRedirect({ params }: { params: Promise<Params> }) {
  const { path } = await params;
  const to = target(path);
  if (!to) notFound();
  const href = withBase(to);
  return (
    <main>
      <meta httpEquiv="refresh" content={`0; url=${href}`} />
      <script dangerouslySetInnerHTML={{ __html: `location.replace(${JSON.stringify(href)}+(${JSON.stringify(href.includes("#"))}?"":location.hash))` }} />
      <p>
        This page moved to <a href={href}>{absoluteUrl(to)}</a>.
      </p>
    </main>
  );
}
