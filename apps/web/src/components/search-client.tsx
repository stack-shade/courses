"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import MiniSearch from "minisearch";
import { TextInput } from "@astryxdesign/core/TextInput";
import { List, ListItem } from "@astryxdesign/core/List";
import { EmptyState } from "@astryxdesign/core/EmptyState";
import { Spinner } from "@astryxdesign/core/Spinner";
import { Token } from "@astryxdesign/core/Token";
import { Selector } from "@astryxdesign/core/Selector";
import { HStack, VStack, StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Search } from "lucide-react";
import { withBase } from "@/lib/site";
import type { SearchDoc } from "@/lib/content/search";

type Hit = SearchDoc & { score: number };

function snippet(text: string, terms: string[]): string {
  const lower = text.toLowerCase();
  const at = terms.map((t) => lower.indexOf(t.toLowerCase())).filter((i) => i >= 0).sort((a, b) => a - b)[0] ?? 0;
  const start = Math.max(0, at - 80);
  return (start > 0 ? "…" : "") + text.slice(start, start + 220).trim() + (start + 220 < text.length ? "…" : "");
}

export function SearchClient() {
  const router = useRouter();
  const params = useSearchParams();
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [course, setCourse] = useState(params.get("course") ?? "all");
  const [courses, setCourses] = useState<{ value: string; label: string }[]>([]);
  const [index, setIndex] = useState<MiniSearch<SearchDoc> | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetch(withBase("/search-index.json"))
      .then((r) => r.json())
      .then((data: { docs: SearchDoc[] }) => {
        if (cancelled) return;
        const ms = new MiniSearch<SearchDoc>({
          fields: ["title", "section", "text"],
          storeFields: ["kind", "title", "section", "text", "url", "course", "courseLabel"],
          searchOptions: { boost: { title: 3, section: 2 }, prefix: true, fuzzy: 0.15, combineWith: "AND" },
        });
        ms.addAll(data.docs);
        setIndex(ms);
        const seen = new Map<string, string>();
        for (const d of data.docs) if (!seen.has(d.course)) seen.set(d.course, d.courseLabel);
        setCourses([...seen].map(([value, label]) => ({ value, label })));
      })
      .catch(() => setError(true));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      const qs = new URLSearchParams();
      if (query) qs.set("q", query);
      if (course !== "all") qs.set("course", course);
      const url = "?" + qs.toString();
      router.replace(url, { scroll: false });
    }, 300);
    return () => clearTimeout(t);
  }, [query, course, router]);

  const hits = useMemo(() => {
    if (!index || query.trim().length < 2) return [];
    const filter = course === "all" ? undefined : (r: { [key: string]: unknown }) => r.course === course;
    return index.search(query, filter ? { filter } : undefined).slice(0, 40) as unknown as (Hit & { terms: string[] })[];
  }, [index, query, course]);

  return (
    <VStack gap={4}>
      <HStack gap={2} wrap="wrap" vAlign="center">
        <StackItem size="fill" className="min-w-60">
          <TextInput
            label="Search the courses"
            isLabelHidden
            type="search"
            placeholder="Try “cache stampede”, “embeddings” or “binary search”"
            value={query}
            onChange={setQuery}
            startIcon={Search}
            hasClear
            hasAutoFocus
          />
        </StackItem>
        {courses.length > 1 && (
          <Selector
            label="Course"
            isLabelHidden
            value={course}
            onChange={(v) => setCourse(v ?? "all")}
            options={[{ value: "all", label: "All courses" }, ...courses]}
            width={220}
          />
        )}
      </HStack>
      {error ? (
        <EmptyState title="Search is unavailable" description="The search index could not be loaded. Try reloading the page." />
      ) : !index ? (
        <Spinner label="Loading search index" />
      ) : query.trim().length < 2 ? (
        <Text color="secondary">Type at least two characters.</Text>
      ) : hits.length === 0 ? (
        <EmptyState title="No results" description="Try fewer or different words." isCompact />
      ) : (
        <VStack gap={2}>
          <Text type="supporting" color="secondary">
            {hits.length} result{hits.length === 1 ? "" : "s"}
          </Text>
          <List hasDividers>
            {hits.map((h) => (
              <ListItem
                key={h.id}
                href={h.url}
                label={h.section ? `${h.title} › ${h.section}` : h.title}
                description={snippet(h.text, h.terms)}
                startContent={<Token size="sm" label={h.kind} />}
                endContent={courses.length > 1 && course === "all" ? <Token size="sm" label={h.courseLabel} color="gray" /> : undefined}
              />
            ))}
          </List>
        </VStack>
      )}
    </VStack>
  );
}
