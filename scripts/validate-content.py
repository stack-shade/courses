#!/usr/bin/env python3
"""Validate StackShade course content against schema v2.

The contract lives in shared/standards/content-format.md. For every course in
courses/catalog.json this script checks:

  - catalog.json and course.json agree, and course.json is well formed;
  - every lesson, case study, lab, project and checkpoint listed in course.json
    has its files (missing files are WARNINGS, so partial courses still pass);
  - front matter has the required keys, the slug matches its folder, and the
    status is known;
  - required H2 sections appear in the required order;
  - slide decks use known layout directives and every slide has `???` notes;
  - quiz and checkpoint JSON has the right shape;
  - Markdown has the required mermaid diagrams, valid diagram types, fenced
    code with a language, and allowed callouts only;
  - glossary.json has the right shape, points at real lessons, and is sorted;
  - relative links resolve.

Structural problems in files that exist are ERRORS. Soft targets (word counts,
slide counts, diagram and table minimums, number of questions) are WARNINGS.

Usage:
    python3 scripts/validate-content.py              # all courses
    python3 scripts/validate-content.py --course system-design
    python3 scripts/validate-content.py --quiet      # only print problems
    python3 scripts/validate-content.py --strict     # warnings fail too

Standard library only. Runs on Python 3.6+. Exit code 1 if any error is found
(or any warning, with --strict).
"""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"planned", "draft", "review", "published"}
LAYOUTS = {"title", "section", "bullets", "statement", "numbers", "compare",
           "diagram", "code", "quiz", "recap", "anim"}
ANIM_TYPES = {"array", "graph", "bars", "table", "terminal", "sequence"}
CALLOUTS = {"NOTE", "TIP", "IMPORTANT", "WARNING"}
MERMAID_TYPES = re.compile(r"^(flowchart (LR|TD)|sequenceDiagram|stateDiagram-v2)\s*$")
MERMAID_BANNED = re.compile(r"^\s*(style|classDef|class|linkStyle)\s|<br|<[a-z]+>", re.I | re.M)

LESSON_KEYS = ["title", "slug", "number", "module", "summary", "objectives",
               "prerequisites", "estimatedMinutes", "status", "sources"]
CASE_KEYS = ["title", "slug", "number", "level", "summary", "afterLesson",
             "estimatedMinutes", "status", "sources"]
LAB_KEYS = ["title", "slug", "number", "afterLesson", "summary",
            "estimatedMinutes", "status"]
PROJECT_KEYS = ["title", "slug", "level", "afterLesson", "summary",
                "estimatedHours", "status"]

LESSON_HEAD = ["Why this matters", "Mental model"]
LESSON_TAIL = ["Worked example", "Trade-offs and failure modes", "Common mistakes",
               "In an interview", "Practice", "Recap", "Further reading"]
CASE_SECTIONS = ["The problem", "Requirements", "Estimates", "API", "Data model",
                 "High-level design", "Deep dives", "Bottlenecks and failure modes",
                 "Trade-offs and alternatives", "Evolution", "Interview walkthrough",
                 "Further reading"]
LAB_SECTIONS = ["Goal", "Setup", "Steps", "Break it", "Questions", "Solution notes"]
PROJECT_SECTIONS = ["Brief", "Requirements", "Milestones", "Deliverables", "Rubric",
                    "Stretch goals", "Hints"]


class Report(object):
    def __init__(self):
        self.errors = []
        self.warnings = []

    def _rel(self, path):
        try:
            return str(Path(path).relative_to(ROOT))
        except ValueError:
            return str(path)

    def error(self, path, msg):
        self.errors.append("{}: {}".format(self._rel(path), msg))

    def warn(self, path, msg):
        self.warnings.append("{}: {}".format(self._rel(path), msg))


R = Report()


# ---------------------------------------------------------------- parsing ---

def parse_scalar(raw):
    raw = raw.strip()
    if raw == "":
        return None
    if raw in ("null", "~"):
        return None
    if raw in ("true", "false"):
        return raw == "true"
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        if not inner:
            return []
        return [parse_scalar(x) for x in re.findall(r'"[^"]*"|\'[^\']*\'|[^,]+', inner)]
    if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
        return raw[1:-1]
    if re.match(r"^-?\d+$", raw):
        return int(raw)
    if re.match(r"^-?\d+\.\d+$", raw):
        return float(raw)
    return raw


