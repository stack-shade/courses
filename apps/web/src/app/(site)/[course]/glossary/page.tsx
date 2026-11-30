import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { VStack } from "@astryxdesign/core/Stack";
import { DocHeader } from "@/components/doc-layout";
import { GlossaryList } from "@/components/glossary-list";
import { courseSlugs, getGlossary, getOutline } from "@/lib/content/course";
import { paths } from "@/lib/paths";
import { JsonLd, pageMetadata } from "@/lib/seo";
import { absoluteUrl } from "@/lib/site";
import { shortTitle } from "@/lib/nav";

type Params = { course: string };

export function generateStaticParams(): Params[] {
  return courseSlugs().map((course) => ({ course }));
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { course } = await params;
  const o = getOutline(course);
  return pageMetadata({
    title: `${shortTitle(o.json.title)} glossary`,
    description: `Plain-English definitions of the terms used in ${o.json.title}, with links to the lesson that explains each one.`,
    path: paths.glossary(course),
  });
}

export default async function GlossaryPage({ params }: { params: Promise<Params> }) {
  const { course } = await params;
  if (!courseSlugs().includes(course)) notFound();
  const o = getOutline(course);
  const terms = getGlossary(course);
  const lessons = Object.fromEntries(
    o.lessons.filter((l) => l.available).map((l) => [l.slug, { title: `Lesson ${l.number}: ${l.title}`, href: paths.lesson(course, l.slug) }]),
  );
  return (
    <VStack gap={8} maxWidth={880} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
      <JsonLd
        data={{
          "@type": "DefinedTermSet",
          name: `${o.json.title} glossary`,
          url: absoluteUrl(paths.glossary(course)),
          hasDefinedTerm: terms.map((t) => ({ "@type": "DefinedTerm", name: t.term, description: t.definition })),
        }}
      />
      <DocHeader
        crumbs={[
          { label: "Courses", href: "/" },
          { label: shortTitle(o.json.title), href: paths.course(course) },
          { label: "Glossary" },
        ]}
        title="Glossary"
        summary={`${terms.length} terms used across the course, in plain English.`}
      />
      <GlossaryList terms={terms} lessons={lessons} />
    </VStack>
  );
}
