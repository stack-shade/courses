import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { HStack, VStack, StackItem } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { List, ListItem } from "@astryxdesign/core/List";
import { Divider } from "@astryxdesign/core/Divider";
import { Link } from "@astryxdesign/core/Link";
import { AppIcon } from "@/components/app-icon";
import { DocBody, DocHeader } from "@/components/doc-layout";
import { Markdown } from "@/components/markdown";
import { CheckList } from "@/components/check-list";
import { Quiz } from "@/components/quiz";
import { CurriculumNav, MarkComplete } from "@/components/learning";
import { courseSlugs, docFile, getDoc, getOutline, getQuiz } from "@/lib/content/course";
import { lastModified } from "@/lib/content/dates";
import { PLACEHOLDER, nonEmpty, paths } from "@/lib/paths";
import { absoluteUrl } from "@/lib/site";
import { JsonLd, PROVIDER, breadcrumbLd, ogImagePath, pageMetadata } from "@/lib/seo";
import { shortTitle } from "@/lib/nav";

type Params = { course: string; slug: string };

export function generateStaticParams(): Params[] {
  const list = courseSlugs().flatMap((course) =>
    getOutline(course)
      .lessons.filter((l) => l.available)
      .map((l) => ({ course, slug: l.slug })),
  );
  return nonEmpty(list, { course: courseSlugs()[0] ?? "system-design", slug: PLACEHOLDER });
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { course, slug } = await params;
  const doc = getDoc(course, "lessons", slug);
  if (!doc) return { title: "Not found", robots: { index: false } };
  const short = shortTitle(getOutline(course).json.title);
  return pageMetadata({
    title: `${doc.title} (${short})`,
    description: doc.summary || `Lesson: ${doc.title}`,
    path: paths.lesson(course, slug),
    type: "article",
    course,
    imageAlt: short,
    modifiedTime: lastModified(docFile(course, "lessons", slug)),
    section: short,
  });
}

