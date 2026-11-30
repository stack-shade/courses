"use client";

import { useMemo, useState } from "react";
import { TextInput } from "@astryxdesign/core/TextInput";
import { List, ListItem } from "@astryxdesign/core/List";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Link } from "@astryxdesign/core/Link";
import { VStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Search } from "lucide-react";
import type { GlossaryEntry } from "@/lib/content/types";

export function GlossaryList({
  terms,
  lessons,
}: {
  terms: GlossaryEntry[];
  lessons: Record<string, { title: string; href: string }>;
}) {
  const [query, setQuery] = useState("");
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return terms;
    return terms.filter((t) => t.term.toLowerCase().includes(q) || t.definition.toLowerCase().includes(q));
  }, [query, terms]);

  if (terms.length === 0) {
    return <EmptyState title="Glossary coming soon" description="Terms are added as lessons are written." />;
  }
  return (
    <VStack gap={4}>
      <TextInput label="Filter terms" isLabelHidden placeholder="Filter terms…" value={query} onChange={setQuery} startIcon={Search} hasClear />
      <Text type="supporting" color="secondary">
        {shown.length} of {terms.length} terms
      </Text>
      {shown.length === 0 ? (
        <EmptyState title="No matching terms" description="Try a shorter word, or search the whole course." isCompact />
      ) : (
        <List hasDividers>
          {shown.map((t) => {
            const lesson = t.lesson ? lessons[t.lesson] : undefined;
            return (
              <ListItem
                key={t.term}
                id={"term-" + t.term.toLowerCase().replace(/[^a-z0-9]+/g, "-")}
                label={
                  <Text weight="semibold" as="span">
                    {t.term}
                  </Text>
                }
                description={
                  <>
                    {t.definition}
                    {lesson && (
                      <>
                        {" "}
                        <Link href={lesson.href}>{lesson.title}</Link>
                      </>
                    )}
                  </>
                }
              />
            );
          })}
        </List>
      )}
    </VStack>
  );
}
