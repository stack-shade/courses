#!/usr/bin/env python3
"""layercache.py: simulate how an image builder reuses (or rebuilds) layers.

It reads a small Dockerfile, writes a sample app into a temporary build
context, and "builds" it several times while you edit files in between.
For each instruction it computes a cache key the way BuildKit does in spirit:

  key(step) = hash(key(previous step) + instruction text
                   + for COPY: the names and contents of the copied files)

If the key was seen before, the step is CACHED. Otherwise it is BUILT, and
every step after it is built too, because their parent key changed.

Nothing is actually built and no container tool is needed. Step durations are
illustrative numbers, not measurements.
"""
import argparse
import fnmatch
import hashlib
import os
import shlex
import sys
import tempfile

# ------------------------------------------------------------ sample app

CONTEXT = {
    "requirements.txt": "fastweb==1.4.0\nhttpclient==2.3.1\n",
    "app.py": "from fastweb import App\n\napp = App()\n\n@app.get('/')\ndef hello():\n    return 'hello'\n",
    "tests/test_app.py": "def test_hello():\n    assert True\n",
    "README.md": "# Sample app\n",
    ".git/HEAD": "ref: refs/heads/main\n",
    ".git/refs/heads/main": "1111111\n",
    ".dockerignore": ".git\n*.md\n__pycache__\n",
}

# Each edit: (label, {path: new_content or None to delete, "+path": text to append})
EDITS = {
    "app":    ("edit app.py", {"+app.py": "\n@app.get('/health')\ndef health():\n    return 'ok'\n"}),
    "readme": ("edit README.md", {"+README.md": "More docs.\n"}),
    "dep":    ("add a dependency", {"+requirements.txt": "jsonfast==0.9.2\n"}),
    "commit": ("git commit (only .git/ changes)", {".git/refs/heads/main": "2222222\n"}),
    "test":   ("edit a test", {"+tests/test_app.py": "\ndef test_more():\n    assert 1 + 1 == 2\n"}),
    "upstream": ("upstream publishes a security fix (nothing local changes)", {}),
}
DEFAULT_PLAN = ["app", "readme", "dep", "commit"]


def illustrative_seconds(instr: str, args: str) -> float:
    """Made-up but plausible step durations, in seconds."""
    if instr == "RUN":
        if "pip install" in args:
            return 40.0
        if "apt-get" in args:
            return 25.0
        if "pytest" in args:
            return 12.0
        return 3.0
    if instr == "COPY":
        return 1.0
    if instr == "FROM":
        return 0.0          # assume the base image is already pulled
    return 0.1


# ------------------------------------------------------------ build context

def write_context(root: str, use_ignore: bool) -> None:
    for rel, text in CONTEXT.items():
        if rel == ".dockerignore" and not use_ignore:
            continue
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)


def apply_edit(root: str, changes: dict) -> None:
    for rel, text in changes.items():
        append = rel.startswith("+")
        path = os.path.join(root, rel.lstrip("+"))
        with open(path, "a" if append else "w") as f:
            f.write(text)


def ignore_patterns(root: str) -> list:
    path = os.path.join(root, ".dockerignore")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def ignored(rel: str, patterns: list) -> bool:
    for p in patterns:
        p = p.rstrip("/")
        if fnmatch.fnmatch(rel, p) or rel.startswith(p + "/"):
            return True
    return False


def context_files(root: str) -> list:
    """All files in the build context after .dockerignore, as relative paths."""
    pats = ignore_patterns(root)
    out = []
    for dirpath, _, files in os.walk(root):
        for name in files:
            rel = os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/")
            if not ignored(rel, pats):
                out.append(rel)
    return sorted(out)


def copy_sources(root: str, srcs: list) -> list:
    files = context_files(root)
    picked = []
    for s in srcs:
        s = s.rstrip("/")
        if s in (".", ""):
            picked += files
        else:
            picked += [f for f in files if f == s or f.startswith(s + "/") or fnmatch.fnmatch(f, s)]
    return sorted(set(picked))


