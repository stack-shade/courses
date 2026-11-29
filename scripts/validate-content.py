#!/usr/bin/env python3
"""Validate StackShade course content.

Checks, for every course listed in courses/catalog.json:
  - course.json parses and every slug it lists has a file;
  - each content file has the required front matter keys and H2 sections
    (see shared/standards/content-format.md);
  - slug matches the file name; status is a known value;
  - relative Markdown links resolve.

Standard library only; runs on Python 3.6+. Usage: python3 scripts/validate-content.py [--quiet]
Exit code 1 if any error is found.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"planned", "draft", "review", "published"}

LESSON_SECTIONS = [
    "Why this matters", "Mental model", "How it works", "Worked example",
    "Trade-offs and failure modes", "Common mistakes", "Try it",
    "Knowledge check", "Summary", "Further reading", "Next",
]
SPEC = {
    "lessons": (
        ["title", "slug", "order", "stage", "module", "summary", "level",
         "estimatedMinutes", "status", "prerequisites", "objectives", "tags",
         "slides", "lastReviewed"],
        LESSON_SECTIONS,
    ),
    "labs": (
        ["title", "slug", "order", "stage", "summary", "level",
         "estimatedMinutes", "status", "prerequisites", "tools", "lastReviewed"],
        ["Goal", "Setup", "Steps", "Expected results", "Break it",
         "Reflection", "Solution notes"],
    ),
    "case-studies": (
        ["title", "slug", "order", "summary", "level", "estimatedMinutes",
         "status", "prerequisites", "tags", "lastReviewed"],
        ["Problem", "Requirements", "Assumptions and estimates", "API",
         "Data model", "High-level design", "Deep dives",
         "Alternatives considered", "Bottlenecks and failure modes",
         "Security and abuse", "Operations and cost", "Evolution",
         "Interview-style questions", "Further reading"],
    ),
    "projects": (
        ["title", "slug", "order", "stage", "summary", "level",
         "estimatedHours", "status", "prerequisites", "lastReviewed"],
        ["Brief", "Requirements", "Deliverables", "Milestones",
         "Evaluation rubric", "Stretch goals", "Hints"],
    ),
    "assessments": (
        ["title", "slug", "order", "stage", "summary", "status", "covers",
         "lastReviewed"],
        ["How to use this checkpoint", "Multiple choice", "Short answer",
         "Design exercise", "Scoring guide"],
    ),
}

errors = []  # type: list


def err(path, msg):
    errors.append(f"{path.relative_to(ROOT)}: {msg}")


def front_matter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    keys = {}
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if km:
            keys[km.group(1)] = km.group(2).strip().strip('"\'')
    return keys, text[m.end():]


def strip_code(body):
    return re.sub(r"```.*?```", "", body, flags=re.S)


def check_links(path, text):
    for m in re.finditer(r"\]\(([^)\s]+)\)", strip_code(text)):
        target = m.group(1)
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        rel = target.split("#")[0]
        if rel and not (path.parent / rel).resolve().exists():
            err(path, f"broken link -> {target}")
    fm = front_matter(text)
    if fm:
        for key in ("slides", "lesson"):
            v = fm[0].get(key)
            if v and v not in ("null", "~") and not (path.parent / v).resolve().exists():
                err(path, f"front matter '{key}' points to missing {v}")
    for m in re.finditer(r"^\s+-\s+(\.\./\S+\.md)\s*$", text.split("\n---\n", 1)[0] if text.startswith("---") else "", re.M):
        if not (path.parent / m.group(1)).resolve().exists():
            err(path, f"related link -> {m.group(1)} missing")


def check_doc(path, kind, expected_slug):
    text = path.read_text(encoding="utf-8")
    parsed = front_matter(text)
    if parsed is None:
        err(path, "missing YAML front matter")
        return
    keys, body = parsed
    required, sections = SPEC[kind]
    for k in required:
        if k not in keys:
            err(path, f"front matter missing '{k}'")
    if keys.get("slug") and keys["slug"] != expected_slug:
        err(path, f"slug '{keys['slug']}' != '{expected_slug}'")
    if keys.get("status") and keys["status"] not in STATUSES:
        err(path, f"unknown status '{keys['status']}'")
    found = re.findall(r"^## (.+?)\s*$", strip_code(body), re.M)
    idx = 0
    for s in sections:
        try:
            idx = found.index(s, idx) + 1
        except ValueError:
            err(path, f"missing or out-of-order section '## {s}'")


def check_deck(path):
    text = path.read_text(encoding="utf-8")
    parsed = front_matter(text)
    if parsed is None:
        err(path, "slide deck missing Slidev headmatter")
        return
    if "title" not in parsed[0]:
        err(path, "slide deck headmatter missing 'title'")
    if "marp" in parsed[0]:
        err(path, "Marp headmatter found; decks use Slidev")


def main():
    quiet = "--quiet" in sys.argv
    catalog_path = ROOT / "courses" / "catalog.json"
    catalog = json.loads(catalog_path.read_text())
    for entry in catalog["courses"]:
        cdir = ROOT / "courses" / entry["slug"]
        cj_path = cdir / "course.json"
        if not cj_path.exists():
            err(catalog_path, f"course '{entry['slug']}' has no course.json")
            continue
        cj = json.loads(cj_path.read_text())
        for key in ("slug", "title", "description", "level", "status"):
            if entry.get(key) != cj.get(key):
                err(catalog_path, f"'{key}' differs from {entry['slug']}/course.json")
        for p in cj.get("paths", {}).values():
            if not (cdir / p).exists():
                err(cj_path, f"path missing: {p}")
        listed = {k: set() for k in SPEC}
        for mod in cj.get("modules", []):
            listed["lessons"].update(mod.get("lessons", []))
            listed["labs"].update(mod.get("labs", []))
            if mod.get("project"):
                listed["projects"].add(mod["project"])
            if mod.get("checkpoint"):
                listed["assessments"].add(mod["checkpoint"])
        listed["case-studies"].update(cj.get("caseStudies", []))
        for kind, slugs in listed.items():
            for slug in sorted(slugs):
                f = cdir / kind / (f"{slug}/README.md" if kind == "projects" else f"{slug}.md")
                if not f.exists():
                    err(cj_path, f"{kind}/{slug} listed but file missing")
        for kind in SPEC:
            d = cdir / kind
            if not d.exists():
                continue
            files = d.glob("*/README.md") if kind == "projects" else d.glob("*.md")
            for f in sorted(files):
                if f.name == "README.md" and kind != "projects":
                    continue
                slug = f.parent.name if kind == "projects" else f.stem
                if slug not in listed[kind]:
                    err(f, "not listed in course.json")
                check_doc(f, kind, slug)
        for f in sorted((cdir / "slides").glob("*.md")):
            check_deck(f)
    for f in sorted(ROOT.rglob("*.md")):
        if any(part in {"node_modules", ".git", "apps"} for part in f.parts):
            continue
        if (ROOT / "shared" / "templates") in f.parents:
            continue  # templates hold placeholder links
        check_links(f, f.read_text(encoding="utf-8"))
    for e in errors:
        print("ERROR", e)
    if not quiet or errors:
        print(f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
