#!/usr/bin/env bash
# Scaffold a new course: courses/<slug>/ with README, course.json, roadmap,
# curriculum and glossary, and register it in courses/catalog.json.
set -euo pipefail

if [[ $# -lt 2 ]]; then
  echo "Usage: bash $0 <course-slug> \"Course title\" [\"One-line description\"]" >&2
  exit 1
fi

slug="$1"
title="$2"
description="${3:-A practical, project-based learning path.}"
root="$(cd "$(dirname "$0")/.." && pwd)"
target="$root/courses/$slug"

if [[ ! "$slug" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ ]]; then
  echo "Error: slug must be lowercase kebab-case (example: backend-engineering)." >&2
  exit 1
fi
if [[ -e "$target" ]]; then
  echo "Error: courses/$slug already exists." >&2
  exit 1
fi

mkdir -p "$target"

# JSON is written by Python so titles and descriptions are escaped correctly.
SLUG="$slug" TITLE="$title" DESC="$description" ROOT="$root" python3 - <<'PY'
import datetime, json, os
from pathlib import Path

slug, title, desc, root = (os.environ[k] for k in ("SLUG", "TITLE", "DESC", "ROOT"))
today = datetime.date.today().isoformat()
course = {
    "$schemaVersion": 1,
    "slug": slug,
    "title": title,
    "description": desc,
    "overview": "",
    "category": "",
    "level": "Beginner to Advanced",
    "status": "planned",
    "featured": False,
    "accent": "lime",
    "thumbnail": None,
    "audience": [],
    "prerequisites": [],
    "outcomes": [],
    "estimatedHours": 0,
    "topics": [],
    "modules": [],
    "caseStudies": [],
    "youtube": {"channel": "https://www.youtube.com/@StackShade", "playlist": None},
    "paths": {
        "entrypoint": "README.md",
        "roadmap": "roadmap.md",
        "curriculum": "curriculum.md",
        "glossary": "glossary.md",
    },
    "lastReviewed": today,
}
course_dir = Path(root, "courses", slug)
(course_dir / "course.json").write_text(json.dumps(course, indent=2) + "\n")

catalog_path = Path(root, "courses", "catalog.json")
catalog = json.loads(catalog_path.read_text())
catalog["courses"].append({
    "slug": slug,
    "title": title,
    "description": desc,
    "level": course["level"],
    "status": course["status"],
    "category": "",
    "featured": False,
    "path": f"{slug}/course.json",
    "topics": [],
})
catalog_path.write_text(json.dumps(catalog, indent=2) + "\n")
PY

cat > "$target/README.md" <<EOF
# $title

$description

**Status:** Planned

## Start here

- [Roadmap](roadmap.md)
- [Curriculum](curriculum.md)
- [Glossary](glossary.md)
EOF

cat > "$target/roadmap.md" <<EOF
# Roadmap

Stages, their order and what a learner can do after each one.
EOF

cat > "$target/curriculum.md" <<EOF
# Curriculum

| # | Lesson | Stage | Key ideas |
|---:|---|:---:|---|
EOF

cat > "$target/glossary.md" <<EOF
# Glossary

| Term | Definition |
|---|---|
EOF

cat <<EOF
Created courses/$slug and added it to courses/catalog.json.

Next:
1. Fill in course.json (overview, category, audience, outcomes, modules).
2. Write roadmap.md and curriculum.md.
3. Add lessons from shared/templates/lesson.md. Create other folders only when they have content.
4. Add the course to courses/README.md and the root README.md.
5. Run: python3 scripts/validate-content.py
EOF
