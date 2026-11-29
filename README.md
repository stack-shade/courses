# StackShade Courses

**The learning and course-content hub for [StackShade on YouTube](https://www.youtube.com/@StackShade).**

This repository holds several beginner-to-advanced courses. Each course has its own lessons, slide decks, labs, case studies, projects and checkpoints. Shared standards keep every course consistent.

## Courses

| Course | Level | Contents | Status |
|---|---|---|---|
| [System Design: Beginner to Advanced](courses/system-design/README.md) | Beginner to Advanced | 28 lessons and decks, 11 labs, 16 case studies, 4 projects, 4 checkpoints | In progress (draft) |

New courses go in their own `courses/<course-slug>/` folder.

## Start here

- [System Design course](courses/system-design/README.md)
- [Course catalogue](courses/README.md)
- [Product and multi-course plan](PLAN.md)
- [Website build brief](CLAUDE_BUILD_PROMPT.md)
- [Contributing guide](CONTRIBUTING.md)
- [Content format](shared/standards/content-format.md)

## Repository map

```text
.
├── README.md
├── PLAN.md                 # product and content plan
├── CLAUDE_BUILD_PROMPT.md  # brief for building the website
├── CONTRIBUTING.md
├── courses/                # one folder per course, plus catalog.json
├── shared/                 # standards, templates, publishing notes
└── scripts/                # new-course.sh, validate-content.py
```

## Check content

```bash
python3 scripts/validate-content.py
```

The website is not built yet. `CLAUDE_BUILD_PROMPT.md` describes the Next.js static site that will read these files. The planned public URL is https://stack-shade.github.io/courses/.

**Learning philosophy:** Learn → Understand → Visualize → Build → Experiment → Explain.
