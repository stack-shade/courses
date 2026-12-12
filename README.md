# StackShade Courses

**The learning and course-content hub for [StackShade on YouTube](https://www.youtube.com/@StackShade).**

Live at **https://stack-shade.github.io/courses/**. This repository holds several beginner-to-advanced courses. Each course has its own lessons, slide decks, labs, case studies, projects and checkpoints. Shared standards keep every course consistent.

## Courses

| Course | Level | Contents | Status |
|---|---|---|---|
| [System Design: From First Principles to Production](courses/system-design/README.md) | Beginner to advanced | 30 lessons with decks and quizzes, 6 checkpoints, 12 case studies, 8 labs, 4 projects | In review |
| [Build LLM Apps: From API Call to Production Agent](courses/llm-apps/README.md) | Beginner to advanced | 30 lessons with decks and quizzes, 6 checkpoints, 12 case studies, 10 labs, 4 projects | In review |
| [Linux and DevOps for Developers: From Shell to Production](courses/linux-devops/README.md) | Beginner to advanced | 30 lessons with decks and quizzes, 6 checkpoints, 8 case studies, 10 labs, 4 projects | In review |
| [Databases in Depth: From SQL to Storage Engines](courses/databases/README.md) | Beginner to advanced | 30 lessons with decks and quizzes, 6 checkpoints, 8 case studies, 10 labs, 4 projects | In review |
| [Data Structures and Algorithms: Patterns for Interviews and Real Code](courses/dsa/README.md) | Beginner to advanced | 30 lessons with decks and quizzes, 6 checkpoints, 6 case studies, 10 labs, 4 projects | In review |
| [Blind 75: Coding Interview Patterns](courses/blind-75/README.md) | Beginner to advanced | 75 problem lessons across 10 topics, with animated walkthroughs and knowledge checks | In review |

New courses go in their own `courses/<course-slug>/` folder.

## Start here

- [System Design course](courses/system-design/README.md)
- [Build LLM Apps course](courses/llm-apps/README.md)
- [Linux and DevOps course](courses/linux-devops/README.md)
- [Databases in Depth course](courses/databases/README.md)
- [Data Structures and Algorithms course](courses/dsa/README.md)
- [Blind 75 course](courses/blind-75/README.md)
- [Course catalogue](courses/README.md)
- [Product and multi-course plan](PLAN.md)
- [Website and publishing](shared/publishing.md)
- [Contributing guide](CONTRIBUTING.md)
- [Content format](shared/standards/content-format.md)

## Repository map

```text
.
├── README.md
├── PLAN.md                 # product and content plan
├── CONTRIBUTING.md
├── apps/web/               # the website (Next.js static export)
├── courses/                # one folder per course, plus catalog.json
├── shared/                 # standards and publishing notes
└── scripts/                # new-course.sh, validate-content.py
```

## Check content

```bash
python3 scripts/validate-content.py                         # all courses
python3 scripts/validate-content.py --course system-design  # one course
python3 scripts/validate-content.py --quiet                 # errors only
python3 scripts/validate-content.py --strict                # warnings fail too
```

The validator checks content against schema v2 in [the content format](shared/standards/content-format.md): course.json slugs have files, front matter keys, H2 section order, slide layouts and speaker notes, quiz and checkpoint JSON, mermaid diagram types, the glossary, and relative links. Files listed in course.json but not written yet are warnings. Structural problems in files that exist are errors, and the script exits with code 1. It uses the standard library only (Python 3.6+). Lab scripts themselves need Python 3.10+.

The website in `apps/web/` reads these files at build time and is published to https://stack-shade.github.io/courses/. See [publishing](shared/publishing.md) to build it locally.

**Learning philosophy:** Learn → Understand → Visualize → Build → Experiment → Explain.
