import type { Metadata } from "next";
import { Section } from "@astryxdesign/core/Section";
import { Button } from "@astryxdesign/core/Button";
import { Grid } from "@astryxdesign/core/Grid";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { AppIcon } from "@/components/app-icon";
import { CourseCatalog, type CourseListing } from "@/components/course-catalog";
import { PageColumn } from "@/components/site-shell";
import { courseSlugs, getCatalog, getOutline } from "@/lib/content/course";
import { paths } from "@/lib/paths";
import { SITE, absoluteUrl } from "@/lib/site";
import { JsonLd, PROVIDER, ogImagePath, pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "StackShade Courses — free software engineering learning paths",
  description: "Free, structured courses for computer science and software engineering. Learn with clear explanations, visual diagrams and practical exercises.",
  path: "/",
});

function courseStats(slug: string) {
  const outline = getOutline(slug);
  const ready = outline.lessons.filter((lesson) => lesson.available).length;
  return [
    outline.modules.length + " modules",
    outline.lessons.length + " lessons" + (ready < outline.lessons.length ? " (" + ready + " ready)" : ""),
    outline.caseStudies.length ? outline.caseStudies.length + " case studies" : "",
    outline.labs.length ? outline.labs.length + " labs" : "",
    outline.projects.length ? outline.projects.length + " projects" : "",
  ].filter(Boolean);
}

export default function Home() {
  const catalog = getCatalog();
  const available = new Set(courseSlugs());
  const courses: CourseListing[] = catalog.courses.map((course) => {
    const isReady = available.has(course.slug);
    return {
      ...course,
      format: course.format ?? "full-course",
      badges: course.badges ?? [],
      isReady,
      href: isReady ? paths.course(course.slug) : "",
      meta: isReady ? courseStats(course.slug) : [],
    };
  });

  const availableCourses = catalog.courses.filter((course) => available.has(course.slug));

  return (
    <VStack gap={0}>
      <JsonLd
        data={[
          {
            "@type": "WebSite",
            name: SITE.name,
            url: absoluteUrl("/"),
            description: SITE.description,
            inLanguage: "en",
            publisher: PROVIDER,
          },
          {
            "@type": "ItemList",
            name: "StackShade courses",
            itemListElement: availableCourses.map((course, index) => ({
              "@type": "ListItem",
              position: index + 1,
              url: absoluteUrl(paths.course(course.slug)),
              item: {
                "@type": "Course",
                name: course.title,
                description: course.description,
                url: absoluteUrl(paths.course(course.slug)),
                image: absoluteUrl(ogImagePath(course.slug)),
                provider: PROVIDER,
                isAccessibleForFree: true,
                offers: { "@type": "Offer", price: 0, priceCurrency: "USD", category: "Free" },
              },
            })),
          },
        ]}
      />

      <Section variant="muted" dividers={["bottom"]} padding={0}>
        <VStack gap={5} maxWidth={900} paddingInline={6} paddingBlock={12} hAlign="center" className="mx-auto w-full">
          <Text type="label" color="secondary">Free learning paths from StackShade</Text>
          <Heading level={1} type="display-1" textWrap="balance" justify="center">
            Understand the fundamentals. Build like an engineer.
          </Heading>
          <Text type="large" color="secondary" display="block" justify="center" textWrap="pretty">
            Practical computer science and software engineering courses, with clear explanations, visual learning and hands-on work.
          </Text>
          <HStack gap={3} wrap="wrap" justify="center">
            <Button label="Explore learning paths" variant="primary" size="lg" icon={<AppIcon name="BookOpen" size="sm" />} href="#courses" />
            <Button
              label="Watch on YouTube"
              variant="secondary"
              size="lg"
              icon={<AppIcon name="Youtube" size="sm" />}
              href={SITE.youtube}
              target="_blank"
              rel="noopener noreferrer"
            />
          </HStack>
          <Text type="supporting" color="secondary" justify="center">
            {availableCourses.length} learning paths available now · {catalog.courses.length - availableCourses.length} more on the roadmap
          </Text>
        </VStack>
      </Section>

      <PageColumn>
        <VStack gap={5} as="section" aria-labelledby="courses">
          <VStack gap={1}>
            <Heading level={2} id="courses">Explore the catalogue</Heading>
            <Text color="secondary">Search by topic, choose a format or filter by production tag. Existing courses are linked; planned topics are clearly marked.</Text>
          </VStack>
          <CourseCatalog courses={courses} />
        </VStack>

        <VStack gap={5} as="section" aria-labelledby="how-it-works">
          <VStack gap={1}>
            <Heading level={2} id="how-it-works">Learn by understanding, not memorising</Heading>
            <Text color="secondary">A repeatable path from first principles to practical engineering.</Text>
          </VStack>
          <Grid columns={{ minWidth: 240, max: 3 }} gap={6}>
            {[
              { icon: "BookOpen" as const, title: "Understand", text: "Read focused lessons that explain the problem, the mental model and the trade-offs." },
              { icon: "Presentation" as const, title: "Visualise", text: "Use diagrams and slide decks to see how systems and algorithms behave." },
              { icon: "FlaskConical" as const, title: "Practise", text: "Test your understanding with quizzes, hands-on labs and realistic case studies." },
            ].map((item) => (
              <VStack key={item.title} gap={2}>
                <AppIcon name={item.icon} size="md" color="secondary" />
                <Heading level={3}>{item.title}</Heading>
                <Text color="secondary">{item.text}</Text>
              </VStack>
            ))}
          </Grid>
        </VStack>
      </PageColumn>
    </VStack>
  );
}
