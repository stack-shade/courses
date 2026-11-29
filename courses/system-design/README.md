# System Design: Beginner to Advanced

The first StackShade course. Learn to design systems that are understandable, scalable, reliable, secure and economical, and to explain **why** a design fits its constraints.

**Level:** Beginner → Advanced · **Status:** In progress (all material is `draft` until reviewed) · **Time:** about 60 hours · **YouTube:** [@StackShade](https://www.youtube.com/@StackShade)

## Start here

1. Read the [roadmap](roadmap.md) to see the four stages and what you will be able to do after each.
2. Open [lesson 01 · What is system design?](lessons/01-what-is-system-design.md).
3. Keep the [glossary](glossary.md) and the [resource library](resources/README.md) open while you study.

## What is in the course

| Stage | Module | Lessons | Practice |
|---|---|---|---|
| A | Foundations | 01-07 | Labs 01-03 · [URL shortener project](projects/foundation-url-shortener/README.md) · [Checkpoint 01](assessments/checkpoint-01.md) |
| B | Building blocks and scaling | 08-14 | Labs 04-07 · [Notification platform project](projects/intermediate-notification-platform/README.md) · [Checkpoint 02](assessments/checkpoint-02.md) |
| C | Distributed systems and resilience | 15-22 | Labs 08-11 · [Multi-region chat project](projects/advanced-multi-region-chat/README.md) · [Checkpoint 03](assessments/checkpoint-03.md) |
| D | Architecture mastery | 23-28 | [Capstone](projects/capstone/README.md) · [Checkpoint 04](assessments/checkpoint-04.md) |

The full lesson list is in the [curriculum](curriculum.md). The 16 [case studies](curriculum.md#case-studies) apply the lessons to complete designs.

## Folder map

| Folder | Contents |
|---|---|
| `lessons/` | 28 lessons, one per video |
| `slides/` | A Slidev deck for each lesson, used for teaching and recording |
| `labs/` | Hands-on labs (Python standard library, SQLite, `curl`, `dig`) |
| `case-studies/` | 16 end-to-end system designs |
| `projects/` | One project per stage, ending with the capstone |
| `assessments/` | One checkpoint per stage, with answers |
| `templates/` | [Design doc](templates/design-doc.md) and [ADR](templates/adr.md) templates |
| `resources/` | Curated primary sources |

## How to study

`Understand → recall → draw → build → measure → break → explain`

For each lesson: read it, redraw its diagram from memory, answer the knowledge check without looking, then do the linked lab or case study. Explain the idea out loud in two minutes. If you can't, re-read the part that tripped you up.

Concepts come before products. Learn why you need a cache, a log or consensus before you pick Redis, Kafka or etcd.