def front_matter(text):
    """Parse the small YAML subset the content format uses.

    Returns (dict, body) or (None, text). Top-level keys map to scalars, inline
    lists, block lists of scalars, or block lists of flat mappings.
    """
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return None, text
    data = {}
    key = None
    item = None
    for line in m.group(1).splitlines():
        line = re.sub(r"\s+#.*$", "", line) if '"' not in line and "'" not in line else line
        if not line.strip() or line.strip().startswith("#"):
            continue
        top = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if top:
            key = top.group(1)
            value = top.group(2).strip()
            # Strip a trailing comment after a quoted value.
            value = re.sub(r'^(".*?")\s+#.*$', r"\1", value)
            data[key] = parse_scalar(value) if value else []
            item = None
            continue
        li = re.match(r"^\s*-\s*(.*)$", line)
        if li and key is not None:
            content = li.group(1)
            kv = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", content)
            if not isinstance(data.get(key), list):
                data[key] = []
            if kv:
                item = {kv.group(1): parse_scalar(kv.group(2))}
                data[key].append(item)
            else:
                data[key].append(parse_scalar(content))
                item = None
            continue
        kv = re.match(r"^\s+([A-Za-z][\w-]*):\s*(.*)$", line)
        if kv and item is not None:
            item[kv.group(1)] = parse_scalar(kv.group(2))
    return data, text[m.end():]


FENCE = re.compile(r"^(```+|~~~+)(.*)$")


