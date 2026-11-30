import { Breadcrumbs, BreadcrumbItem } from "@astryxdesign/core/Breadcrumbs";
import { HStack, VStack, StackItem } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";
import { Banner } from "@astryxdesign/core/Banner";
import { PageOutline } from "./learning";
import type { TocItem, Status } from "@/lib/content/types";
import { statusLabel } from "@/lib/content/course";

export interface Crumb {
  label: string;
  href?: string;
}

/** Header shared by every content page: breadcrumbs, kicker, title, summary, meta and actions. */
export function DocHeader({
  crumbs,
  kicker,
  title,
  summary,
  meta,
  status,
  actions,
}: {
  crumbs: Crumb[];
  kicker?: string;
  title: string;
  summary?: string;
  meta?: string[];
  status?: Status;
  actions?: React.ReactNode;
}) {
  const label = status ? statusLabel(status) : null;
  return (
    <VStack gap={4} as="header">
      <Breadcrumbs label="Page location">
        {crumbs.map((c, i) =>
          c.href && i < crumbs.length - 1 ? (
            <BreadcrumbItem key={c.label} href={c.href}>
              {c.label}
            </BreadcrumbItem>
          ) : (
            <BreadcrumbItem key={c.label} isCurrent>
              {c.label}
            </BreadcrumbItem>
          ),
        )}
      </Breadcrumbs>
      <VStack gap={3} maxWidth={880}>
        <HStack gap={2} wrap="wrap" vAlign="center">
          {kicker && (
            <Text type="label" color="secondary">
              {kicker}
            </Text>
          )}
          {label && <Token size="sm" label={label} color="yellow" />}
        </HStack>
        <Heading level={1} type="display-2" textWrap="balance">
          {title}
        </Heading>
        {summary && (
          <Text type="large" color="secondary" display="block" textWrap="pretty">
            {summary}
          </Text>
        )}
        {meta && meta.length > 0 && (
          <Text type="supporting" color="secondary">
            {meta.join(" · ")}
          </Text>
        )}
        {actions && (
          <HStack gap={2} wrap="wrap" className="ss-no-print">
            {actions}
          </HStack>
        )}
      </VStack>
      {status && status !== "published" && (
        <Banner
          status="info"
          title={status === "review" ? "In review" : "Draft"}
          description="This material is new and still being reviewed. Spot a mistake? Open an issue on GitHub."
        />
      )}
    </VStack>
  );
}

/** Article body + optional left rail + "On this page" outline. */
export function DocBody({
  toc,
  left,
  children,
}: {
  toc?: TocItem[];
  left?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <HStack gap={10} align="start">
      {left && (
        <StackItem className="ss-no-print hidden w-72 shrink-0 lg:block">
          <VStack gap={4} className="ss-rail">
            {left}
          </VStack>
        </StackItem>
      )}
      <StackItem size="fill" className="min-w-0">
        <VStack gap={10}>{children}</VStack>
      </StackItem>
      {toc && toc.length > 0 && (
        <StackItem className="ss-no-print hidden w-60 shrink-0 xl:block">
          <VStack gap={6} className="ss-rail">
            <PageOutline items={toc} />
          </VStack>
        </StackItem>
      )}
    </HStack>
  );
}
