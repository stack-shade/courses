# Course structure

The repository is a course monorepo. Platform-wide files live once. Each course owns its learning content.

## Layout

```text
courses/
  catalog.json              # list of courses; each entry points to its course.json
  README.md
  <course-slug>/            # see content-format.md for the full per-course layout
    course.json             # single source of truth: modules, lessons, case studies, labs, projects
    README.md
    glossary.json
    lessons/NN-slug/{index.md,slides.md,quiz.json}
    checkpoints/checkpoint-NN.json
    case-studies/NN-slug/{index.md,slides.md}
    labs/NN-slug/{README.md,*.py}
    projects/<slug>/README.md
shared/standards/           # rules every course follows
scripts/
  new-course.sh             # scaffold a course
  validate-content.py       # check the content contract
apps/web/                   # the website; reads courses/ at build time
.github/workflows/          # GitHub Pages deploy
```

Create a folder only when it has real content. An empty folder or a placeholder file is not progress.

## Ownership

- **`courses/<slug>/`:** everything specific to one course: lessons, decks, exercises, assets, references.
- **`shared/standards/`:** rules every course follows.
- **`apps/web/`:** the website. It reads content from `courses/`. Never put lesson content in it.
- **`courses/catalog.json`:** the source of truth for which courses exist.

## `course.json`

Schema v2 keys: `slug`, `title`, `tagline`, `description`, `level`, `category`, `status`, `estimatedHours`, `audience`, `prerequisites`, `outcomes`, `modules`, `lessons`, `caseStudies`, `labs`, `projects`.

Each module lists its lesson slugs and its `checkpoint`. Lessons, case studies, labs and projects each carry `slug`, `title` and `status`; case studies, labs and projects also carry `afterLesson` (a lesson number) so the site can place them in the path. Every listed slug must have its folder, and every content folder must be listed. The validator checks both directions.

The `slug`, `title` and `status` in `catalog.json` must match the course's `course.json`.

## Statuses

`planned` → `draft` → `review` → `published`. Content written without expert review stays `draft`. Never mark something `published` that has not passed the [lesson quality checklist](lesson-quality.md).

## Add a course

1. Run `bash scripts/new-course.sh <slug> "Course title" "One-line description"`.
2. Fill in `course.json`.
3. Add lessons in the format of [content-format.md](content-format.md) and list each slug in `course.json`.
4. Add the course to `courses/catalog.json` and `courses/README.md`.
5. Run `python3 scripts/validate-content.py` and fix every error.