def fenced_blocks(text):
    """Yield (lang, content, start_line) for each fenced code block."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = FENCE.match(lines[i].strip())
        if m:
            marker = m.group(1)
            lang = m.group(2).strip()
            start = i
            body = []
            i += 1
            while i < len(lines):
                s = lines[i].strip()
                if s.startswith(marker) and s.strip("`~") == "":
                    break
                body.append(lines[i])
                i += 1
            yield lang, "\n".join(body), start + 1
        i += 1


def strip_code(text):
    out = []
    in_code = None
    for line in text.splitlines():
        s = line.strip()
        m = FENCE.match(s)
        if in_code is None and m:
            in_code = m.group(1)
            continue
        if in_code is not None:
            if s.startswith(in_code) and s.strip("`~") == "":
                in_code = None
            continue
        out.append(line)
    return "\n".join(out)


def h2s(body):
    return [h.strip() for h in re.findall(r"^## (.+?)\s*$", strip_code(body), re.M)]


def words(body):
    prose = strip_code(body)
    prose = re.sub(r"`[^`]*`", " ", prose)
    return len(re.findall(r"[A-Za-z0-9][\w'’.-]*", prose))


def section(body, title):
    """Return the text of one H2 section (code removed)."""
    clean = strip_code(body)
    m = re.search(r"^## " + re.escape(title) + r"\s*$(.*?)(?=^## |\Z)", clean, re.M | re.S)
    return m.group(1) if m else ""


# ---------------------------------------------------------- shared checks ---

def check_anim(path, content, line):
    """Check one ```anim block against shared/standards/animations.md."""
    where = "line {}: anim".format(line)
    try:
        d = json.loads(content)
    except ValueError as exc:
        R.error(path, "{} is not valid JSON: {}".format(where, exc))
        return
    if not isinstance(d, dict):
        R.error(path, "{} must be a JSON object".format(where))
        return
    t = d.get("type")
    if t not in ANIM_TYPES:
        R.error(path, "{} type '{}' not in {}".format(where, t, sorted(ANIM_TYPES)))
        return
    if not d.get("title"):
        R.error(path, "{} needs a title".format(where))
    steps = d.get("messages") if t == "sequence" else d.get("frames")
    if not isinstance(steps, list) or not 2 <= len(steps) <= 12:
        R.error(path, "{} needs 2-12 {}".format(where, "messages" if t == "sequence" else "frames"))
        return
    for i, f in enumerate(steps):
        if not isinstance(f, dict):
            R.error(path, "{} step {} must be an object".format(where, i + 1))
            continue
        if not f.get("caption"):
            R.warn(path, "{} step {} has no caption".format(where, i + 1))
        if t == "array":
            v = f.get("values")
            if not isinstance(v, list) or not 1 <= len(v) <= 16:
                R.error(path, "{} step {}: values must be a list of 1-16 items".format(where, i + 1))
                continue
            for k in ("highlight", "muted", "done"):
                if any(not isinstance(x, int) or not 0 <= x < len(v) for x in f.get(k, [])):
                    R.error(path, "{} step {}: {} index out of range".format(where, i + 1, k))
            if any(not isinstance(x, int) or not 0 <= x < len(v) for x in f.get("pointers", {}).values()):
                R.error(path, "{} step {}: pointer out of range".format(where, i + 1))
        elif t == "graph":
            ids = {n.get("id") for n in d.get("nodes", []) if isinstance(n, dict)}
            pairs = {(e.get("from"), e.get("to")) for e in d.get("edges", []) if isinstance(e, dict)}
            if any(x not in ids for x in f.get("active", []) + f.get("muted", []) + list(f.get("status", {}))):
                R.error(path, "{} step {}: unknown node id".format(where, i + 1))
            if any(not isinstance(e, list) or tuple(e) not in pairs for e in f.get("edges", [])):
                R.error(path, "{} step {}: active edge not in edges".format(where, i + 1))
        elif t == "bars":
            b = f.get("bars")
            if not isinstance(b, list) or not 1 <= len(b) <= 8 or any(
                    not isinstance(x, dict) or not isinstance(x.get("value"), (int, float)) or x["value"] < 0 for x in b):
                R.error(path, "{} step {}: bars must be 1-8 items with non-negative values".format(where, i + 1))
        elif t == "table":
            cols = d.get("columns", [])
            rows = f.get("rows")
            if not isinstance(rows, list) or not 1 <= len(rows) <= 8 or any(
                    not isinstance(r, list) or len(r) != len(cols) for r in rows):
                R.error(path, "{} step {}: rows must be 1-8 rows of {} cells".format(where, i + 1, len(cols)))
        elif t == "terminal":
            ls = f.get("lines")
            if not isinstance(ls, list) or not 1 <= len(ls) <= 12:
                R.error(path, "{} step {}: lines must be a list of 1-12 strings".format(where, i + 1))
            elif any(len(str(x)) > 90 for x in ls):
                R.warn(path, "{} step {}: a line is longer than 90 characters".format(where, i + 1))
        elif t == "sequence":
            ps = d.get("participants", [])
            if f.get("from") not in ps or f.get("to") not in ps:
                R.error(path, "{} message {}: from/to must be participants".format(where, i + 1))
    if t == "graph":
        nodes = d.get("nodes", [])
        if not isinstance(nodes, list) or not 2 <= len(nodes) <= 12:
            R.error(path, "{}: graph needs 2-12 nodes".format(where))
        else:
            cells = [(n.get("col"), n.get("row")) for n in nodes if isinstance(n, dict)]
            if len(set(cells)) != len(cells):
                R.error(path, "{}: two graph nodes share a grid cell".format(where))
            if any(not isinstance(c, int) or not isinstance(r, int) or not (0 <= c <= 5 and 0 <= r <= 4) for c, r in cells):
                R.error(path, "{}: graph node col must be 0-5 and row 0-4".format(where))
    if t == "bars" and not d.get("unit"):
        R.error(path, "{}: bars needs a unit".format(where))
    if t == "table" and not 1 <= len(d.get("columns", [])) <= 8:
        R.error(path, "{}: table needs 1-8 columns".format(where))


def check_markdown_common(path, body, min_mermaid=0, need_sequence=False, min_anim=0):
    blocks = list(fenced_blocks(body))
    mermaid = []
    for lang, content, line in blocks:
        if not lang:
            R.error(path, "line {}: code block without a language".format(line))
        if lang == "mermaid":
            mermaid.append((content, line))
        if lang == "anim":
            check_anim(path, content, line)
    for content, line in mermaid:
        first = next((l.strip() for l in content.splitlines() if l.strip()), "")
        if not MERMAID_TYPES.match(first):
            R.error(path, "line {}: mermaid must start with 'flowchart LR|TD', "
                          "'sequenceDiagram' or 'stateDiagram-v2' (found '{}')".format(line, first))
        if MERMAID_BANNED.search(content):
            R.error(path, "line {}: mermaid uses styling or HTML".format(line))
    anims = sum(1 for b in blocks if b[0] == "anim")
    if min_anim and anims < min_anim:
        R.warn(path, "needs at least {} anim blocks, found {}".format(min_anim, anims))
    if len(mermaid) < min_mermaid:
        R.warn(path, "needs at least {} mermaid diagrams, found {}".format(min_mermaid, len(mermaid)))
    if need_sequence and not any(c.lstrip().startswith("sequenceDiagram") for c, _ in mermaid):
        R.warn(path, "needs at least one sequenceDiagram")
    prose = strip_code(body)
    for m in re.finditer(r"^\s*>\s*\[!([A-Za-z]+)\]", prose, re.M):
        if m.group(1) not in CALLOUTS:
            R.error(path, "callout [!{}] not allowed (use NOTE, TIP, IMPORTANT, WARNING)".format(m.group(1)))
    no_inline = re.sub(r"`[^`\n]*`", "", prose)
    tag = re.search(r"</?(div|span|br|img|table|p|a|details|summary|sup|sub|iframe)\b[^>]*>", no_inline, re.I)
    if tag:
        R.warn(path, "raw HTML found: {}".format(tag.group(0)[:40]))
    return mermaid


def check_links(path, text, missing_is_warning):
    """Check relative links. missing_is_warning(target_path) decides severity."""
    prose = re.sub(r"`[^`\n]*`", "", strip_code(text))
    for m in re.finditer(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", prose):
        target = m.group(1)
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        rel = target.split("#")[0]
        if not rel:
            continue
        resolved = (path.parent / rel).resolve()
        if resolved.exists():
            continue
        if missing_is_warning(resolved):
            R.warn(path, "link target not written yet -> {}".format(target))
        else:
            R.error(path, "broken link -> {}".format(target))


def check_front(path, fm, keys, slug):
    if fm is None:
        R.error(path, "missing YAML front matter")
        return False
    for k in keys:
        if k not in fm:
            R.error(path, "front matter missing '{}'".format(k))
    if fm.get("slug") is not None and fm.get("slug") != slug:
        R.error(path, "slug '{}' does not match folder '{}'".format(fm.get("slug"), slug))
    status = fm.get("status")
    if status is not None and status not in STATUSES:
        R.error(path, "unknown status '{}'".format(status))
    for k in ("number", "estimatedMinutes", "estimatedHours"):
        if k in fm and not isinstance(fm[k], (int, float)):
            R.error(path, "front matter '{}' must be a number".format(k))
    if "summary" in fm and not fm.get("summary"):
        R.error(path, "front matter 'summary' is empty")
    return True


def check_sections_exact(path, body, expected):
    found = h2s(body)
    idx = 0
    for s in expected:
        try:
            idx = found.index(s, idx) + 1
        except ValueError:
            R.error(path, "missing or out-of-order section '## {}'".format(s))
    extra = [h for h in found if h not in expected]
    if extra:
        R.warn(path, "extra H2 sections: {}".format(", ".join(extra)))


def check_sources(path, fm):
    src = fm.get("sources")
    if not isinstance(src, list) or not src:
        R.error(path, "front matter 'sources' must be a non-empty list")
        return
    for s in src:
        if not isinstance(s, dict) or not s.get("title") or not s.get("url"):
            R.error(path, "each source needs 'title' and 'url'")
            return
        if not str(s.get("url")).startswith("http"):
            R.error(path, "source url is not absolute: {}".format(s.get("url")))


def lesson_ref(value, lessons_by_num, lesson_slugs):
    """Normalise afterLesson (slug or number) to a slug."""
    if isinstance(value, int):
        return lessons_by_num.get(value)
    if isinstance(value, str) and value in lesson_slugs:
        return value
    return None


# ------------------------------------------------------------ item checks ---

def check_lesson(path, entry, slugs):
    text = path.read_text(encoding="utf-8")
    fm, body = front_matter(text)
    if not check_front(path, fm, LESSON_KEYS, entry["slug"]):
        return
    if fm.get("number") not in (None, entry.get("number")):
        R.error(path, "number {} != course.json {}".format(fm.get("number"), entry.get("number")))
    if fm.get("module") not in (None, entry.get("module")):
        R.error(path, "module '{}' != course.json '{}'".format(fm.get("module"), entry.get("module")))
    if not isinstance(fm.get("objectives"), list) or not fm.get("objectives"):
        R.error(path, "'objectives' must be a non-empty list")
    prereq = fm.get("prerequisites")
    if not isinstance(prereq, list):
        R.error(path, "'prerequisites' must be a list (may be [])")
    else:
        for p in prereq:
            if p not in slugs["lessons"]:
                R.error(path, "prerequisite '{}' is not a lesson slug".format(p))
    check_sources(path, fm)

    found = h2s(body)
    head, tail = found[:2], None
    if head != LESSON_HEAD:
        R.error(path, "must start with '## Why this matters' then '## Mental model' (found {})".format(head))
    positions = []
    for s in LESSON_TAIL:
        positions.append(found.index(s) if s in found else -1)
    if -1 in positions:
        for s, pos in zip(LESSON_TAIL, positions):
            if pos == -1:
                R.error(path, "missing section '## {}'".format(s))
    elif positions != sorted(positions) or positions[-1] - positions[0] != len(LESSON_TAIL) - 1:
        R.error(path, "sections from '## Worked example' to '## Further reading' must be consecutive and in order")
    else:
        tail = positions[0]
        topics = found[2:tail]
        if not 2 <= len(topics) <= 5:
            R.warn(path, "expected 2-5 topic sections between Mental model and Worked example, found {}".format(len(topics)))
        if positions[-1] != len(found) - 1:
            R.error(path, "'## Further reading' must be the last H2")

    check_markdown_common(path, body, min_mermaid=3, min_anim=2)
    if not re.search(r"^\|.*\|\s*$\n^\|\s*:?-{3,}", strip_code(body), re.M):
        R.warn(path, "needs at least one table")
    n = words(body)
    if not 2500 <= n <= 3500:
        R.warn(path, "word count {} outside 2,500-3,500".format(n))
    mistakes = len(re.findall(r"^\s*[-*] ", section(body, "Common mistakes"), re.M))
    if mistakes and not 4 <= mistakes <= 7:
        R.warn(path, "Common mistakes has {} bullets (want 4-7)".format(mistakes))
    practice = section(body, "Practice")
    if practice and not re.search(r"^>\s*\[!TIP\]\s*\n>\s*\*\*Answer:\*\*", practice, re.M):
        R.warn(path, "Practice answers should be in '> [!TIP]' callouts starting with **Answer:**")
    reading = len(re.findall(r"^\s*[-*] \[[^\]]+\]\(https?://", section(body, "Further reading"), re.M))
    if not 3 <= reading <= 6:
        R.warn(path, "Further reading has {} links (want 3-6)".format(reading))


def check_case_study(path, entry, slugs, lessons_by_num):
    text = path.read_text(encoding="utf-8")
    fm, body = front_matter(text)
    if not check_front(path, fm, CASE_KEYS, entry["slug"]):
        return
    check_sources(path, fm)
    want = lessons_by_num.get(entry.get("afterLesson"))
    got = lesson_ref(fm.get("afterLesson"), lessons_by_num, slugs["lessons"])
    if fm.get("afterLesson") is not None and got is None:
        R.error(path, "afterLesson '{}' is not a lesson slug".format(fm.get("afterLesson")))
    elif want and got and got != want:
        R.warn(path, "afterLesson '{}' differs from course.json ({})".format(got, want))
    check_sections_exact(path, body, CASE_SECTIONS)
    deep = section(body, "Deep dives")
    n_h3 = len(re.findall(r"^### ", deep, re.M))
    if not 2 <= n_h3 <= 4:
        R.warn(path, "Deep dives has {} H3s (want 2-4)".format(n_h3))
    check_markdown_common(path, body, min_mermaid=4, need_sequence=True, min_anim=1)
    n = words(body)
    if not 3000 <= n <= 4500:
        R.warn(path, "word count {} outside 3,000-4,500".format(n))


def check_lab(path, entry, slugs, lessons_by_num):
    text = path.read_text(encoding="utf-8")
    fm, body = front_matter(text)
    if not check_front(path, fm, LAB_KEYS, entry["slug"]):
        return
    got = lesson_ref(fm.get("afterLesson"), lessons_by_num, slugs["lessons"])
    if fm.get("afterLesson") is not None and got is None:
        R.error(path, "afterLesson '{}' is not a lesson slug or number".format(fm.get("afterLesson")))
    want = lessons_by_num.get(entry.get("afterLesson"))
    if want and got and got != want:
        R.warn(path, "afterLesson '{}' differs from course.json ({})".format(got, want))
    check_sections_exact(path, body, LAB_SECTIONS)
    check_markdown_common(path, body)
    steps = section(body, "Steps")
    if steps and not re.search(r"^\s*1\. ", steps, re.M):
        R.error(path, "'## Steps' must be a numbered list")
    scripts = sorted(path.parent.glob("*.py"))
    if not scripts and not list(path.parent.glob("*.sh")):
        R.error(path, "lab has no Python or shell script next to README.md")
    for py in scripts:
        src = py.read_text(encoding="utf-8")
        if sys.version_info >= (3, 10):
            try:
                ast.parse(src, filename=str(py))
            except SyntaxError as exc:
                R.error(py, "syntax error: {}".format(exc))
        for mod in re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][\w]*)", src, re.M):
            if mod in {"numpy", "pandas", "requests", "scipy", "matplotlib", "redis", "yaml"}:
                R.error(py, "imports third-party module '{}' (standard library only)".format(mod))


