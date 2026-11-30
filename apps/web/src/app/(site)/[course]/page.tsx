import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Section } from "@astryxdesign/core/Section";
import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { Grid } from "@astryxdesign/core/Grid";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";
import { List, ListItem } from "@astryxdesign/core/List";
import { Divider } from "@astryxdesign/core/Divider";
import { AppIcon } from "@/components/app-icon";
import { PageColumn } from "@/components/site-shell";
import { ItemCard } from "@/components/item-card";
import { CheckList } from "@/components/check-list";
import { DoneMark, ProgressSummary } from "@/components/learning";
import { courseSlugs, getOutline, statusLabel } from "@/lib/content/course";
import { paths } from "@/lib/paths";
import { SITE, absoluteUrl } from "@/lib/site";
import { JsonLd, PROVIDER, breadcrumbLd, ogImagePath, pageMetadata } from "@/lib/seo";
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
    title: o.json.title,
    description: `Free course: ${o.json.tagline} ${o.lessons.length} lessons with slides, quizzes and labs.`,
    path: paths.course(course),
    course,
    imageAlt: shortTitle(o.json.title),
  });
}

function SectionHeader({ title, description, id }: { title: string; description?: string; id?: string }) {
  return (
    <VStack gap={1} maxWidth={720}>
      <Heading level={2} id={id}>
        {title}
      </Heading>
      {description && <Text color="secondary">{description}</Text>}
    </VStack>
  );
}

