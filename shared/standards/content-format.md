# Content format

Every content file is Markdown with YAML front matter. The front matter is the machine-readable contract the website loader validates (Zod). The body is the human-readable lesson. Keep both honest and in sync.

Run `python3 scripts/validate-content.py` before committing. It checks front matter, required sections and relative links.

## Common rules

- File names: `NN-kebab-case.md` (two-digit order prefix) for ordered content; `projects/<slug>/README.md` for projects.
- `slug` equals the file name without `.md` (projects: the folder name).
- `status` is one of `planned`, `draft`, `review`, `published`. New material written without expert review is `draft`.
- `lastReviewed` is an ISO date (`YYYY-MM-DD`).
- Links inside a course are relative (`../lessons/08-caching.md`). Cross-course or shared links are relative to the file too (`../../../shared/...`).
- Diagrams are fenced ` ```mermaid ` blocks inside the document. Every diagram is followed by one sentence that says what to notice.
- Math uses plain text or inline code (`QPS = requests/day ÷ 86,400`). State units on every number. Use decimal units (1 GB = 10^9 bytes) unless stated.
- Knowledge-check answers go in `<details><summary>Answer</summary> ... </details>` so learners can self-test.
- Never copy text, diagrams or slides from books, paid courses or blogs. Summarize in original words and link the source.
- No placeholders presented as content. If something is not written, mark it `planned` and say so.

## Lesson (`lessons/NN-slug.md`)

```yaml
---
title: "Caching"
slug: 08-caching
order: 8
stage: B                      # A | B | C | D
module: building-blocks       # foundations | building-blocks | distributed-systems | architecture-mastery
summary: "One sentence that tells a learner what they will be able to do."
level: intermediate           # beginner | intermediate | advanced
estimatedMinutes: 45
status: draft
prerequisites: [07-storage-engine-internals]   # lesson slugs, may be []
objectives:
  - "Explain ..."             # 3-5 measurable objectives (Explain/Calculate/Compare/Design/Diagnose)
tags: [caching, latency]
related:                      # optional: labs, case studies, projects (relative paths)
  - ../labs/04-cache-aside-experiment.md
slides: ../slides/08-caching.md
video: null                   # YouTube video ID once published
lastReviewed: 2026-11-29
---
```

Required body sections, in this order (H2 headings, exact text):

1. `## Why this matters` — the problem, told through a concrete product scenario.
2. `## Mental model` — a plain-language analogy or picture, then the precise definition.
3. `## How it works` — the technical core. H3 subsections allowed. At least one Mermaid diagram.
4. `## Worked example` — numbers, assumptions and units, step by step.
5. `## Trade-offs and failure modes` — when it works, when it fails, what it costs. A comparison table is encouraged.
6. `## Common mistakes` — bullet list.
7. `## Try it` — a hands-on activity (thought experiment, command, small script, or link to a lab).
8. `## Knowledge check` — 4-6 questions, each with a `<details>` answer.
9. `## Summary` — 4-6 bullets.
10. `## Further reading` — primary sources first, each with a one-line reason.
11. `## Next` — link to the next lesson and any related lab or case study.

Target length: 1,500-3,000 words. Depth beats breadth: one precise example beats five vague ones.

## Lab (`labs/NN-slug.md`)

Front matter: `title, slug, order, stage, summary, level, estimatedMinutes, status, prerequisites (lesson slugs), tools, lastReviewed`.

Sections: `## Goal`, `## Setup`, `## Steps`, `## Expected results`, `## Break it`, `## Reflection`, `## Solution notes`.

Labs must be runnable with commonly installed tools (Python 3 standard library, SQLite, `curl`, `dig`, a browser). Put any code inline in the lab. State expected output so learners can check themselves.

## Case study (`case-studies/NN-slug.md`)

Front matter: `title, slug, order, summary, level, estimatedMinutes, status, prerequisites (lesson slugs), tags, lastReviewed`.

Sections: `## Problem`, `## Requirements`, `## Assumptions and estimates`, `## API`, `## Data model`, `## High-level design`, `## Deep dives`, `## Alternatives considered`, `## Bottlenecks and failure modes`, `## Security and abuse`, `## Operations and cost`, `## Evolution`, `## Interview-style questions`, `## Further reading`.

## Project (`projects/<slug>/README.md`)

Front matter: `title, slug, order, stage, summary, level, estimatedHours, status, prerequisites, lastReviewed`.

Sections: `## Brief`, `## Requirements`, `## Deliverables`, `## Milestones`, `## Evaluation rubric`, `## Stretch goals`, `## Hints`.

## Checkpoint (`assessments/checkpoint-NN.md`)

Front matter: `title, slug, order, stage, summary, status, covers (lesson slugs), lastReviewed`.

Sections: `## How to use this checkpoint`, `## Multiple choice`, `## Short answer`, `## Design exercise`, `## Scoring guide`. Every question has a `<details>` answer with an explanation.

## Slide deck (`slides/NN-slug.md`)

Slide decks use [Slidev](https://sli.dev/) Markdown. Slides are separated by `---` lines. The first block is the headmatter:

```yaml
---
theme: default
title: "Caching"
info: "StackShade · System Design · Lesson 08"
class: text-left
drawings:
  persist: false
transition: slide-left
mdc: true
lesson: ../lessons/08-caching.md
---
```

Rules:
- 10-20 slides. One idea per slide. Large text that reads on a recorded screen.
- Use Mermaid fenced blocks for diagrams (Slidev renders them).
- Put speaker notes in an HTML comment at the end of each slide: `<!-- Say: ... -->`. Slidev shows the last comment as presenter notes.
- Use `v-clicks` for step-by-step reveals where order matters.
- End with a recap slide and a "next lesson" slide.