export default async function LessonPage({ params }: { params: Promise<Params> }) {
  const { course, slug } = await params;
  const doc = getDoc(course, "lessons", slug);
  const o = getOutline(course);
  const lesson = o.lessons.find((l) => l.slug === slug);
  if (!doc || !lesson) notFound();

  const mod = o.modules.find((m) => m.slug === lesson.module);
  const quiz = getQuiz(course, slug);
  const index = o.lessons.indexOf(lesson);
  const prev = o.lessons.slice(0, index).reverse().find((l) => l.available);
  const next = o.lessons[index + 1];
  const objectives = (Array.isArray(doc.data.objectives) ? (doc.data.objectives as string[]) : lesson.objectives) ?? [];
  const prereqSlugs = Array.isArray(doc.data.prerequisites) ? (doc.data.prerequisites as string[]) : [];
  const prereqs = prereqSlugs.map((s) => o.lessons.find((l) => l.slug === s)).filter((l) => l !== undefined);
  const minutes = Number(doc.data.estimatedMinutes ?? lesson.estimatedMinutes);
  const related = [...o.caseStudies, ...o.labs].filter((i) => i.available && i.afterLessonSlug === slug);
  const youtube = lesson.youtube;

  const toc = [
    ...(objectives.length ? [{ id: "objectives", label: "Objectives", level: 2 }] : []),
    ...doc.rendered.toc,
    ...(quiz ? [{ id: "knowledge-check", label: "Knowledge check", level: 2 }] : []),
  ];

  const modules = o.modules.map((m) => ({
    number: m.number,
    title: m.title,
    lessons: m.lessons.map((l) => ({ slug: l.slug, number: l.number, title: l.title, available: l.available, href: paths.lesson(course, l.slug) })),
  }));

  return (
    <VStack gap={8} maxWidth={1440} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
      <JsonLd
        data={[
          {
            "@type": ["Article", "LearningResource"],
            headline: doc.title,
            name: doc.title,
            description: doc.summary,
            url: absoluteUrl(paths.lesson(course, slug)),
            mainEntityOfPage: absoluteUrl(paths.lesson(course, slug)),
            image: absoluteUrl(ogImagePath(course)),
            dateModified: lastModified(docFile(course, "lessons", slug)),
            author: PROVIDER,
            publisher: PROVIDER,
            wordCount: doc.rendered.wordCount,
            learningResourceType: "Lesson",
            educationalLevel: o.json.level,
            inLanguage: "en",
            isAccessibleForFree: true,
            timeRequired: `PT${minutes}M`,
            teaches: objectives,
            position: lesson.number,
            provider: PROVIDER,
            isPartOf: { "@type": "Course", name: o.json.title, url: absoluteUrl(paths.course(course)) },
            citation: doc.sources.map((s) => ({ "@type": "CreativeWork", name: s.title, url: s.url })),
          },
          breadcrumbLd([
            { name: "Courses", path: "/" },
            { name: shortTitle(o.json.title), path: paths.course(course) },
            { name: doc.title, path: paths.lesson(course, slug) },
          ]),
        ]}
      />
      <DocHeader
        crumbs={[
          { label: "Courses", href: "/" },
          { label: shortTitle(o.json.title), href: paths.course(course) },
          { label: `Module ${mod?.number ?? ""}`, href: paths.course(course) + "#curriculum" },
          { label: `Lesson ${lesson.number}` },
        ]}
        kicker={`Lesson ${lesson.number} · ${mod?.title ?? ""}`}
        title={doc.title}
        summary={doc.summary}
        meta={[`${minutes} min`, `${doc.rendered.wordCount.toLocaleString("en")} words`]}
        status={doc.status}
        actions={
          <>
            {lesson.hasSlides && (
              <Button label="Present slides" variant="primary" icon={<AppIcon name="Presentation" size="sm" />} href={paths.lessonSlides(course, slug)} />
            )}
            {lesson.hasSlides && (
              <Button label="Download .pptx" variant="secondary" icon={<AppIcon name="Download" size="sm" />} href={paths.pptx(course, slug)} />
            )}
            {youtube && (
              <Button label="Watch" variant="secondary" icon={<AppIcon name="Youtube" size="sm" />} href={youtube} target="_blank" rel="noopener noreferrer" />
            )}
            <MarkComplete course={course} slug={slug} />
          </>
        }
      />

      <DocBody toc={toc} left={<CurriculumNav course={course} modules={modules} current={slug} />}>
        {objectives.length > 0 && (
          <Card padding={6}>
            <VStack gap={3}>
              <Heading level={2} id="objectives">
                By the end of this lesson you can
              </Heading>
              <CheckList items={objectives} icon="Target" />
              {prereqs.length > 0 && (
                <Text type="supporting" color="secondary">
                  Builds on:{" "}
                  {prereqs.map((p, i) => (
                    <span key={p.slug}>
                      {i > 0 && ", "}
                      {p.available ? <Link href={paths.lesson(course, p.slug)}>{p.title}</Link> : p.title}
                    </span>
                  ))}
                </Text>
              )}
            </VStack>
          </Card>
        )}

        <article className="ss-prose ss-article">
          <Markdown tree={doc.rendered.tree} />
        </article>

        {quiz && quiz.questions.length > 0 && <Quiz questions={quiz.questions} id="knowledge-check" />}

        {related.length > 0 && (
          <VStack gap={3}>
            <Heading level={2}>Put it into practice</Heading>
            <List hasDividers>
              {related.map((r) => (
                <ListItem
                  key={r.kind + r.slug}
                  label={r.title}
                  description={r.kind === "labs" ? "Lab" : "Case study"}
                  href={r.kind === "labs" ? paths.lab(course, r.slug) : paths.caseStudy(course, r.slug)}
                  startContent={<AppIcon name={r.kind === "labs" ? "FlaskConical" : "FileText"} size="sm" color="secondary" />}
                />
              ))}
            </List>
          </VStack>
        )}

        <Card padding={6}>
          <VStack gap={3}>
            <HStack gap={3} vAlign="center">
              <AppIcon name="PencilRuler" size="lg" color="secondary" />
              <VStack gap={1}>
                <Heading level={2}>Turn this lesson into a visual</Heading>
                <Text color="secondary">
                  Sketch the request flow, map services and dependencies, compare architecture choices, or create an explanation you can teach back.
                </Text>
              </VStack>
            </HStack>
            <HStack>
              <Button
                label="Open Sketchflow"
                variant="primary"
                icon={<AppIcon name="ExternalLink" size="sm" />}
                href="https://sketchflow.space/"
                target="_blank"
                rel="noopener noreferrer"
              />
            </HStack>
          </VStack>
        </Card>

        <Divider />
        <VStack gap={4} className="ss-no-print">
          <MarkComplete course={course} slug={slug} nextHref={next?.available ? paths.lesson(course, next.slug) : undefined} />
          <HStack gap={3} justify="between" wrap="wrap">
            <StackItem>
              {prev ? (
                <Button label={`Previous: ${prev.title}`} variant="ghost" icon={<AppIcon name="ArrowLeft" size="sm" />} href={paths.lesson(course, prev.slug)} />
              ) : (
                <Button label="Course overview" variant="ghost" icon={<AppIcon name="ArrowLeft" size="sm" />} href={paths.course(course)} />
              )}
            </StackItem>
            <StackItem>
              {next ? (
                next.available ? (
                  <Button label={`Next: ${next.title}`} variant="secondary" endContent={<AppIcon name="ArrowRight" size="sm" />} href={paths.lesson(course, next.slug)} />
                ) : (
                  <Text type="supporting" color="secondary">
                    Next: {next.title} (coming soon)
                  </Text>
                )
              ) : mod?.checkpoint?.available ? (
                <Button label={`Checkpoint ${mod.number}`} variant="secondary" href={paths.checkpoint(course, mod.number)} />
              ) : null}
            </StackItem>
          </HStack>
        </VStack>
      </DocBody>
    </VStack>
  );
}