def check_project(path, entry, slugs, lessons_by_num):
    text = path.read_text(encoding="utf-8")
    fm, body = front_matter(text)
    if not check_front(path, fm, PROJECT_KEYS, entry["slug"]):
        return
    got = lesson_ref(fm.get("afterLesson"), lessons_by_num, slugs["lessons"])
    if fm.get("afterLesson") is not None and got is None:
        R.error(path, "afterLesson '{}' is not a lesson slug or number".format(fm.get("afterLesson")))
    want = lessons_by_num.get(entry.get("afterLesson"))
    if want and got and got != want:
        R.warn(path, "afterLesson '{}' differs from course.json ({})".format(got, want))
    check_sections_exact(path, body, PROJECT_SECTIONS)
    check_markdown_common(path, body)
    if not re.search(r"^\|.*\|\s*$\n^\|\s*:?-{3,}", section(body, "Rubric"), re.M):
        R.error(path, "'## Rubric' must contain a table")


def split_slides(body):
    slides, cur, in_code = [], [], None
    for line in body.splitlines():
        s = line.strip()
        m = FENCE.match(s)
        if in_code is None and m:
            in_code = m.group(1)
        elif in_code is not None and s.startswith(in_code) and s.strip("`~") == "":
            in_code = None
        if in_code is None and s == "---":
            slides.append("\n".join(cur))
            cur = []
            continue
        cur.append(line)
    slides.append("\n".join(cur))
    return [x for x in slides if x.strip()]


