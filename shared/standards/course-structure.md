# Course structure

The repository is a course monorepo. Platform-wide files live once. Each course owns its learning content.

## Layout

```text
courses/
  catalog.json              # list of courses; each entry points to its course.json
  README.md
  <course-slug>/
    README.md               # course landing page
    course.json             # metadata, modules and every content slug
    roadmap.md              # stages, order and outcomes
    curriculum.md           # full inventory
    glossary.md
    lessons/NN-slug.md
    slides/NN-slug.md       # Slidev deck, same slug as its lesson
    labs/NN-slug.md
    case-studies/NN-slug.md
    projects/<slug>/README.md
    assessments/checkpoint-NN.md
    templates/              # course-specific fill-in documents
    resources/README.md
    assets/                 # images used by this course (add when needed)
shared/
  standards/
  templates/
  publishing.md
scripts/
  new-course.sh             # scaffold a course
  validate-content.py       # check metadata, sections and links
apps/web/                   # the website (built separately; see CLAUDE_BUILD_PROMPT.md)
.github/workflows/          # CI and GitHub Pages deploy (added with the website)
```

Create a folder only when it has real content. An empty folder or a placeholder file is not progress.

## Ownership

- **`courses/<slug>/`:** everything specific to one course: lessons, decks, exercises, assets, references.
- **`shared/standards/`:** rules every course follows.
- **`shared/templates/`:** starting points for each content type.
- **`apps/web/`:** the website. It reads content from `courses/`. Never put lesson content in it.
- **`courses/catalog.json`:** the source of truth for which courses exist.

## `course.json`

Required keys: `slug`, `title`, `description`, `overview`, `category`, `level`, `status`, `featured`, `audience`, `prerequisites`, `outcomes`, `estimatedHours`, `topics`, `modules`, `youtube`, `paths`, `lastReviewed`.

Each module lists its `lessons`, `labs`, `project` and `checkpoint` by slug. `caseStudies` lists case-study slugs. Every listed slug must have a file, and every content file must be listed. The validator checks both directions.

The `slug`, `title`, `description`, `level` and `status` in `catalog.json` must match the course's `course.json`.

## Statuses

`planned` → `draft` → `review` → `published`. Content written without expert review stays `draft`. Never mark something `published` that has not passed the [lesson quality checklist](lesson-quality.md).

## Add a course

1. Run `bash scripts/new-course.sh <slug> "Course title" "One-line description"`.
2. Fill in `course.json`, `roadmap.md` and `curriculum.md`.
3. Add lessons from [the lesson template](../templates/lesson.md) and list each slug in `course.json`.
4. Add the course to `courses/catalog.json` and `courses/README.md`.
5. Run `python3 scripts/validate-content.py` and fix every error.
