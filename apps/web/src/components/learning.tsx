"use client";

import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { List, ListItem } from "@astryxdesign/core/List";
import { Outline, type OutlineItem } from "@astryxdesign/core/Outline";
import { ProgressBar } from "@astryxdesign/core/ProgressBar";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Heading } from "@astryxdesign/core/Heading";
import { Collapsible } from "@astryxdesign/core/Collapsible";
import { Check, CheckCircle2, Circle, Lock, RotateCcw } from "lucide-react";
import { useProgress } from "@/lib/progress";

export interface NavLesson {
  slug: string;
  number: number;
  title: string;
  available: boolean;
  href: string;
}

export interface NavModule {
  number: number;
  title: string;
  lessons: NavLesson[];
}

/** Left curriculum sidebar on the lesson reader, with completion ticks. */
export function CurriculumNav({ course, modules, current }: { course: string; modules: NavModule[]; current: string }) {
  const { isDone } = useProgress(course);
  return (
    <VStack gap={4} as="nav" aria-label="Course curriculum">
      {modules.map((m) => {
        const hasCurrent = m.lessons.some((l) => l.slug === current);
        return (
          <Collapsible
            key={m.number}
            defaultIsOpen={hasCurrent}
            trigger={
              <Text type="label" weight="semibold">
                {m.number}. {m.title}
              </Text>
            }>
            <List density="compact">
              {m.lessons.map((l) => (
                <ListItem
                  key={l.slug}
                  label={l.title}
                  description={l.available ? undefined : "Coming soon"}
                  href={l.available ? l.href : undefined}
                  isDisabled={!l.available}
                  isSelected={l.slug === current}
                  startContent={
                    <Icon
                      icon={!l.available ? Lock : isDone(l.slug) ? CheckCircle2 : Circle}
                      size="sm"
                      color={isDone(l.slug) ? "success" : "secondary"}
                    />
                  }
                />
              ))}
            </List>
          </Collapsible>
        );
      })}
    </VStack>
  );
}

/** "Mark complete" toggle stored in localStorage. */
export function MarkComplete({ course, slug, nextHref }: { course: string; slug: string; nextHref?: string }) {
  const { isDone, setDone } = useProgress(course);
  const done = isDone(slug);
  return (
    <HStack gap={2} wrap="wrap" vAlign="center">
      <Button
        label={done ? "Completed" : "Mark complete"}
        variant={done ? "secondary" : "primary"}
        icon={<Icon icon={done ? CheckCircle2 : Check} size="sm" />}
        onClick={() => setDone(slug, !done)}
        tooltip={done ? "Click to mark as not complete" : undefined}
      />
      {done && nextHref && <Button label="Next lesson" variant="ghost" href={nextHref} />}
    </HStack>
  );
}

/** Small completion tick for lesson rows on the course overview. */
export function DoneMark({ course, slug }: { course: string; slug: string }) {
  const { isDone } = useProgress(course);
  if (!isDone(slug)) return null;
  return <Icon icon={CheckCircle2} size="sm" color="success" aria-label="Completed" />;
}

/** Overall progress card on the course overview. */
export function ProgressSummary({ course, lessons }: { course: string; lessons: NavLesson[] }) {
  const { completed, reset } = useProgress(course);
  const available = lessons.filter((l) => l.available);
  const done = available.filter((l) => completed.includes(l.slug)).length;
  const next = available.find((l) => !completed.includes(l.slug));
  return (
    <VStack gap={3}>
      <Heading level={3}>Your progress</Heading>
      <ProgressBar
        label={`${done} of ${available.length} available lessons complete`}
        value={done}
        max={Math.max(1, available.length)}
        hasValueLabel
        formatValueLabel={(v, max) => `${Math.round((v / max) * 100)}%`}
      />
      <Text type="supporting" color="secondary">
        {done} of {available.length} available lessons complete · {lessons.length} planned. Saved in this browser only.
      </Text>
      <HStack gap={2} wrap="wrap">
        {next && <Button label={done ? "Continue: " + next.title : "Start the course"} variant="primary" href={next.href} />}
        {done > 0 && (
          <Button label="Reset" variant="ghost" icon={<Icon icon={RotateCcw} size="sm" />} onClick={reset} />
        )}
      </HStack>
    </VStack>
  );
}

/** "On this page" outline with scroll-spy. */
export function PageOutline({ items }: { items: OutlineItem[] }) {
  return <Outline items={items} label="On this page" density="compact" offset={72} />;
}