def check_deck(path, kind):
    text = path.read_text(encoding="utf-8")
    fm, body = front_matter(text)
    if fm is not None:
        unknown = set(fm) - {"title", "subtitle"}
        if unknown:
            R.warn(path, "deck front matter has unexpected keys: {}".format(", ".join(sorted(unknown))))
    slides = split_slides(body)
    lo, hi = (14, 20) if kind == "lesson" else (12, 16)
    if not lo <= len(slides) <= hi:
        R.warn(path, "{} slides (want {}-{})".format(len(slides), lo, hi))
    layouts = []
    for n, slide in enumerate(slides, 1):
        lines = [l for l in slide.splitlines()]
        first = next((l.strip() for l in lines if l.strip()), "")
        m = re.match(r"^<!--\s*layout:\s*([a-z]+)\s*-->$", first)
        if not m:
            R.error(path, "slide {}: first line must be '<!-- layout: NAME -->'".format(n))
            layouts.append(None)
            continue
        layout = m.group(1)
        layouts.append(layout)
        if layout not in LAYOUTS:
            R.error(path, "slide {}: unknown layout '{}'".format(n, layout))
        stripped = [l.strip() for l in lines]
        # '???' must be outside code; find the last occurrence.
        if "???" not in stripped:
            R.error(path, "slide {}: missing '???' speaker notes".format(n))
            continue
        cut = len(stripped) - 1 - stripped[::-1].index("???")
        content = "\n".join(lines[:cut])
        notes = " ".join(l for l in stripped[cut + 1:] if l)
        if not notes:
            R.error(path, "slide {}: speaker notes are empty".format(n))
        else:
            sentences = len(re.findall(r"[.!?](\s|$)", notes))
            if not 2 <= sentences <= 6:
                R.warn(path, "slide {}: notes have {} sentences (want 2-5)".format(n, sentences))
        if not re.search(r"^# \S", content, re.M):
            R.error(path, "slide {}: missing '# Heading'".format(n))
        bullets = re.findall(r"^\s*- ", strip_code(content), re.M)
        if layout == "diagram":
            blocks = [b for b in fenced_blocks(content) if b[0] == "mermaid"]
            if len(blocks) != 1:
                R.error(path, "slide {}: diagram layout needs exactly one mermaid block".format(n))
            check_markdown_common(path, content)
        elif layout == "anim":
            blocks = [b for b in fenced_blocks(content) if b[0] == "anim"]
            if len(blocks) != 1:
                R.error(path, "slide {}: anim layout needs exactly one anim block".format(n))
            check_markdown_common(path, content)
        elif layout == "code":
            blocks = list(fenced_blocks(content))
            if len(blocks) != 1:
                R.error(path, "slide {}: code layout needs exactly one code block".format(n))
            else:
                if not blocks[0][0]:
                    R.error(path, "slide {}: code block without a language".format(n))
                if len(blocks[0][1].splitlines()) > 14:
                    R.warn(path, "slide {}: code block longer than 14 lines".format(n))
        elif layout == "quiz":
            correct = len(re.findall(r"\(correct\)\s*$", content, re.M))
            if correct != 1:
                R.error(path, "slide {}: quiz needs exactly one option ending in '(correct)'".format(n))
            if not 3 <= len(bullets) <= 4:
                R.warn(path, "slide {}: quiz has {} options (want 3-4)".format(n, len(bullets)))
        elif layout == "compare":
            if len(re.findall(r"^## \S", content, re.M)) != 2:
                R.error(path, "slide {}: compare layout needs two '## ' columns".format(n))
        elif layout == "numbers":
            if not re.search(r"^\s*- \*\*[^*]+\*\*", content, re.M):
                R.error(path, "slide {}: numbers layout needs '- **value** label' bullets".format(n))
        elif layout in ("bullets", "recap") and not 3 <= len(bullets) <= 6:
            R.warn(path, "slide {}: {} bullets (want 3-6)".format(n, len(bullets)))
    if layouts and layouts[0] != "title":
        R.error(path, "first slide must use layout 'title'")
    if layouts and layouts[-1] != "recap":
        R.error(path, "last slide must use layout 'recap'")
    if "title" in layouts[1:]:
        R.error(path, "only the first slide may use layout 'title'")


