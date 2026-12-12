---
title: "Spiral Matrix"
slug: "47-spiral-matrix"
number: 47
module: "matrix"
summary: "Maintain top, bottom, left and right boundaries and shrink each after traversing an edge. Pattern toolkit: matrix boundaries and grid search."
objectives:
  - "Understand the input contract and edge cases for Spiral Matrix"
  - "Apply this key idea: Maintain top, bottom, left and right boundaries and shrink each after traversing an edge."
  - "Explain the target complexity: O(mn) time · O(1) extra space, excluding output"
prerequisites: []
estimatedMinutes: 25
status: "review"
sources:
  - title: "LeetCode · Spiral Matrix"
    url: "https://leetcode.com/problems/spiral-matrix/"
  - title: "NeetCode practice roadmap"
    url: "https://neetcode.io/roadmap"
  - title: "Python time complexity reference"
    url: "https://wiki.python.org/moin/TimeComplexity"
---

## Why this matters

Spiral Matrix is a classic interview exercise because a short prompt hides important choices about constraints, valid candidates and edge cases. The objective is to recognise the reusable idea, prove why it works, and explain the cost—not to memorise a code snippet.

Open the [original problem on LeetCode](https://leetcode.com/problems/spiral-matrix/) and attempt it for 20–30 minutes before reading the approach. Start by restating the contract and writing a small example by hand.

## Mental model

This problem belongs to **Matrix**. Its broader toolkit is matrix boundaries and grid search. The central observation for this question is:

**Key idea:** Maintain top, bottom, left and right boundaries and shrink each after traversing an edge.

```mermaid
flowchart LR
 A["Input + constraints"] --> B["Choose state"]
 B --> C["Preserve invariant"]
 C --> D["Update safely"]
 D --> E["Return result"]
```

An invariant is a sentence that remains true throughout the algorithm. Write down what each variable or pointer represents, when it changes, and why a discarded candidate cannot be needed later.

```anim
{
  "type": "table",
  "title": "Matrix table walkthrough",
  "columns": [
    "state",
    "0",
    "1",
    "2",
    "3"
  ],
  "frames": [
    {
      "rows": [
        [
          "dp",
          "1",
          "-",
          "-",
          "-"
        ]
      ],
      "highlight": [
        [
          0,
          1
        ]
      ],
      "caption": "Initialise the base state before computing later answers."
    },
    {
      "rows": [
        [
          "dp",
          "1",
          "1",
          "-",
          "-"
        ]
      ],
      "highlight": [
        [
          0,
          2
        ]
      ],
      "caption": "Reuse smaller solved states to compute the next value."
    },
    {
      "rows": [
        [
          "dp",
          "1",
          "1",
          "2",
          "3"
        ]
      ],
      "highlight": [
        [
          0,
          3
        ],
        [
          0,
          4
        ]
      ],
      "caption": "Continue the transition until the target state is known."
    }
  ]
}
```

## Recognise the pattern

Look for the signal in the prompt: repeated lookup, sorted or rotated order, a contiguous range, overlapping subproblems, graph reachability, a hierarchy, or a live stream that must stay ordered. Do not select a technique from the title alone; check the constraints and identify the repeated work performed by the direct approach.

```mermaid
flowchart TD
 P["Read the prompt"] --> B["Build a baseline"]
 B --> W["Find repeated work"]
 W --> T["Choose the matching pattern"]
 T --> I["State the invariant"]
 I --> X["Test boundaries"]
```

## Build the solution

1. Restate the goal and list constraints that affect correctness.
2. Describe a straightforward baseline, even if it is too slow.
3. Apply the key observation: **Maintain top, bottom, left and right boundaries and shrink each after traversing an edge.**
4. Explain the invariant before writing the loop or recursion.
5. Keep only the state needed for the next safe decision.
6. Test the official examples plus empty, singleton, duplicate, boundary and adversarial cases where relevant.

The target for this lesson is **O(mn) time · O(1) extra space, excluding output**. Count sorting, hashing assumptions, heap operations, recursion and auxiliary structures when deriving the bound.

```mermaid
flowchart LR
 S["Baseline"] -->|"remove repeated work"| O["Optimised approach"]
 O -->|"preserve invariant"| R["Correct result"]
 R -->|"stress test"| V["Verified solution"]
```

```anim
{
  "type": "sequence",
  "title": "Explain the algorithm out loud",
  "participants": [
    "Prompt",
    "State",
    "Invariant",
    "Answer"
  ],
  "messages": [
    {
      "from": "Prompt",
      "to": "State",
      "label": "clarify constraints",
      "caption": "Translate the statement into the state the solution needs."
    },
    {
      "from": "State",
      "to": "Invariant",
      "label": "choose a pattern",
      "caption": "State the fact that must remain true after every step."
    },
    {
      "from": "Invariant",
      "to": "State",
      "label": "update safely",
      "caption": "Process the next item without losing correctness."
    },
    {
      "from": "State",
      "to": "Answer",
      "label": "explain complexity",
      "caption": "Return the result and justify time and space costs."
    }
  ]
}
```

## Worked example

Use the examples in the [problem statement](https://leetcode.com/problems/spiral-matrix/). Before coding, predict the output, then trace the state after each update. At each step ask what is known, what remains possible and why the next move is safe.

**Analysis target:** O(mn) time · O(1) extra space, excluding output. Your explanation should make the bound follow from the actual operations, not from the name of the pattern.

## Trade-offs and failure modes

| Approach | Benefit | Cost | Choose it when |
|---|---|---|---|
| Direct baseline | Easy to reason about and compare against | Often repeats work | Tiny inputs or a correctness oracle |
| Pattern-based approach | Reuses structure to reach O(mn) time · O(1) extra space, excluding output | Needs a precise invariant | The input constraints match the pattern |

**Failure mode to guard against:** Re-check boundaries after each row or column to avoid revisiting cells.

## Common mistakes

- Coding before deciding what each state variable means.
- Trusting the sample without testing the smallest and boundary inputs.
- Updating a pointer or state before saving information still needed.
- Ignoring duplicates, empty inputs or special cases permitted by the prompt.
- Claiming a complexity bound without counting sorting, data-structure operations and extra space.

## In an interview

Restate the goal, ask about constraints, and state a brute-force baseline. Introduce the pattern, explain the invariant, trace an example, and finish with **O(mn) time · O(1) extra space, excluding output**. Be ready to justify why discarded candidates cannot change the result.

Likely follow-ups:
- **Why is the optimisation correct?** State the invariant and show that each update preserves it.
- **Which case is easiest to get wrong?** Trace a boundary or adversarial example aloud.
- **Can memory use be reduced?** Identify which stored values are essential and which can be derived or discarded.

## Practice

1. Solve the problem without an editorial. Explain the pattern and invariant in under two minutes.

> [!TIP]
> **Answer:** Apply this idea: Maintain top, bottom, left and right boundaries and shrink each after traversing an edge. and aim for O(mn) time · O(1) extra space, excluding output.

2. Create a test that would break a plausible but incorrect implementation. Compare against a brute-force oracle on small inputs.

> [!TIP]
> **Answer:** Include a boundary or adversarial case from the prompt, then trace the expected state before running either implementation.

## Recap

- Problem: **Spiral Matrix**.
- Topic: **Matrix**.
- Pattern toolkit: matrix boundaries and grid search.
- Key idea: Maintain top, bottom, left and right boundaries and shrink each after traversing an edge.
- Target complexity: **O(mn) time · O(1) extra space, excluding output**.
- Failure mode: Re-check boundaries after each row or column to avoid revisiting cells.

## Further reading

- [Spiral Matrix on LeetCode](https://leetcode.com/problems/spiral-matrix/) — original prompt, constraints and examples.
- [NeetCode roadmap](https://neetcode.io/roadmap) — practise related patterns.
- [Python time complexity](https://wiki.python.org/moin/TimeComplexity) — costs of common data structures.
