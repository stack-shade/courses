---
title: "Alien Dictionary"
slug: "32-alien-dictionary"
number: 32
module: "graph"
summary: "Derive ordering edges from the first differing character in adjacent words, then topologically sort. Pattern toolkit: graph traversal, ordering and connectivity."
objectives:
  - "Understand the input contract and edge cases for Alien Dictionary"
  - "Apply this key idea: Derive ordering edges from the first differing character in adjacent words, then topologically sort."
  - "Explain the target complexity: O(total characters + graph edges) time"
prerequisites: []
estimatedMinutes: 25
status: "review"
sources:
  - title: "LeetCode · Alien Dictionary"
    url: "https://leetcode.com/problems/alien-dictionary/"
  - title: "NeetCode practice roadmap"
    url: "https://neetcode.io/roadmap"
  - title: "Python time complexity reference"
    url: "https://wiki.python.org/moin/TimeComplexity"
---

## Why this matters

Alien Dictionary is a classic interview exercise because a short prompt hides important choices about constraints, valid candidates and edge cases. The objective is to recognise the reusable idea, prove why it works, and explain the cost—not to memorise a code snippet.

Open the [original problem on LeetCode](https://leetcode.com/problems/alien-dictionary/) and attempt it for 20–30 minutes before reading the approach. Start by restating the contract and writing a small example by hand.

## Mental model

This problem belongs to **Graph**. Its broader toolkit is graph traversal, ordering and connectivity. The central observation for this question is:

**Key idea:** Derive ordering edges from the first differing character in adjacent words, then topologically sort.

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
  "type": "graph",
  "title": "Graph traversal walkthrough",
  "nodes": [
    {
      "id": "s",
      "label": "Start",
      "col": 0,
      "row": 1
    },
    {
      "id": "a",
      "label": "State A",
      "col": 2,
      "row": 0
    },
    {
      "id": "b",
      "label": "State B",
      "col": 2,
      "row": 2
    },
    {
      "id": "r",
      "label": "Result",
      "col": 4,
      "row": 1
    }
  ],
  "edges": [
    {
      "from": "s",
      "to": "a"
    },
    {
      "from": "s",
      "to": "b"
    },
    {
      "from": "a",
      "to": "r"
    },
    {
      "from": "b",
      "to": "r"
    }
  ],
  "frames": [
    {
      "active": [
        "s"
      ],
      "edges": [],
      "caption": "Choose a starting node and record what is already known."
    },
    {
      "active": [
        "s",
        "a",
        "b"
      ],
      "edges": [
        [
          "s",
          "a"
        ],
        [
          "s",
          "b"
        ]
      ],
      "caption": "Explore the next states while avoiding repeated work."
    },
    {
      "active": [
        "a",
        "b",
        "r"
      ],
      "edges": [
        [
          "a",
          "r"
        ],
        [
          "b",
          "r"
        ]
      ],
      "caption": "Combine or verify the discovered states to form the result."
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
3. Apply the key observation: **Derive ordering edges from the first differing character in adjacent words, then topologically sort.**
4. Explain the invariant before writing the loop or recursion.
5. Keep only the state needed for the next safe decision.
6. Test the official examples plus empty, singleton, duplicate, boundary and adversarial cases where relevant.

The target for this lesson is **O(total characters + graph edges) time**. Count sorting, hashing assumptions, heap operations, recursion and auxiliary structures when deriving the bound.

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

Use the examples in the [problem statement](https://leetcode.com/problems/alien-dictionary/). Before coding, predict the output, then trace the state after each update. At each step ask what is known, what remains possible and why the next move is safe.

**Analysis target:** O(total characters + graph edges) time. Your explanation should make the bound follow from the actual operations, not from the name of the pattern.

## Trade-offs and failure modes

| Approach | Benefit | Cost | Choose it when |
|---|---|---|---|
| Direct baseline | Easy to reason about and compare against | Often repeats work | Tiny inputs or a correctness oracle |
| Pattern-based approach | Reuses structure to reach O(total characters + graph edges) time | Needs a precise invariant | The input constraints match the pattern |

**Failure mode to guard against:** A longer word placed before its exact prefix is an immediate contradiction.

## Common mistakes

- Coding before deciding what each state variable means.
- Trusting the sample without testing the smallest and boundary inputs.
- Updating a pointer or state before saving information still needed.
- Ignoring duplicates, empty inputs or special cases permitted by the prompt.
- Claiming a complexity bound without counting sorting, data-structure operations and extra space.

## In an interview

Restate the goal, ask about constraints, and state a brute-force baseline. Introduce the pattern, explain the invariant, trace an example, and finish with **O(total characters + graph edges) time**. Be ready to justify why discarded candidates cannot change the result.

Likely follow-ups:
- **Why is the optimisation correct?** State the invariant and show that each update preserves it.
- **Which case is easiest to get wrong?** Trace a boundary or adversarial example aloud.
- **Can memory use be reduced?** Identify which stored values are essential and which can be derived or discarded.

## Practice

1. Solve the problem without an editorial. Explain the pattern and invariant in under two minutes.

> [!TIP]
> **Answer:** Apply this idea: Derive ordering edges from the first differing character in adjacent words, then topologically sort. and aim for O(total characters + graph edges) time.

2. Create a test that would break a plausible but incorrect implementation. Compare against a brute-force oracle on small inputs.

> [!TIP]
> **Answer:** Include a boundary or adversarial case from the prompt, then trace the expected state before running either implementation.

## Recap

- Problem: **Alien Dictionary**.
- Topic: **Graph**.
- Pattern toolkit: graph traversal, ordering and connectivity.
- Key idea: Derive ordering edges from the first differing character in adjacent words, then topologically sort.
- Target complexity: **O(total characters + graph edges) time**.
- Failure mode: A longer word placed before its exact prefix is an immediate contradiction.

## Further reading

- [Alien Dictionary on LeetCode](https://leetcode.com/problems/alien-dictionary/) — original prompt, constraints and examples.
- [NeetCode roadmap](https://neetcode.io/roadmap) — practise related patterns.
- [Python time complexity](https://wiki.python.org/moin/TimeComplexity) — costs of common data structures.