def file_digest(root: str, rel: str) -> str:
    with open(os.path.join(root, rel), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ------------------------------------------------------------ Dockerfile

def parse_dockerfile(path: str) -> list:
    steps = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            instr, _, args = line.partition(" ")
            steps.append((instr.upper(), args.strip()))
    return steps


class Builder:
    def __init__(self, steps):
        self.steps = steps
        self.cache = {}          # key -> {copied file: digest}
        self.last_copy = {}      # COPY args -> {file: digest} from the previous build
        self.builds = 0

    def build(self, root: str, no_cache: bool = False):
        """Return a list of (text, status, seconds, note) and the total seconds."""
        parent = "scratch"
        rows, total, broke = [], 0.0, False
        for instr, args in self.steps:
            h = hashlib.sha256()
            h.update(parent.encode())
            h.update(f"{instr} {args}".encode())
            copied = {}
            if instr == "COPY":
                srcs = shlex.split(args)[:-1]
                for rel in copy_sources(root, srcs):
                    copied[rel] = file_digest(root, rel)
                    h.update(rel.encode())
                    h.update(copied[rel].encode())
            key = h.hexdigest()
            note = ""
            if key in self.cache and not no_cache:
                status, secs = "CACHED", 0.0
            else:
                status, secs = "BUILT", illustrative_seconds(instr, args)
                if no_cache:
                    note = "--no-cache"
                elif self.builds == 0:
                    note = ""
                elif broke:
                    note = "parent layer changed"
                elif instr == "COPY":
                    note = self.explain_copy(args, copied)
                else:
                    note = "instruction text changed"
                broke = True
                self.cache[key] = copied
            if instr == "COPY":
                self.last_copy[args] = copied
            rows.append((f"{instr} {args}", status, secs, note))
            total += secs
            parent = key
        self.builds += 1
        return rows, total

    def explain_copy(self, args: str, copied: dict) -> str:
        before = self.last_copy.get(args, {})
        changed = sorted(f for f in copied if before.get(f) != copied[f])
        removed = sorted(f for f in before if f not in copied)
        parts = changed + [f"-{f}" for f in removed]
        if not parts:
            return "copied files changed"
        more = f" +{len(parts) - 3} more" if len(parts) > 3 else ""
        return "changed: " + ", ".join(parts[:3]) + more


# ------------------------------------------------------------ main

def print_build(n: int, label: str, rows, total: float, files_in_context: int) -> None:
    print(f"build {n}: {label}   (context: {files_in_context} files)")
    hits = sum(1 for r in rows if r[1] == "CACHED")
    for i, (text, status, secs, note) in enumerate(rows, 1):
        shown = text if len(text) <= 46 else text[:43] + "..."
        t = f"{secs:5.1f}s" if status == "BUILT" else "      "
        print(f"  #{i} {shown:<46} {status:<6} {t}  {note}".rstrip())
    print(f"  total {total:5.1f} s   cache hits {hits}/{len(rows)}\n")


def run_plan(dockerfile: str, plan: list, use_ignore: bool, no_cache_last: bool, quiet: bool):
    steps = parse_dockerfile(dockerfile)
    b = Builder(steps)
    totals = []
    with tempfile.TemporaryDirectory(prefix="layercache-") as root:
        write_context(root, use_ignore)
        labels = ["cold build (empty cache)"] + [EDITS[p][0] for p in plan]
        for n, label in enumerate(labels, 1):
            if n > 1:
                apply_edit(root, EDITS[plan[n - 2]][1])
            nc = no_cache_last and n == len(labels)
            rows, total = b.build(root, no_cache=nc)
            totals.append((label, total))
            if not quiet:
                print_build(n, label + (" with --no-cache" if nc else ""), rows, total,
                            len(context_files(root)))
                if n > 1 and plan[n - 2] == "upstream" and total == 0:
                    print("  note: every step was CACHED, so the image still contains the")
                    print("  packages fetched in an earlier build, without the fix.\n")
    return totals


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="edits: " + ", ".join(EDITS))
    ap.add_argument("dockerfile", nargs="?", default="Dockerfile.naive")
    ap.add_argument("--edits", default=",".join(DEFAULT_PLAN),
                    help="comma-separated edits between builds (default: %(default)s)")
    ap.add_argument("--no-dockerignore", action="store_true", help="build without .dockerignore")
    ap.add_argument("--no-cache-last", action="store_true", help="run the last build with --no-cache")
    ap.add_argument("--compare", nargs="+", metavar="DOCKERFILE",
                    help="only print total seconds per build for several Dockerfiles")
    args = ap.parse_args()

    plan = [p for p in args.edits.split(",") if p]
    for p in plan:
        if p not in EDITS:
            ap.error(f"unknown edit {p!r}; choose from {', '.join(EDITS)}")

    if args.compare:
        results = {d: run_plan(d, plan, not args.no_dockerignore, args.no_cache_last, True)
                   for d in args.compare}
        names = [os.path.basename(d) for d in args.compare]
        print(f"{'build':<38}" + "".join(f"{n:>20}" for n in names))
        print("-" * (38 + 20 * len(names)))
        for i, (label, _) in enumerate(next(iter(results.values()))):
            print(f"{i + 1}. {label:<35}" + "".join(f"{results[d][i][1]:>19.1f}s" for d in args.compare))
        print("-" * (38 + 20 * len(names)))
        print(f"{'rebuilds after the first, total':<38}"
              + "".join(f"{sum(t for _, t in results[d][1:]):>19.1f}s" for d in args.compare))
        print("\n(seconds are illustrative)")
        return 0

    print(f"Dockerfile: {args.dockerfile}   .dockerignore: {'no' if args.no_dockerignore else 'yes'}"
          f"   (step seconds are illustrative)\n")
    run_plan(args.dockerfile, plan, not args.no_dockerignore, args.no_cache_last, False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
