"use client";

import { useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";
import { Button } from "@astryxdesign/core/Button";
import { Card } from "@astryxdesign/core/Card";
import { RadioList, RadioListItem } from "@astryxdesign/core/RadioList";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import type { QuizQuestion } from "@/lib/content/types";

/** Client-side knowledge check: pick, check, read the explanation. */
export function Quiz({ questions, title = "Knowledge check", id = "quiz" }: { questions: QuizQuestion[]; title?: string; id?: string }) {
  const [picked, setPicked] = useState<Record<string, string>>({});
  const [checked, setChecked] = useState<Record<string, boolean>>({});
  const answered = questions.filter((q) => checked[q.id]);
  const correct = answered.filter((q) => Number(picked[q.id]) === q.answer).length;

  return (
    <VStack gap={5} as="section" aria-labelledby={id}>
      <HStack gap={3} justify="between" vAlign="center" wrap="wrap">
        <Heading level={2} id={id}>
          {title}
        </Heading>
        <Text type="supporting" color="secondary" hasTabularNumbers>
          {answered.length > 0 ? `${correct} / ${answered.length} correct · ` : ""}
          {questions.length} questions
        </Text>
      </HStack>
      {questions.map((q, i) => {
        const isChecked = Boolean(checked[q.id]);
        const isRight = Number(picked[q.id]) === q.answer;
        return (
          <Card key={q.id} padding={5}>
            <VStack gap={4}>
              <RadioList
                label={`${i + 1}. ${q.prompt}`}
                value={picked[q.id] ?? ""}
                onChange={(v) => {
                  setPicked((p) => ({ ...p, [q.id]: v }));
                  setChecked((c) => ({ ...c, [q.id]: false }));
                }}
                status={isChecked ? { type: isRight ? "success" : "error", message: isRight ? "Correct" : "Not quite" } : undefined}>
                {q.options.map((opt, j) => (
                  <RadioListItem key={j} value={String(j)} label={opt} />
                ))}
              </RadioList>
              <HStack gap={2}>
                <Button
                  label="Check answer"
                  variant="secondary"
                  size="sm"
                  isDisabled={picked[q.id] === undefined || isChecked}
                  onClick={() => setChecked((c) => ({ ...c, [q.id]: true }))}
                />
                {isChecked && !isRight && (
                  <Button
                    label="Show correct answer"
                    variant="ghost"
                    size="sm"
                    onClick={() => setPicked((p) => ({ ...p, [q.id]: String(q.answer) }))}
                  />
                )}
              </HStack>
              {isChecked && (
                <Banner
                  status={isRight ? "success" : "warning"}
                  title={isRight ? "Correct" : `The answer is: ${q.options[q.answer]}`}
                  description={q.explanation}
                />
              )}
            </VStack>
          </Card>
        );
      })}
    </VStack>
  );
}