def check_quiz(path, checkpoint=False):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        R.error(path, "invalid JSON: {}".format(exc))
        return
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        R.error(path, "top level must be an object with a 'questions' list")
        return
    qs = data["questions"]
    lo, hi = (10, 12) if checkpoint else (6, 8)
    if not lo <= len(qs) <= hi:
        R.warn(path, "{} questions (want {}-{})".format(len(qs), lo, hi))
    ids = set()
    answers = []
    for i, q in enumerate(qs, 1):
        where = "question {}".format(i)
        if not isinstance(q, dict):
            R.error(path, "{} is not an object".format(where))
            continue
        for k in ("id", "type", "prompt", "options", "answer", "explanation"):
            if k not in q:
                R.error(path, "{} missing '{}'".format(where, k))
        if q.get("id") in ids:
            R.error(path, "{}: duplicate id '{}'".format(where, q.get("id")))
        ids.add(q.get("id"))
        if q.get("type") != "single":
            R.error(path, "{}: type must be 'single'".format(where))
        opts = q.get("options")
        if not isinstance(opts, list) or not 2 <= len(opts) <= 6 or not all(isinstance(o, str) and o for o in opts):
            R.error(path, "{}: 'options' must be a list of 2-6 non-empty strings".format(where))
            continue
        ans = q.get("answer")
        if not isinstance(ans, int) or isinstance(ans, bool) or not 0 <= ans < len(opts):
            R.error(path, "{}: 'answer' must be an index into options".format(where))
        else:
            answers.append(ans)
        for k in ("prompt", "explanation"):
            if k in q and (not isinstance(q[k], str) or not q[k].strip()):
                R.error(path, "{}: '{}' must be a non-empty string".format(where, k))
    if len(answers) >= 4 and len(set(answers)) == 1:
        R.warn(path, "every correct answer is option {}; spread them".format(answers[0]))
    if checkpoint:
        dp = data.get("designPrompt")
        if not isinstance(dp, dict):
            R.error(path, "checkpoint needs a 'designPrompt' object")
        else:
            for k in ("title", "prompt"):
                if not isinstance(dp.get(k), str) or not dp.get(k).strip():
                    R.error(path, "designPrompt.{} must be a non-empty string".format(k))
            rub = dp.get("rubric")
            if not isinstance(rub, list) or not rub or not all(isinstance(x, str) for x in rub):
                R.error(path, "designPrompt.rubric must be a non-empty list of strings")


