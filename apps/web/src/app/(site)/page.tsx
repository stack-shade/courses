import type { Metadata } from "next";
import { Section } from "@astryxdesign/core/Section";
import { ClickableCard } from "@astryxdesign/core/ClickableCard";
import { Card } from "@astryxdesign/core/Card";
import { Button } from "@astryxdesign/core/Button";
import { Grid } from "@astryxdesign/core/Grid";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";
import { AppIcon } from "@/components/app-icon";
import { PageColumn } from "@/components/site-shell";
import { courseSlugs, getCatalog, getOutline } from "@/lib/content/course";
import { paths } from "@/lib/paths";
import { SITE, absoluteUrl } from "@/lib/site";
import { JsonLd, PROVIDER, ogImagePath, pageMetadata } from "@/lib/seo";
import { shortTitle } from "@/lib/nav";

export const metadata: Metadata = pageMetadata({
  title: "StackShade Courses — structured engineering courses",
  description: SITE.description,
  path: "/",
});

function courseStats(slug: string) {
  const o = getOutline(slug);
  const ready = o.lessons.filter((l) => l.available).length;
  return [
    `${o.lessons.length} lessons${ready < o.lessons.length ? ` (${ready} ready)` : ""}`,
    o.caseStudies.length ? `${o.caseStudies.length} case studies` : "",
    o.labs.length ? `${o.labs.length} labs` : "",
    o.projects.length ? `${o.projects.length} projects` : "",
    `~${o.json.estimatedHours} h`,
  ].filter(Boolean);
}

export default function Home() {
  const catalog = getCatalog();
  const available = new Set(courseSlugs());
  const courses = catalog.courses;

  return (
    <VStack gap={0}>
      <JsonLd
        data={[
          { "@type": "WebSite", name: SITE.name, url: absoluteUrl("/"), description: SITE.description, inLanguage: "en", publisher: PROVIDER },
          {
            "@type": "ItemList",
            name: "StackShade courses",
            itemListElement: courses
              .filter((c) => available.has(c.slug))
              .map((c, i) => ({
                "@type": "ListItem",
                position: i + 1,
                url: absoluteUrl(paths.course(c.slug)),
                item: {
                  "@type": "Course",
                  name: c.title,
                  description: c.description,
                  url: absoluteUrl(paths.course(c.slug)),
                  image: absoluteUrl(ogImagePath(c.slug)),
                  provider: PROVIDER,
                  isAccessibleForFree: true,
                  offers: { "@type": "Offer", price: 0, priceCurrency: "USD", category: "Free" },
                },
              })),
          },
        ]}
      />
      <Section variant="muted" dividers={["bottom"]} padding={0}>
        <VStack gap={6} maxWidth={880} paddingInline={6} paddingBlock={10} hAlign="center" className="mx-auto w-full">
          <Text type="label" color="secondary">
            Free courses from the StackShade channel
          </Text>
          <Heading level={1} type="display-1" textWrap="balance" justify="center">
            Learn engineering one structured course at a time.
          </Heading>
          <Text type="large" color="secondary" display="block" justify="center" textWrap="pretty">
            Free courses on{" "}
            {courses
              .filter((c) => available.has(c.slug))
              .map((c) => shortTitle(c.title))
              .join(" · ")}
            . Each is a path of lessons with animated diagrams, slide decks, quizzes, labs you run yourself and
            checkpoints. Read at your own pace; your progress stays in your browser.
          </Text>
          <HStack gap={3} wrap="wrap" justify="center">
            <Button label="Browse the courses" variant="primary" size="lg" icon={<AppIcon name="BookOpen" size="sm" />} href="/#courses" />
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
        </VStack>
      </Section>

      <PageColumn>
        <VStack gap={5} as="section" aria-labelledby="courses">
          <VStack gap={1}>
            <Heading level={2} id="courses">
              Course catalogue
            </Heading>
            <Text color="secondary">Beginner-to-advanced paths. New courses are added as they are recorded.</Text>
          </VStack>
          <Grid columns={{ minWidth: 320, max: 2 }} gap={4}>
            {courses.map((c) => {
              const isReady = available.has(c.slug);
              const body = (
                <VStack gap={3}>
                  <HStack gap={2} wrap="wrap">
                    <Token size="sm" label={c.category} />
                    <Token size="sm" label={c.level} />
                    {c.status !== "published" && <Token size="sm" label={isReady ? "In progress" : "Coming soon"} color="yellow" />}
                  </HStack>
                  <Heading level={3} textWrap="pretty">
                    {c.title}
                  </Heading>
                  <Text color="secondary">{c.description}</Text>
                  {isReady && (
                    <Text type="supporting" color="secondary">
                      {courseStats(c.slug).join(" · ")}
                    </Text>
                  )}
                  <HStack gap={1} wrap="wrap">
                    {c.topics.map((t) => (
                      <Token key={t} size="sm" label={t} color="gray" />
                    ))}
                  </HStack>
                </VStack>
              );
              return isReady ? (
                <ClickableCard key={c.slug} label={c.title} href={paths.course(c.slug)} padding={6}>
                  {body}
                </ClickableCard>
              ) : (
                <Card key={c.slug} padding={6}>
                  {body}
                </Card>
              );
            })}
          </Grid>
        </VStack>

        <VStack gap={5} as="section" aria-labelledby="how-it-works">
        <Heading level={2} id="how-it-works">
          How the courses work
        </Heading>
        <Grid columns={{ minWidth: 240, max: 3 }} gap={6}>
          {[
            { icon: "BookOpen" as const, title: "Read", text: "Long-form lessons with worked numbers, diagrams and the trade-offs that matter." },
            { icon: "Presentation" as const, title: "Watch or present", text: "Every lesson has a slide deck. Present it in the browser or download the .pptx." },
            { icon: "FlaskConical" as const, title: "Practise", text: "Quizzes, hands-on labs in Python or the shell, case studies and module checkpoints." },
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
