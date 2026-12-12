# StackShade Courses

**The learning and course-content hub for [StackShade on YouTube](https://www.youtube.com/@StackShade).**

Live at **https://stack-shade.github.io/courses/**. This repository holds several beginner-to-advanced courses. Each course has its own lessons, slide decks, labs, case studies, projects and checkpoints. Shared standards keep every course consistent.

## Courses

**5 existing paths are in review; 17 additional courses now have draft lessons.**

| Course | Level | Contents | Status |
|---|---|---|---|
| [System Design](courses/system-design/README.md) | Beginner to advanced | 30 lessons, diagrams, case studies, labs and projects | In review |
| [Build LLM Apps](courses/llm-apps/README.md) | Beginner to advanced | 30 lessons, RAG, agents, evaluation and production | In review |
| [Linux and DevOps](courses/linux-devops/README.md) | Beginner to advanced | 30 lessons, shell, containers, CI/CD and Kubernetes | In review |
| [Databases in Depth](courses/databases/README.md) | Beginner to advanced | 30 lessons, SQL, transactions and storage internals | In review |
| [Data Structures and Algorithms](courses/dsa/README.md) | Beginner to advanced | 30 lessons, patterns, labs and interview practice | In review |

### Planned roadmap

| Course | Format | Status |
|---|---|---|
| [JavaScript Deep Dive](courses/javascript-deep-dive/README.md) | Full course | Draft |
| [Backend Engineering & REST APIs](courses/backend-engineering/README.md) | Full course | Draft |
| [Git & GitHub for Developers](courses/git-github/README.md) | Mini-course | Draft |
| [TypeScript from Zero to Advanced](courses/typescript-advanced/README.md) | Full course | Draft |
| [Practical Cybersecurity for Developers](courses/practical-cybersecurity/README.md) | Full course | Draft |
| [React Internals & Rendering](courses/react-internals/README.md) | Mini-course | Draft |
| [Software Testing & Debugging](courses/software-testing/README.md) | Mini-course | Draft |
| [Regex Masterclass](courses/regex-masterclass/README.md) | Mini-course | Draft |
| [JSON, HTTP & API Fundamentals](courses/json-http-api-fundamentals/README.md) | Mini-course | Draft |
| [WebSockets Explained](courses/websockets/README.md) | Mini-course | Draft |
| [Authentication, Sessions & JWT](courses/authentication-jwt/README.md) | Mini-course | Draft |
| [OAuth 2.0 & OpenID Connect](courses/oauth2-openid-connect/README.md) | Mini-course | Draft |
| [Chrome DevTools for Developers](courses/chrome-devtools/README.md) | Mini-course | Draft |
| [npm & Package Management](courses/npm-package-management/README.md) | Mini-course | Draft |
| [Web Performance Optimization](courses/web-performance/README.md) | Mini-course | Draft |
| [Clean Code & Refactoring](courses/clean-code-refactoring/README.md) | Mini-course | Draft |
| [Software Design Patterns](courses/software-design-patterns/README.md) | Full course | Draft |

Planned entries are curriculum outlines only. They are not presented as published lessons or linked from learner navigation.

## Start here

- [System Design course](courses/system-design/README.md)
- [Build LLM Apps course](courses/llm-apps/README.md)
- [Linux and DevOps course](courses/linux-devops/README.md)
- [Databases in Depth course](courses/databases/README.md)
- [Data Structures and Algorithms course](courses/dsa/README.md)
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


## Newly authored courses

The 17 new courses have a draft article, slide deck and six-question knowledge check for each module. Their status remains Draft until a second reviewer verifies the material.
