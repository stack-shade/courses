import fs from "node:fs";
import path from "node:path";
import type { Metadata } from "next";
import { SITE, absoluteUrl } from "./site";

/** Social card for a course (public/og/<course>.png, made by prebuild), else the site card. */
export function ogImagePath(course?: string): string {
  if (course && fs.existsSync(path.join(process.cwd(), "public/og", `${course}.png`))) return `/og/${course}.png`;
  return "/og-image.png";
}

/** Meta descriptions: one line, at most ~160 characters, cut on a word. */
export function metaDescription(text: string, max = 160): string {
  const clean = text.replace(/\s+/g, " ").trim();
  if (clean.length <= max) return clean;
  const cut = clean.slice(0, max - 1);
  return cut.slice(0, Math.max(cut.lastIndexOf(" "), max - 30)).replace(/[,;:.\s]+$/, "") + "…";
}

export function pageMetadata({
  title,
  description,
  path: route,
  type = "website",
  noindex = false,
  course,
  imageAlt,
  modifiedTime,
  section,
}: {
  title: string;
  description: string;
  path: string;
  type?: "website" | "article";
  noindex?: boolean;
  /** Use this course's social card. */
  course?: string;
  imageAlt?: string;
  modifiedTime?: string;
  section?: string;
}): Metadata {
  const url = absoluteUrl(route);
  const desc = metaDescription(description);
  const image = { url: absoluteUrl(ogImagePath(course)), width: 1200, height: 630, alt: imageAlt ?? SITE.name };
  return {
    title,
    description: desc,
    alternates: { canonical: url },
    robots: noindex ? { index: false, follow: true } : undefined,
    openGraph:
      type === "article"
        ? { type, siteName: SITE.name, title, description: desc, url, locale: "en_US", images: [image], modifiedTime, section }
        : { type, siteName: SITE.name, title, description: desc, url, locale: "en_US", images: [image] },
    twitter: { card: "summary_large_image", title, description: desc, images: [image.url] },
  };
}

export const PROVIDER = {
  "@type": "Organization",
  name: "StackShade",
  url: SITE.mainSite + "/",
  sameAs: [SITE.youtube, "https://github.com/stack-shade"],
};

export function breadcrumbLd(items: { name: string; path: string }[]) {
  return {
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: item.name,
      item: absoluteUrl(item.path),
    })),
  };
}

export function JsonLd({ data }: { data: Record<string, unknown> | Record<string, unknown>[] }) {
  const graph = Array.isArray(data) ? { "@context": "https://schema.org", "@graph": data } : { "@context": "https://schema.org", ...data };
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(graph).replace(/</g, "\\u003c") }}
    />
  );
}
