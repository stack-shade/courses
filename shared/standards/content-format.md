# Content format (schema v2)

This is the contract between course content and the website. The site build parses these files, so follow the format exactly. `courses/<course>/course.json` is the single source of truth for order, titles, slugs and status.

## Layout

```text
courses/system-design/
├── course.json                     # modules, lessons, case studies, labs, projects
├── README.md                       # human overview of the course
├── glossary.json                   # [{ "term", "definition", "lesson" }]
├── lessons/NN-slug/
│   ├── index.md                    # the article
│   ├── slides.md                   # the deck (web presenter + generated .pptx)
│   └── quiz.json                   # knowledge check
├── checkpoints/checkpoint-NN.json  # one per module
├── case-studies/NN-slug/
│   ├── index.md
│   └── slides.md
├── labs/NN-slug/
│   ├── README.md
│   └── *.py                        # runnable, Python 3.10+ standard library only
└── projects/<slug>/README.md
```

## Common rules

- Plain, direct English. Short sentences. Explain the idea before the jargon. No hype, no filler, no "In today's world".
- Every number has a unit and a stated assumption. Prefer worked numbers over adjectives.
- Generic system names ("a chat system", "a payment provider"). Mention real products only as examples of a category, never as the subject.
- Cite primary sources (papers, RFCs, official docs, first-party engineering posts) in **Further reading**. Summarise; never copy.
- Do not invent statistics, incidents or quotes. If a figure is illustrative, say so.
- Diagrams use fenced ```` ```mermaid ```` blocks (`flowchart LR|TD`, `sequenceDiagram`, `stateDiagram-v2`). Keep each to ≤ 12 nodes, short labels, no styling directives, no HTML in labels. Quote labels containing punctuation: `A["API (v2)"]`.
- Step-by-step visuals use fenced ```` ```anim ```` JSON blocks, specified in [animations.md](animations.md). Lessons need at least 2 in the article and 2 `anim` slides; case studies at least 1 of each.
- Callouts use GitHub alert syntax only: `> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`.
- Code blocks always declare a language. Code must be correct and runnable or clearly marked as pseudocode in its first comment line.
- No raw HTML in Markdown.

## Lesson article (`lessons/NN-slug/index.md`)

Front matter (YAML):

```yaml
---
title: "Caching"
slug: "13-caching"           # must match folder and course.json
number: 13
module: "building-blocks"
summary: "One sentence."
objectives:                  # copy from course.json, may be refined
  - "..."
prerequisites: ["12-load-balancing-and-traffic-management"]   # lesson slugs, may be []
estimatedMinutes: 35
status: "review"
sources:
  - title: "..."
    url: "https://..."
---
```

Body: 2,500–3,500 words. H2 sections in this order (exact headings marked *):

1. `## Why this matters` * — a concrete problem with numbers.
2. `## Mental model` * — one picture or analogy that holds the whole idea; a mermaid diagram.
3. Two to five topic sections with your own H2 titles (H3 inside as needed). Each explains mechanism, then trade-offs. At least two more mermaid diagrams across the article and at least one table.
4. `## Worked example` * — a realistic scenario solved step by step with numbers.
5. `## Trade-offs and failure modes` * — a table (option | gains | costs | choose when) plus failure modes.
6. `## Common mistakes` * — 4–7 bullets, each "mistake: why it hurts, what to do instead".
7. `## In an interview` * — how this topic comes up, what a strong answer covers, 2–3 likely follow-up questions with short answers.
8. `## Practice` * — 2–3 exercises. Put each answer in a `> [!TIP]` callout that starts with `**Answer:**`.
9. `## Recap` * — 5–8 bullets.
10. `## Further reading` * — 3–6 sources as a bullet list of Markdown links with one-line notes.

## Slide deck (`slides.md`)

Used for recording videos and exported to .pptx, so the structure is strict.

