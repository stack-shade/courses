import { HStack, VStack, StackItem } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { AppIcon, type AppIconName } from "./app-icon";

/** A short list whose items wrap (ListItem labels truncate to one line). */
export function CheckList({ items, icon = "CheckCircle2", color = "secondary" }: { items: string[]; icon?: AppIconName; color?: "secondary" | "success" }) {
  return (
    <VStack gap={2} as="ul">
      {items.map((x) => (
        <HStack key={x} gap={2} vAlign="start" as="li">
          <AppIcon name={icon} size="sm" color={color} className="mt-1 shrink-0" />
          <StackItem size="fill">
            <Text color="secondary" display="block" textWrap="pretty">
              {x}
            </Text>
          </StackItem>
        </HStack>
      ))}
    </VStack>
  );
}
