import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { Button } from "@astryxdesign/core/Button";
import { VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { List, ListItem } from "@astryxdesign/core/List";
import { Text } from "@astryxdesign/core/Text";
import { Card } from "@astryxdesign/core/Card";
import { AppIcon } from "./app-icon";
import { DocBody, DocHeader } from "./doc-layout";
import { Markdown } from "./markdown";
import { courseSlugs, docFile, getDoc, getLabFiles, getOutline, githubBlob } from "@/lib/content/course";
import { lastModified } from "@/lib/content/dates";
import type { DocKind } from "@/lib/content/types";
import { PLACEHOLDER, nonEmpty, paths } from "@/lib/paths";
import { absoluteUrl } from "@/lib/site";
import { JsonLd, PROVIDER, breadcrumbLd, ogImagePath, pageMetadata } from "@/lib/seo";
import { shortTitle } from "@/lib/nav";

type Kind = Exclude<DocKind, "lessons">;

const LABEL: Record<Kind, { one: string; route: (c: string, s: string) => string; type: string }> = {
  "case-studies": { one: "Case study", route: paths.caseStudy, type: "Case study" },
  labs: { one: "Lab", route: paths.lab, type: "Lab" },
  projects: { one: "Project", route: paths.project, type: "Project" },
};

/** Short label for a lab file, by extension. */
function fileKind(name: string): string | undefined {
  if (/\.py$/.test(name)) return "Python";
  if (/\.(sh|bash)$/.test(name)) return "Bash script";
  if (/\.sql$/.test(name)) return "SQL";
  if (/\.(ya?ml)$/.test(name)) return "YAML";
  if (/^Dockerfile/.test(name)) return "Dockerfile";
  return undefined;
}

function labFilesNote(names: string[]): string {
  const py = names.some((n) => n.endsWith(".py"));
  const sh = names.some((n) => /\.(sh|bash)$/.test(n));
  const what = [py && "Python 3.10+ (standard library only)", sh && "Bash scripts"].filter(Boolean).join(" and ");
  return `${what || "Lab files"}. View or download each file on GitHub.`;
}

function items(course: string, kind: Kind) {
  const o = getOutline(course);
  return kind === "case-studies" ? o.caseStudies : kind === "labs" ? o.labs : o.projects;
}

export function docStaticParams(kind: Kind) {
  const list = courseSlugs().flatMap((course) =>
    items(course, kind)
      .filter((i) => i.available)
      .map((i) => ({ course, slug: i.slug })),
  );
  return nonEmpty(list, { course: courseSlugs()[0] ?? "system-design", slug: PLACEHOLDER });
}

export function docMetadata(kind: Kind, course: string, slug: string): Metadata {
  const doc = getDoc(course, kind, slug);
  if (!doc) return { title: "Not found", robots: { index: false } };
  const short = shortTitle(getOutline(course).json.title);
  return pageMetadata({
    title: `${doc.title} (${short} ${LABEL[kind].one.toLowerCase()})`,
    description: doc.summary || `${LABEL[kind].one} from ${short}: ${doc.title}`,
    path: LABEL[kind].route(course, slug),
    type: "article",
    course,
    imageAlt: short,
    modifiedTime: lastModified(docFile(course, kind, slug)),
    section: short,
  });
}

export function DocPageView({ kind, course, slug }: { kind: Kind; course: string; slug: string }) {
  const doc = getDoc(course, kind, slug);
  const o = getOutline(course);
  const entry = items(course, kind).find((i) => i.slug === slug);
  if (!doc || !entry) notFound();
  const label = LABEL[kind];
  const after = o.lessons.find((l) => l.slug === entry.afterLessonSlug);
  const minutes = doc.data.estimatedMinutes ? `${doc.data.estimatedMinutes} min` : null;
  const hours = doc.data.estimatedHours ? `${doc.data.estimatedHours} h` : null;
  const level = String(doc.data.level ?? entry.level ?? "");
  const files = kind === "labs" ? getLabFiles(course, slug) : [];
  const route = label.route(course, slug);

  return (
    <VStack gap={8} maxWidth={1200} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
      <JsonLd
        data={[
          {
            "@type": ["Article", "LearningResource"],
            headline: doc.title,
            name: doc.title,
            description: doc.summary,
            url: absoluteUrl(route),
            mainEntityOfPage: absoluteUrl(route),
            image: absoluteUrl(ogImagePath(course)),
            dateModified: lastModified(docFile(course, kind, slug)),
            author: PROVIDER,
            publisher: PROVIDER,
            learningResourceType: label.type,
            educationalLevel: level || o.json.level,
            inLanguage: "en",
            isAccessibleForFree: true,
            provider: PROVIDER,
            isPartOf: { "@type": "Course", name: o.json.title, url: absoluteUrl(paths.course(course)) },
          },
          breadcrumbLd([
            { name: "Courses", path: "/" },
            { name: shortTitle(o.json.title), path: paths.course(course) },
            { name: doc.title, path: route },
          ]),
        ]}
      />
      <DocHeader
        crumbs={[
          { label: "Courses", href: "/" },
          { label: shortTitle(o.json.title), href: paths.course(course) },
          { label: label.one + "s", href: paths.course(course) + "#" + kind },
          { label: doc.title },
        ]}
        kicker={`${label.one} ${entry.number}${level ? " · " + level : ""}`}
        title={doc.title}
        summary={doc.summary}
        meta={[minutes, hours, after ? `Best after lesson ${after.number}` : null].filter((x): x is string => Boolean(x))}
        status={doc.status}
        actions={
          <>
            {kind === "case-studies" && entry.hasSlides && (
              <>
                <Button label="Present slides" variant="primary" icon={<AppIcon name="Presentation" size="sm" />} href={paths.caseSlides(course, slug)} />
                <Button label="Download .pptx" variant="secondary" icon={<AppIcon name="Download" size="sm" />} href={paths.pptx(course, slug)} />
              </>
            )}
            {kind === "labs" && (
              <Button
                label="Open on GitHub"
                variant="secondary"
                icon={<AppIcon name="Github" size="sm" />}
                href={githubBlob(course, "labs", slug).replace("/blob/", "/tree/")}
                target="_blank"
                rel="noopener noreferrer"
              />
            )}
            {after?.available && (
              <Button label={`Lesson ${after.number}: ${after.title}`} variant="ghost" icon={<AppIcon name="BookOpen" size="sm" />} href={paths.lesson(course, after.slug)} />
            )}
          </>
        }
      />
      <DocBody toc={doc.rendered.toc}>
        {files.length > 0 && (
          <Card padding={5}>
            <VStack gap={3}>
              <Heading level={2} id="code-files">
                Code files
              </Heading>
              <Text color="secondary">{labFilesNote(files.map((f) => f.name))}</Text>
              <List hasDividers density="compact">
                {files.map((f) => (
                  <ListItem
                    key={f.name}
                    label={f.name}
                    href={f.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    description={fileKind(f.name)}
                    startContent={<AppIcon name={/\.(sh|bash)$/.test(f.name) ? "Terminal" : "Code2"} size="sm" color="secondary" />}
                    endContent={<AppIcon name="ExternalLink" size="sm" color="secondary" />}
                  />
                ))}
              </List>
            </VStack>
          </Card>
        )}
        <article className="ss-prose ss-article">
          <Markdown tree={doc.rendered.tree} />
        </article>
      </DocBody>
    </VStack>
  );
}