- Optional front matter: `title`, `subtitle`.
- Slides are separated by a line containing only `---`.
- First line of each slide is a layout directive: `<!-- layout: NAME -->`.
- Speaker notes go after a line containing only `???` at the end of the slide. Every slide has notes: 2–5 sentences, written as what the presenter says.
- 14–20 slides per lesson deck, 12–16 per case-study deck.

Layouts:

| Layout | Content |
|---|---|
| `title` | `# Title` then one line subtitle. First slide only. |
| `section` | `# Section name` then optional one line. |
| `bullets` | `# Heading` then 3–6 `- ` bullets, each ≤ 14 words. `**bold**` and `` `code` `` allowed. |
| `statement` | `# One big sentence` then optional one supporting line. |
| `numbers` | `# Heading` then 2–4 bullets in the form `- **10,000 QPS** peak reads`. |
| `compare` | `# Heading` then `## Left title` + 2–5 bullets, `## Right title` + 2–5 bullets. |
| `diagram` | `# Heading` then one ```` ```mermaid ```` block (≤ 8 nodes) and optional one caption line. |
| `anim` | `# Heading` then one ```` ```anim ```` block (see [animations.md](animations.md)). Presenter steps through its frames. |
| `code` | `# Heading` then one fenced code block ≤ 14 lines. |
| `quiz` | `# Question?` then 3–4 bullets; mark the correct one by ending it with ` (correct)`. |
| `recap` | `# Recap` then 3–6 bullets. Last slide. |

Example:

```markdown
<!-- layout: numbers -->
# Why cache at all?
- **20,000 req/s** during a launch spike
- **12 ms** per uncached product query
- **95%** hit ratio cuts database load 20×

???
Here is the spike we planned for. Without a cache, every request pays twelve milliseconds of database time. With a ninety-five percent hit ratio, only one request in twenty reaches the database.
```

## Quiz (`quiz.json`) and checkpoints

```json
{
  "questions": [
    {
      "id": "q1",
      "type": "single",
      "prompt": "Question text?",
      "options": ["A", "B", "C", "D"],
      "answer": 1,
      "explanation": "Why B is right and the most tempting wrong option is wrong."
    }
  ]
}
```

- Lesson quiz: 6–8 questions; test understanding and application, not recall of wording. Spread the correct index.
- Checkpoint (`checkpoints/checkpoint-NN.json`): same shape with 10–12 questions across the module, plus a top-level `"designPrompt": { "title", "prompt", "rubric": ["..."] }`.

## Case study (`case-studies/NN-slug/index.md`)

Front matter: `title`, `slug`, `number`, `level`, `summary`, `afterLesson` (lesson slug), `estimatedMinutes`, `status`, `sources`.

3,000–4,500 words. H2 sections in order: `## The problem`, `## Requirements`, `## Estimates`, `## API`, `## Data model`, `## High-level design`, `## Deep dives` (2–4 H3s), `## Bottlenecks and failure modes`, `## Trade-offs and alternatives`, `## Evolution` (how the design changes at 10× and 100×), `## Interview walkthrough` (a timed 45-minute plan), `## Further reading`. At least four mermaid diagrams, including one sequence diagram.

## Lab (`labs/NN-slug/README.md` + code)

Front matter: `title`, `slug`, `number`, `afterLesson`, `summary`, `estimatedMinutes`, `status`.
Sections: `## Goal`, `## Setup`, `## Steps` (numbered, each with the exact command and the expected output shape), `## Break it` (2–3 experiments that show a failure mode), `## Questions`, `## Solution notes`. Code is Python 3.10+ with the standard library only, runs in seconds, and prints readable tables.

## Project (`projects/<slug>/README.md`)

Front matter: `title`, `slug`, `level`, `afterLesson`, `summary`, `estimatedHours`, `status`.
Sections: `## Brief`, `## Requirements`, `## Milestones`, `## Deliverables`, `## Rubric` (table), `## Stretch goals`, `## Hints`.

## Statuses

`planned` → `draft` → `review` → `published`. Content written by an agent ships as `review`; a human promotes it to `published`.
