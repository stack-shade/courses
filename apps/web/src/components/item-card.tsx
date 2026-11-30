import { ClickableCard } from "@astryxdesign/core/ClickableCard";
import { Card } from "@astryxdesign/core/Card";
import { HStack, VStack, StackItem } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Token } from "@astryxdesign/core/Token";

/** Card for a lesson, case study or project; unavailable items render as "Coming soon", unlinked. */
export function ItemCard({
  kicker,
  title,
  summary,
  meta,
  href,
  available,
  badge,
  end,
}: {
  kicker: string;
  title: string;
  summary?: string;
  meta?: string[];
  href: string;
  available: boolean;
  badge?: string | null;
  end?: React.ReactNode;
}) {
  const body = (
    <VStack gap={2}>
      <HStack gap={2} vAlign="center">
        <StackItem size="fill">
          <Text type="supporting" color="secondary">
            {kicker}
          </Text>
        </StackItem>
        {end}
        {!available ? <Token size="sm" label="Coming soon" color="gray" /> : badge ? <Token size="sm" label={badge} color="yellow" /> : null}
      </HStack>
      <Heading level={3} textWrap="pretty">
        {title}
      </Heading>
      {summary && (
        <Text color="secondary" maxLines={3}>
          {summary}
        </Text>
      )}
      {meta && meta.length > 0 && (
        <Text type="supporting" color="secondary">
          {meta.join(" · ")}
        </Text>
      )}
    </VStack>
  );
  if (!available) {
    return (
      <Card padding={5} variant="muted" aria-disabled="true">
        {body}
      </Card>
    );
  }
  return (
    <ClickableCard label={title} href={href} padding={5}>
      {body}
    </ClickableCard>
  );
}
