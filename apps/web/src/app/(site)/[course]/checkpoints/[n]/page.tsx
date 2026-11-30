import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Card } from "@astryxdesign/core/Card";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Button } from "@astryxdesign/core/Button";
import { DocHeader } from "@/components/doc-layout";
import { Quiz } from "@/components/quiz";
import { CheckList } from "@/components/check-list";
import { AppIcon } from "@/components/app-icon";
import { courseSlugs, getCheckpoint, getOutline } from "@/lib/content/course";
import { nonEmpty, paths } from "@/lib/paths";
import { JsonLd, PROVIDER, breadcrumbLd, pageMetadata } from "@/lib/seo";
import { absoluteUrl } from "@/lib/site";
import { shortTitle } from "@/lib/nav";

type Params = { course: string; n: string };

export function generateStaticParams(): Params[] {
  const list = courseSlugs().flatMap((course) =>
    getOutline(course)
      .checkpoints.filter((c) => c.available)
      .map((c) => ({ course, n: String(c.number) })),
  );
  return nonEmpty(list, { course: courseSlugs()[0] ?? "system-design", n: "0" });
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { course, n } = await params;
  const cp = getCheckpoint(course, Number(n));
  if (!cp) return { title: "Not found", robots: { index: false } };
  return pageMetadata({
    title: `Checkpoint ${n}: ${cp.entry.moduleTitle} (${shortTitle(getOutline(course).json.title)})`,
    course,
    description: `Test yourself on module ${n} of ${getOutline(course).json.title}: ${cp.questions.length} questions and a design exercise with a rubric.`,
    path: paths.checkpoint(course, Number(n)),
  });
}

export default async function CheckpointPage({ params }: { params: Promise<Params> }) {
  const { course, n } = await params;
  const cp = getCheckpoint(course, Number(n));
  if (!cp) notFound();
  const o = getOutline(course);
  const mod = o.modules.find((m) => m.slug === cp.entry.moduleSlug);
  const nextModule = o.modules.find((m) => m.number === Number(n) + 1);
  const firstNext = nextModule?.lessons.find((l) => l.available);

  return (
    <VStack gap={8} maxWidth={880} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
      <JsonLd
        data={[
          {
            "@type": "Quiz",
            name: `Checkpoint ${n}: ${cp.entry.moduleTitle}`,
            url: absoluteUrl(paths.checkpoint(course, Number(n))),
            educationalLevel: o.json.level,
            provider: PROVIDER,
            isPartOf: { "@type": "Course", name: o.json.title, url: absoluteUrl(paths.course(course)) },
          },
          breadcrumbLd([
            { name: "Courses", path: "/" },
            { name: shortTitle(o.json.title), path: paths.course(course) },
            { name: `Checkpoint ${n}`, path: paths.checkpoint(course, Number(n)) },
          ]),
        ]}
      />
      <DocHeader
        crumbs={[
          { label: "Courses", href: "/" },
          { label: shortTitle(o.json.title), href: paths.course(course) },
          { label: `Checkpoint ${n}` },
        ]}
        kicker={`Checkpoint ${n} · Module ${n}`}
        title={cp.title ?? `Checkpoint ${n}: ${cp.entry.moduleTitle}`}
        summary={`${cp.questions.length} questions across the module, then a design exercise you mark against a rubric.`}
      />
      {mod && (
        <Text color="secondary">
          Covers: {mod.lessons.map((l) => `${l.number}. ${l.title}`).join(" · ")}
        </Text>
      )}
      <Quiz questions={cp.questions} title="Questions" id="questions" />
      {cp.designPrompt && (
        <Card padding={6}>
          <VStack gap={4}>
            <Text type="label" color="secondary">
              Design exercise
            </Text>
            <Heading level={2} id="design-exercise">
              {cp.designPrompt.title}
            </Heading>
            <Text display="block">{cp.designPrompt.prompt}</Text>
            <Text color="secondary" display="block">
              Spend about 30–45 minutes. Write requirements, estimates and a diagram, then check your answer against the rubric.
            </Text>
            <Heading level={3}>Rubric</Heading>
            <CheckList items={cp.designPrompt.rubric} />
          </VStack>
        </Card>
      )}
      <HStack gap={3} wrap="wrap" justify="between">
        <Button label="Course overview" variant="ghost" icon={<AppIcon name="ArrowLeft" size="sm" />} href={paths.course(course)} />
        {firstNext && (
          <Button label={`Module ${nextModule!.number}: ${firstNext.title}`} variant="secondary" endContent={<AppIcon name="ArrowRight" size="sm" />} href={paths.lesson(course, firstNext.slug)} />
        )}
      </HStack>
    </VStack>
  );
}
