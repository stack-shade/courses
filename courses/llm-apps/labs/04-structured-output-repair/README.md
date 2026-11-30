---
title: "Validate and repair structured output"
slug: "04-structured-output-repair"
number: 4
afterLesson: "07-structured-output"
summary: "Validate model output against a JSON schema subset and run a bounded repair loop against a simulated model."
estimatedMinutes: 30
status: "review"
---

## Goal

When code consumes model output, "almost JSON" is a bug. A parser that accepts anything that parses lets wrong types and missing fields flow into your database. In this lab you build the standard defence and measure each layer. You will:

- write a validator for a small subset of JSON Schema (types, required, enum, min/max, maxLength, maxItems, no extra fields);
- run 500 simulated model outputs through six pipelines, from "parse only" to "clean up, validate and repair";
- count the outputs that parse but are wrong, which is the failure no exception will tell you about;
- compare a blind retry with a retry that sends the validation errors back;
- see what a retry budget costs in extra model calls.

This lab goes with [Structured output](../../lessons/07-structured-output/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/04-structured-output-repair
python3 repair.py --help
```

The task is to turn a support message into a ticket that matches this schema (`SCHEMA` in the script):

```json
{
  "type": "object",
  "required": ["category", "priority", "summary", "order_id", "tags"],
  "additionalProperties": false,
  "properties": {
    "category": {"type": "string", "enum": ["billing", "shipping", "technical", "other"]},
    "priority": {"type": "integer", "minimum": 1, "maximum": 5},
    "summary": {"type": "string", "maxLength": 80},
    "order_id": {"type": ["string", "null"]},
    "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 4}
  }
}
```

**The simulated model.** There is no real model. For each message the script knows the correct ticket, then adds defects at fixed, illustrative rates: a markdown fence (20%), chatty prose around the JSON (12%), a trailing comma (6%), truncated output (3%), a missing field, a word instead of a number for `priority`, an invalid category such as `"refund"` or `"Shipping"`, an extra field, or an over-long summary (5 to 8% each). About two thirds of first attempts have no schema or syntax problem after cleanup. Real rates depend on the model, the prompt and whether you use your provider's structured output mode.

When it gets the error list back, the simulated model fixes each defect that an error message points at with probability `--fix-prob` (0.8). With probability `--new-defect` (0.1) it breaks something else. On a blind retry it samples again from scratch, but content mistakes repeat with probability `--sticky` (0.7), because they often come from the input itself.

```mermaid
flowchart LR
    M["Model output"] --> C["Local cleanup"]
    C --> P["Parse"]
    P -->|"parse error"| R["Repair prompt with errors"]
    P --> V["Validate"]
    V -->|"errors"| R
    R -->|"attempts left"| M
    R -->|"budget used"| F["Fail: fallback or queue"]
    V -->|"valid"| OK["Use it"]
```

Cleanup is free (no model call). It removes code fences, cuts the text from the first `{` to the last `}`, and drops trailing commas.

## Steps

1. **Compare six pipelines.**

   ```bash
   python3 repair.py
   ```

   ```text
   messages=500  max attempts=3  fix prob=0.8  new defect=0.1  seed=42

   pipeline                           valid bad but used  failed calls/msg
   -----------------------------------------------------------------------
   parse only                         46.6%        22.0%   31.4%      1.00
   cleanup + parse                    67.2%        29.6%    3.2%      1.00
   cleanup + validate                 67.2%         0.0%   32.8%      1.00
   cleanup + validate + blind retry   78.2%         0.0%   21.8%      1.58
   cleanup + validate + repair        96.2%         0.0%    3.8%      1.43
   validate + repair, no cleanup      90.6%         0.0%    9.4%      1.75

   bad but used = parsed, skipped validation, and is wrong for the schema (a silent downstream bug)
   ```

   Read it top to bottom:

   - **Parse only** looks like it works 68.6% of the time (valid plus bad but used). But 22% of all messages parsed into something wrong: a string where your code expects an integer, or a missing field.
   - **Cleanup** rescues most of the format problems for free. But without validation, the silent failures grow to 29.6%, because more broken content now parses.
   - **Validation** turns every silent failure into a visible one. Nothing wrong gets through. Now 32.8% fail loudly, which you can handle.
   - **Repair with errors** reaches 96.2% at an average of 1.43 calls per message. A blind retry reaches only 78.2% with more calls, because the content mistakes keep coming back.
   - **Skipping cleanup** costs 0.32 extra calls per message, paying the model to delete a code fence.

2. **Watch the repair loop.**

   ```bash
   python3 repair.py --trace 4
   ```

   ```text
   message 5: valid after 1 call(s)
     attempt 1: defects=['prose']
         valid

   message 7: valid after 2 call(s)
     attempt 1: defects=['too_long']
         $.summary: string has 102 chars, max 80
     attempt 2: defects=-
         valid

   message 8: valid after 2 call(s)
     attempt 1: defects=['truncated']
         parse error: Unterminated string starting at (char 99)
     attempt 2: defects=-
         valid

   message 9: valid after 2 call(s)
     attempt 1: defects=['bad_enum']
         $.category: "Shipping" is not one of ['billing', 'shipping', 'technical', 'other']
     attempt 2: defects=-
         valid
   ```

   `defects` is the simulation's hidden truth, shown so you can follow along. Your code never sees it, only the error lines. Message 5 needed no repair: cleanup removed the prose. The error messages name the path, what was expected and what was found, so the model can fix the right thing. Vague feedback such as "invalid JSON, try again" is a blind retry with extra steps.

## Break it

1. **Take away the retries.**

   ```bash
   python3 repair.py --max-attempts 1
   ```

   ```text
   pipeline                           valid bad but used  failed calls/msg
   -----------------------------------------------------------------------
   parse only                         46.6%        22.0%   31.4%      1.00
   cleanup + parse                    67.2%        29.6%    3.2%      1.00
   cleanup + validate                 67.2%         0.0%   32.8%      1.00
   cleanup + validate + blind retry   67.2%         0.0%   32.8%      1.00
   cleanup + validate + repair        67.2%         0.0%   32.8%      1.00
   validate + repair, no cleanup      46.6%         0.0%   53.4%      1.00
   ```

   With one call, the repair pipeline is just the validator. A third of requests need a fallback: a default value, a human queue, or an error the user sees. The retry budget is the main lever between quality and cost.

2. **Use a model that is bad at repairs.**

   ```bash
   python3 repair.py --fix-prob 0.3
   ```

   ```text
   cleanup + validate + blind retry   78.2%         0.0%   21.8%      1.58
   cleanup + validate + repair        80.8%         0.0%   19.2%      1.58
   validate + repair, no cleanup      64.8%         0.0%   35.2%      1.96
   ```

   (Rows shortened.) Repair is only as good as the model's ability to act on the errors. Try `python3 repair.py --trace 12 --fix-prob 0.3` to see messages fail three times with the same error. If the same error repeats, a fourth try will not help. Fix the prompt, add an example, or use the provider's constrained decoding.

3. **Make content mistakes random instead of systematic.**

   ```bash
   python3 repair.py --sticky 0
   ```

   ```text
   cleanup + validate + blind retry   96.2%         0.0%    3.8%      1.44
   cleanup + validate + repair        96.2%         0.0%    3.8%      1.43
   ```

   (Rows shortened.) If every mistake were random, a blind retry would work as well as repair. Real mistakes are often systematic: the same message confuses the model the same way each time. Sending the errors back is what breaks that cycle.

## Questions

1. Why does cleanup without validation produce *more* silent failures than parse only?
2. In step 1, why does skipping cleanup cost extra model calls but not change the error types?
3. The `"Shipping"` enum error could be fixed in code without a model call. Should it be? What is the risk?
4. A valid ticket can still be wrong: `category` is `"billing"` for a shipping complaint. Which layer catches that?
5. Your provider offers a mode that constrains decoding to a JSON schema. Which rows of the table would it change, and would you still validate?

## Solution notes

1. Cleanup turns outputs that would have failed to parse into outputs that parse. Some of those also have schema defects. Without validation, they move from "failed" (visible) to "bad but used" (invisible). More parsing is not more correctness.
2. Fences and prose are about 30% of first attempts. Without cleanup, each one is a parse error, so the model has to be called again to remove text a regular expression could remove. The model then usually fixes it, so the outcome is similar, but you pay for the extra calls and the extra latency.
3. Yes, for safe and unambiguous normalisations such as case-folding an enum or trimming whitespace. Log each one so you can see how often it happens. Do not "repair" by guessing meaning, for example mapping `"refund"` to `"billing"`, because the code then hides a real disagreement between the model and your schema.
4. None of these. Schema validation checks shape, not truth. You need an eval (lab 5) with labelled examples, or a second check such as a rule ("if the message mentions a tracking number, category should be shipping") or a review queue for low-confidence cases.
5. Constrained decoding removes most format and syntax defects, and many schema ones such as types, enums and required fields, so the first rows would look much better. Keep validating anyway. Constraint support varies between providers and schema features, truncation at the token limit can still cut output short, and validation is cheap insurance at the point where data enters your system.

Further reading:

- [JSON Schema](https://json-schema.org/): the specification and documentation for the keywords used here.
- [RFC 8259](https://www.rfc-editor.org/rfc/rfc8259): the JSON data interchange format.
- Your model provider's documentation on structured output or JSON mode.