export default async function CoursePage({ params }: { params: Promise<Params> }) {
  const { course } = await params;
  if (!courseSlugs().includes(course)) notFound();
  const o = getOutline(course);
  const j = o.json;
  const lessonNav = o.lessons.map((l) => ({
    slug: l.slug,
    number: l.number,
    title: l.title,
    available: l.available,
    href: paths.lesson(course, l.slug),
  }));
  const ready = o.lessons.filter((l) => l.available).length;
  const lessonTitle = (n?: number) => o.lessons.find((l) => l.number === n)?.title;

  return (
    <VStack gap={0}>
      <JsonLd
        data={[
          {
            "@type": "Course",
            name: j.title,
            description: j.description,
            url: absoluteUrl(paths.course(course)),
            image: absoluteUrl(ogImagePath(course)),
            provider: PROVIDER,
            publisher: PROVIDER,
            educationalLevel: j.level,
            about: j.category,
            availableLanguage: ["en"],
            inLanguage: "en",
            isAccessibleForFree: true,
            teaches: j.outcomes,
            coursePrerequisites: j.prerequisites,
            timeRequired: `PT${j.estimatedHours}H`,
            hasCourseInstance: {
              "@type": "CourseInstance",
              courseMode: "Online",
              courseWorkload: `PT${j.estimatedHours}H`,
              inLanguage: "en",
              instructor: PROVIDER,
            },
            offers: { "@type": "Offer", price: 0, priceCurrency: "USD", category: "Free" },
            syllabusSections: o.modules.map((m) => ({ "@type": "Syllabus", name: m.title, description: m.summary })),
          },
          breadcrumbLd([
            { name: "Courses", path: "/" },
            { name: shortTitle(j.title), path: paths.course(course) },
          ]),
        ]}
      />

      <Section variant="muted" dividers={["bottom"]} padding={0}>
        <VStack gap={5} maxWidth={1120} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
          <Breadcrumbs label="Course location">
            <BreadcrumbItem href="/">Courses</BreadcrumbItem>
            <BreadcrumbItem isCurrent>{shortTitle(j.title)}</BreadcrumbItem>
          </Breadcrumbs>
          <VStack gap={4} maxWidth={880}>
            <HStack gap={2} wrap="wrap">
              <Token size="sm" label={j.category} />
              <Token size="sm" label={j.level} />
              <Token size="sm" label={`About ${j.estimatedHours} hours`} />
              {j.status !== "published" && <Token size="sm" label="In progress" color="yellow" />}
            </HStack>
            <Heading level={1} type="display-1" textWrap="balance">
              {j.title}
            </Heading>
            <Text type="large" color="secondary" display="block" textWrap="pretty">
              {j.tagline} {j.description}
            </Text>
            <Text type="supporting" color="secondary">
              {[
                `${o.modules.length} modules`,
                `${o.lessons.length} lessons (${ready} ready)`,
                o.caseStudies.length ? `${o.caseStudies.length} case studies` : "",
                o.labs.length ? `${o.labs.length} labs` : "",
                o.projects.length ? `${o.projects.length} projects` : "",
                o.checkpoints.length ? `${o.checkpoints.length} checkpoints` : "",
              ]
                .filter(Boolean)
                .join(" · ")}
            </Text>
            <HStack gap={3} wrap="wrap">
              <Button label="Curriculum" variant="secondary" icon={<AppIcon name="ListChecks" size="sm" />} href="#curriculum" />
              {o.hasGlossary && <Button label="Glossary" variant="ghost" icon={<AppIcon name="BookOpen" size="sm" />} href={paths.glossary(course)} />}
              <Button label="Search" variant="ghost" icon={<AppIcon name="Search" size="sm" />} href={paths.search()} />
              <Button
                label="YouTube playlist"
                variant="ghost"
                icon={<AppIcon name="Youtube" size="sm" />}
                href={SITE.youtube}
                target="_blank"
                rel="noopener noreferrer"
              />
            </HStack>
          </VStack>
        </VStack>
      </Section>

      <PageColumn>
        <Grid columns={{ minWidth: 300, max: 3 }} gap={6}>
          <VStack gap={3}>
            <Heading level={2}>What you will learn</Heading>
            <CheckList items={j.outcomes} color="success" />
          </VStack>
          <VStack gap={5}>
            <VStack gap={3}>
              <Heading level={2}>Who it is for</Heading>
              <CheckList items={j.audience} icon="GraduationCap" />
            </VStack>
            <VStack gap={3}>
              <Heading level={3}>Prerequisites</Heading>
              <CheckList items={j.prerequisites} icon="ArrowRight" />
            </VStack>
          </VStack>
          <Card padding={6}>
            <ProgressSummary course={course} lessons={lessonNav} />
          </Card>
        </Grid>

        <VStack gap={8} as="section" aria-labelledby="curriculum">
          <SectionHeader
            id="curriculum"
            title="Curriculum"
            description="Work through the modules in order. Each lesson has an article, a slide deck, a quiz and practice questions; each module ends with a checkpoint."
          />
          {o.modules.map((m) => (
            <VStack key={m.slug} gap={4} as="section" aria-label={`Module ${m.number}`}>
              <Divider />
              <HStack gap={4} justify="between" vAlign="end" wrap="wrap">
                <VStack gap={1} maxWidth={760}>
                  <Text type="label" color="secondary">
                    Module {m.number}
                  </Text>
                  <Heading level={3} type="display-3">
                    {m.title}
                  </Heading>
                  <Text color="secondary">{m.summary}</Text>
                </VStack>
                {m.checkpoint &&
                  (m.checkpoint.available ? (
                    <Button
                      label={`Checkpoint ${m.number}`}
                      variant="secondary"
                      icon={<AppIcon name="Target" size="sm" />}
                      href={paths.checkpoint(course, m.number)}
                    />
                  ) : (
                    <Token label={`Checkpoint ${m.number} · coming soon`} color="gray" />
                  ))}
              </HStack>
              <Grid columns={{ minWidth: 260, max: 3 }} gap={4}>
                {m.lessons.map((l) => (
                  <ItemCard
                    key={l.slug}
                    kicker={`Lesson ${l.number}`}
                    title={l.title}
                    summary={l.summary}
                    meta={[`${l.estimatedMinutes} min`, ...(l.hasSlides ? ["slides"] : []), ...(l.hasQuiz ? ["quiz"] : [])]}
                    href={paths.lesson(course, l.slug)}
                    available={l.available}
                    badge={statusLabel(l.status)}
                    end={l.available ? <DoneMark course={course} slug={l.slug} /> : undefined}
                  />
                ))}
              </Grid>
            </VStack>
          ))}
        </VStack>

        {o.caseStudies.length > 0 && (
        <VStack gap={5} as="section" aria-labelledby="case-studies">
          <SectionHeader
            id="case-studies"
            title="Case studies"
            description="Full worked walkthroughs that apply the lessons to one realistic problem from start to finish."
          />
          <Grid columns={{ minWidth: 260, max: 3 }} gap={4}>
            {o.caseStudies.map((c) => (
              <ItemCard
                key={c.slug}
                kicker={`Case study ${c.number} · ${c.level ?? ""}`}
                title={c.title}
                summary={c.afterLessonNumber ? `Best after lesson ${c.afterLessonNumber}: ${lessonTitle(c.afterLessonNumber)}` : undefined}
                meta={c.hasSlides ? ["slides"] : undefined}
                href={paths.caseStudy(course, c.slug)}
                available={c.available}
                badge={statusLabel(c.status)}
              />
            ))}
          </Grid>
        </VStack>
        )}

        {(o.labs.length > 0 || o.projects.length > 0) && (
        <Grid columns={{ minWidth: 340, max: 2 }} gap={8}>
          {o.labs.length > 0 && (
          <VStack gap={4} as="section" aria-labelledby="labs">
            <SectionHeader id="labs" title="Labs" description="Small programs and scripts you run, break and explain." />
            <List hasDividers>
              {o.labs.map((l) => (
                <ListItem
                  key={l.slug}
                  label={l.title}
                  description={
                    (l.available ? "" : "Coming soon · ") + (l.afterLessonNumber ? `After lesson ${l.afterLessonNumber}` : "")
                  }
                  href={l.available ? paths.lab(course, l.slug) : undefined}
                  isDisabled={!l.available}
                  startContent={<AppIcon name="FlaskConical" size="sm" color="secondary" />}
                />
              ))}
            </List>
          </VStack>
          )}
          {o.projects.length > 0 && (
          <VStack gap={4} as="section" aria-labelledby="projects">
            <SectionHeader id="projects" title="Projects" description="Larger builds and design documents with a rubric." />
            <List hasDividers>
              {o.projects.map((p) => (
                <ListItem
                  key={p.slug}
                  label={p.title}
                  description={
                    (p.available ? "" : "Coming soon · ") +
                    [p.level, p.afterLessonNumber ? `after lesson ${p.afterLessonNumber}` : ""].filter(Boolean).join(" · ")
                  }
                  href={p.available ? paths.project(course, p.slug) : undefined}
                  isDisabled={!p.available}
                  startContent={<AppIcon name="Hammer" size="sm" color="secondary" />}
                />
              ))}
            </List>
          </VStack>
          )}
        </Grid>
        )}
      </PageColumn>
    </VStack>
  );
}