def check_glossary(path, lesson_slugs):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        R.error(path, "invalid JSON: {}".format(exc))
        return
    if not isinstance(data, list):
        R.error(path, "glossary must be a JSON array")
        return
    seen = set()
    terms = []
    for i, e in enumerate(data, 1):
        if not isinstance(e, dict) or set(e) != {"term", "definition", "lesson"}:
            R.error(path, "entry {} must have exactly 'term', 'definition', 'lesson'".format(i))
            continue
        if not all(isinstance(e[k], str) and e[k].strip() for k in e):
            R.error(path, "entry {} has an empty or non-string field".format(i))
            continue
        if e["lesson"] not in lesson_slugs:
            R.error(path, "'{}' points to unknown lesson '{}'".format(e["term"], e["lesson"]))
        key = e["term"].lower()
        if key in seen:
            R.error(path, "duplicate term '{}'".format(e["term"]))
        seen.add(key)
        terms.append(key)
    if terms != sorted(terms):
        R.error(path, "terms must be sorted alphabetically (case-insensitive)")
    if not 120 <= len(data) <= 160:
        R.warn(path, "{} terms (want 120-160)".format(len(data)))


# ----------------------------------------------------------------- driver ---

def check_course(cdir, entry, catalog_path):
    cj_path = cdir / "course.json"
    if not cj_path.exists():
        R.error(catalog_path, "course '{}' has no course.json".format(entry["slug"]))
        return
    try:
        cj = json.loads(cj_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        R.error(cj_path, "invalid JSON: {}".format(exc))
        return
    if cj.get("$schemaVersion") != 2:
        R.error(cj_path, "'$schemaVersion' must be 2")
    for key in ("slug", "title", "level", "status"):
        if entry.get(key) != cj.get(key):
            R.error(catalog_path, "'{}' differs from {}/course.json".format(key, entry["slug"]))
    for key in ("modules", "lessons", "caseStudies", "labs", "projects"):
        if not isinstance(cj.get(key), list):
            R.error(cj_path, "'{}' must be a list".format(key))
            return

    lessons = cj["lessons"]
    lessons_by_num = {l.get("number"): l.get("slug") for l in lessons}
    module_slugs = {m.get("slug") for m in cj["modules"]}
    slugs = {"lessons": {l.get("slug") for l in lessons}}
    for l in lessons:
        if l.get("module") not in module_slugs:
            R.error(cj_path, "lesson '{}' has unknown module '{}'".format(l.get("slug"), l.get("module")))
        if not re.match(r"^\d{2}-[a-z0-9-]+$", l.get("slug", "")):
            R.error(cj_path, "lesson slug '{}' must look like NN-name".format(l.get("slug")))
    for m in cj["modules"]:
        for s in m.get("lessons", []):
            if s not in slugs["lessons"]:
                R.error(cj_path, "module '{}' lists unknown lesson '{}'".format(m.get("slug"), s))
    for key in ("caseStudies", "labs", "projects"):
        for item in cj[key]:
            if item.get("afterLesson") not in lessons_by_num:
                R.error(cj_path, "{} '{}' afterLesson {} is not a lesson number".format(
                    key, item.get("slug"), item.get("afterLesson")))

    expected = set()  # files course.json implies; links to them are warnings while missing

    def need(p):
        expected.add(p.resolve())
        if not p.exists():
            R.warn(p, "listed in course.json but not written yet")
            return False
        return True

    for l in lessons:
        d = cdir / "lessons" / l["slug"]
        if need(d / "index.md"):
            check_lesson(d / "index.md", l, slugs)
        if need(d / "slides.md"):
            check_deck(d / "slides.md", "lesson")
        if need(d / "quiz.json"):
            check_quiz(d / "quiz.json")
    for m in cj["modules"]:
        if m.get("checkpoint"):
            p = cdir / "checkpoints" / (m["checkpoint"] + ".json")
            if need(p):
                check_quiz(p, checkpoint=True)
    for c in cj["caseStudies"]:
        d = cdir / "case-studies" / c["slug"]
        if need(d / "index.md"):
            check_case_study(d / "index.md", c, slugs, lessons_by_num)
        if need(d / "slides.md"):
            check_deck(d / "slides.md", "case")
    for lab in cj["labs"]:
        p = cdir / "labs" / lab["slug"] / "README.md"
        if need(p):
            check_lab(p, lab, slugs, lessons_by_num)
    for pr in cj["projects"]:
        p = cdir / "projects" / pr["slug"] / "README.md"
        if need(p):
            check_project(p, pr, slugs, lessons_by_num)
    if need(cdir / "README.md"):
        check_markdown_common(cdir / "README.md", (cdir / "README.md").read_text(encoding="utf-8"))
    if need(cdir / "glossary.json"):
        check_glossary(cdir / "glossary.json", slugs["lessons"])

    # Folders on disk that course.json does not list.
    listed = {
        "lessons": slugs["lessons"],
        "case-studies": {c["slug"] for c in cj["caseStudies"]},
        "labs": {l["slug"] for l in cj["labs"]},
        "projects": {p["slug"] for p in cj["projects"]},
    }
    for kind, names in listed.items():
        d = cdir / kind
        if d.is_dir():
            for child in sorted(d.iterdir()):
                if child.is_dir() and child.name not in names:
                    R.error(child, "folder not listed in course.json")

    # Relative links in every Markdown file of the course.
    for md in sorted(cdir.rglob("*.md")):
        check_links(md, md.read_text(encoding="utf-8"), lambda t: t in expected)
    return expected


def main():
    ap = argparse.ArgumentParser(description="Validate course content (schema v2).")
    ap.add_argument("--course", help="only check this course slug")
    ap.add_argument("--quiet", action="store_true", help="hide warnings; print errors only")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = ap.parse_args()

    catalog_path = ROOT / "courses" / "catalog.json"
    try:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print("ERROR courses/catalog.json: {}".format(exc))
        return 1
    expected = set()
    for entry in catalog.get("courses", []):
        if args.course and entry.get("slug") != args.course:
            continue
        exp = check_course(ROOT / "courses" / entry["slug"], entry, catalog_path)
        expected |= exp or set()

    # Repository docs outside courses/: broken links are warnings, because
    # those files are maintained separately from course content.
    if not args.course:
        for md in sorted(ROOT.glob("*.md")) + sorted((ROOT / "courses").glob("*.md")):
            check_links(md, md.read_text(encoding="utf-8"), lambda t: t in expected)
        for md in sorted((ROOT / "shared").rglob("*.md")):
            if "templates" in md.parts:
                continue
            check_links(md, md.read_text(encoding="utf-8"), lambda t: True)

    if not args.quiet:
        for w in R.warnings:
            print("WARN ", w)
    for e in R.errors:
        print("ERROR", e)
    print("{} error(s), {} warning(s)".format(len(R.errors), len(R.warnings)))
    failed = R.errors or (args.strict and R.warnings)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
