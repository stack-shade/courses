# Contributing to StackShade Courses

Each course owns its content in `courses/<slug>/`. Shared standards and templates in `shared/` keep the courses consistent.

## Where things go

| What | Where |
|---|---|
| Lessons, decks, labs, case studies, projects, checkpoints, course assets | `courses/<slug>/` |
| Reusable templates and editorial standards | `shared/` |
| Authoring and validation scripts | `scripts/` |
| The website (once built) | `apps/web/` |
| CI and deployment (once built) | `.github/workflows/` |

Never put one course's material in another course's folder or in the root README.

## Content standards

1. Teach from first principles. Define the problem before introducing a tool or product.
2. Be precise. Label assumptions, estimates, invariants and unknowns. Give units on every number.
3. Show the system with a Mermaid diagram, sequence, table or experiment when it helps.
4. Explain trade-offs: when a design works, when it fails and what it costs.
5. Cite primary sources. Summarize in your own words. Never copy copyrighted text, diagrams or slides. See [source attribution](shared/standards/source-attribution.md).
6. Make it testable with a lab, worked calculation or knowledge check.
7. Keep links relative.

The exact file format is in the [content format standard](shared/standards/content-format.md). The review checklist is in [lesson quality](shared/standards/lesson-quality.md).

## Before you commit

```bash
python3 scripts/validate-content.py
```

It checks front matter, required sections, `course.json` listings and relative links. Fix every error.

## Adding a course

1. Run `bash scripts/new-course.sh <slug> "Course title" "One-line description"`.
2. Fill in `course.json`, `roadmap.md` and `curriculum.md`.
3. Add content from `shared/templates/`. List every slug in `course.json`.
4. The script adds the course to `courses/catalog.json`. Add it to `courses/README.md` and the root README table yourself.
5. Run the validator.

See [course structure](shared/standards/course-structure.md) for details.

## Naming

- Lessons: `lessons/NN-topic-name.md`, with the matching deck at `slides/NN-topic-name.md`
- Labs: `labs/NN-topic-name.md`
- Case studies: `case-studies/NN-system-name.md`
- Projects: `projects/project-name/README.md`
- Checkpoints: `assessments/checkpoint-NN.md`

## Slides

Decks are [Slidev](https://sli.dev/) Markdown. Generated PPTX and PDF files are build output and are git-ignored.

## Pull requests

Describe the learning gap, the sources you consulted, what changed and how you checked correctness. For architecture changes, include a diagram and at least one alternative you considered.
