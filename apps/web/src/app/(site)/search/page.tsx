import type { Metadata } from "next";
import { Suspense } from "react";
import { VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { SearchClient } from "@/components/search-client";
import { pageMetadata } from "@/lib/seo";

export const metadata: Metadata = pageMetadata({
  title: "Search",
  description: "Search every lesson, case study, lab, project and glossary term in StackShade Courses.",
  path: "/search/",
});

export default function SearchPage() {
  return (
    <VStack gap={6} maxWidth={880} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
      <VStack gap={2}>
        <Heading level={1} type="display-2">
          Search
        </Heading>
        <Text color="secondary">Full-text search across every course: lessons, case studies, labs, projects and glossaries. Filter by course; it runs in your browser.</Text>
      </VStack>
      <Suspense>
        <SearchClient />
      </Suspense>
    </VStack>
  );
}
