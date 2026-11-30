import type { Metadata } from "next";
import { VStack, HStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Button } from "@astryxdesign/core/Button";
import { SiteShell } from "@/components/site-shell";
import { AppIcon } from "@/components/app-icon";
import { courseNav } from "@/lib/nav";

export const metadata: Metadata = { title: "Page not found", robots: { index: false, follow: true } };

export default function NotFound() {
  return (
    <SiteShell courses={courseNav()}>
      <VStack gap={6} maxWidth={640} paddingInline={6} paddingBlock={10} hAlign="center" className="mx-auto w-full">
        <Text type="label" color="secondary">
          404
        </Text>
        <Heading level={1} type="display-2" justify="center">
          This page is not here
        </Heading>
        <Text color="secondary" justify="center" display="block">
          The link may be from the old course site, or the lesson may not be written yet. Lessons that are still being
          written show as “Coming soon” on the course page.
        </Text>
        <HStack gap={3} wrap="wrap" justify="center">
          <Button label="All courses" variant="primary" href="/" icon={<AppIcon name="GraduationCap" size="sm" />} />
          <Button label="Search" variant="secondary" href="/search/" icon={<AppIcon name="Search" size="sm" />} />
        </HStack>
      </VStack>
    </SiteShell>
  );
}
