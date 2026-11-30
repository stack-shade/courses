---
title: "Design a text diff tool"
subtitle: "Case study 6: LCS, Myers' O(ND) algorithm and unified output"
---

<!-- layout: title -->
# Design a text diff tool
From the LCS table to Myers' algorithm and unified diffs

???
Add one line at the top of a file, and a naive line-by-line comparison reports every line as changed. In this case study we build a diff tool that finds the smallest set of deletions and insertions, makes it fast on real files, and prints it in the format patch tools read.

---

<!-- layout: statement -->
# A diff is the complement of the longest common subsequence
Every line not kept is a deletion or an insertion

???
The kept lines appear in both files in the same order, so they form a common subsequence. Keeping as many as possible minimises the edits. The number of edits is the total number of lines minus twice the LCS length.

---

<!-- layout: numbers -->
# Estimates (measured once, illustrative)
- **4 M** cells for two 2,000-line files
- **1.2 s** for our Python LCS table diff
- **4 ms** for our Python Myers diff, same input
- **10 billion** cells at 100,000 lines: ruled out

???
We timed both implementations on one machine, on 2,000-line files with 32 changed lines. The table does work proportional to the product of the file sizes, even when the files are almost identical. Myers does work proportional to file size times edit size, which is why it was three hundred times faster here.

---

<!-- layout: code -->
# The LCS table on suffixes
```python
L = [[0] * (m + 1) for _ in range(n + 1)]
for i in range(n - 1, -1, -1):
    for j in range(m - 1, -1, -1):
        if a[i] == b[j]:
            L[i][j] = L[i + 1][j + 1] + 1
        else:
            L[i][j] = max(L[i + 1][j], L[i][j + 1])
```

???
L of i and j is the LCS length of the suffixes starting at i and j. Equal lines extend the diagonal answer by one; otherwise skip a line from one side. Using suffixes lets the recovery walk go forward from the top-left, which emits edits in file order.

---

<!-- layout: anim -->
# Filling the table for ABCABBA and CBABAC
```anim
{
  "type": "table",
  "title": "LCS table for ABCABBA and CBABAC",
  "columns": ["", "C", "B", "A", "B", "A", "C", "end"],
  "interval": 2000,
  "frames": [
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["C", "", "", "", "", "", "", 0], ["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["A", "", "", "", "", "", "", 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlightRows": [7], "caption": "Base cases: an empty suffix shares nothing, so the end row and column are 0."},
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["C", "", "", "", "", "", "", 0], ["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[6, 3], [6, 5]], "caption": "Row A: each cell is 1 + diagonal on a match, else max of below and right."},
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["C", "", "", "", "", "", "", 0], ["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[5, 2], [5, 4]], "caption": "Fill row 5 (B) from right to left using the row below."},
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["C", "", "", "", "", "", "", 0], ["A", "", "", "", "", "", "", 0], ["B", 3, 3, 2, 2, 1, 0, 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[4, 2], [4, 4]], "caption": "Fill row 4 (B) from right to left using the row below."},
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["C", "", "", "", "", "", "", 0], ["A", 3, 3, 3, 2, 1, 0, 0], ["B", 3, 3, 2, 2, 1, 0, 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[3, 3], [3, 5]], "caption": "Fill row 3 (A) from right to left using the row below."},
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", "", "", "", "", "", "", 0], ["C", 4, 3, 3, 2, 1, 1, 0], ["A", 3, 3, 3, 2, 1, 0, 0], ["B", 3, 3, 2, 2, 1, 0, 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[2, 1], [2, 6]], "caption": "Fill row 2 (C) from right to left using the row below."},
    {"rows": [["A", "", "", "", "", "", "", 0], ["B", 4, 4, 3, 2, 1, 1, 0], ["C", 4, 3, 3, 2, 1, 1, 0], ["A", 3, 3, 3, 2, 1, 0, 0], ["B", 3, 3, 2, 2, 1, 0, 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[1, 2], [1, 4]], "caption": "Fill row 1 (B) from right to left using the row below."},
    {"rows": [["A", 4, 4, 3, 2, 2, 1, 0], ["B", 4, 4, 3, 2, 1, 1, 0], ["C", 4, 3, 3, 2, 1, 1, 0], ["A", 3, 3, 3, 2, 1, 0, 0], ["B", 3, 3, 2, 2, 1, 0, 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[0, 3], [0, 5]], "caption": "Top-left cell: the LCS of the two whole strings has length 4."},
    {"rows": [["A", 4, 4, 3, 2, 2, 1, 0], ["B", 4, 4, 3, 2, 1, 1, 0], ["C", 4, 3, 3, 2, 1, 1, 0], ["A", 3, 3, 3, 2, 1, 0, 0], ["B", 3, 3, 2, 2, 1, 0, 0], ["B", 2, 2, 2, 2, 1, 0, 0], ["A", 1, 1, 1, 1, 1, 0, 0], ["end", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[0, 1], [1, 1], [2, 1], [3, 2], [4, 2], [5, 3], [5, 4], [6, 5], [7, 6], [7, 7]], "caption": "Walk from top-left: diagonal on a match, else to the larger neighbour, ties going down."}
  ]
}
```
LCS length 4, so 7 + 6 − 8 = 5 edits.

???
The table fills from the bottom-right corner, row by row, because each cell depends on the cells below and to the right. The top-left value is 4. The walk moves diagonally on matches and otherwise toward the larger neighbour, with ties going down so deletions come before insertions.

---

<!-- layout: bullets -->
# Myers: the edit graph
- Point (x, y): first x lines of a and y lines of b handled
- Right deletes a line, down inserts one: cost 1
- Diagonal on equal lines is free: a **snake**
- Diagonal k = x − y; d edits reach k in −d..d
- Keep only the **furthest** x per diagonal: the array V

???
A minimal diff is a cheapest path from the top-left to the bottom-right corner of this grid. The key insight is that on each diagonal only the furthest reachable point matters. So round d only needs to store one number per diagonal, and the algorithm stops at the first round that reaches the corner.

---

<!-- layout: code -->
# One round of Myers' algorithm
```python
for k in range(-d, d + 1, 2):
    if k == -d or (k != d and v[k - 1] < v[k + 1]):
        x = v[k + 1]          # step down: insert
    else:
        x = v[k - 1] + 1      # step right: delete
    y = x - k
    while x < n and y < m and a[x] == b[y]:
        x, y = x + 1, y + 1   # follow the snake
    v[k] = x
    if x >= n and y >= m:
        return _backtrack(a, b, trace, n, m)
```

???
For each diagonal, choose the neighbour that reaches further, take one edit step, then slide down the snake of equal lines. Total work is proportional to file size times the number of edits. We keep a copy of V per round to walk back; the paper's linear-space variant avoids that memory.

---

<!-- layout: compare -->
# Two minimal scripts for the same input
## LCS walk
- `-A -B C -A B +A B A +C`
- Ties go down: deletions first
## Myers
- `-A -B C +B A B -B A +C`
- Prefers deletions on equal reach
- Both have 5 edits

???
Minimal diffs are not unique. Different algorithms and tie-breaks choose different ones with the same edit count. So test the round trip and the edit count, not the exact script.

---

<!-- layout: diagram -->
# The pipeline
```mermaid
flowchart LR
  R["Read"] --> I["Intern lines"]
  I --> T["Trim prefix and suffix"]
  T --> E["Myers engine"]
  E --> F["Unified formatter"]
```
Trimming and interning make the engine's job smaller and cheaper.

???
Interning maps each distinct line to an integer, so every comparison is one integer compare. Trimming the common prefix and suffix often leaves just a few lines for the engine. The formatter is separate, so it can be tested against a reference on its own.

---

<!-- layout: anim -->
# Unified diff output
```anim
{
  "type": "terminal",
  "title": "Unified diff output from our tool",
  "frames": [
    {"lines": ["$ python3 mydiff.py old.txt new.txt"], "caption": "Run the tool on two versions of a small config file."},
    {"lines": ["$ python3 mydiff.py old.txt new.txt", "--- old.txt", "+++ new.txt"], "caption": "The headers name the old file with minus signs and the new file with plus signs."},
    {"lines": ["$ python3 mydiff.py old.txt new.txt", "--- old.txt", "+++ new.txt", "@@ -1,6 +1,6 @@"], "caption": "Hunk header: old lines 1 to 6 become new lines 1 to 6."},
    {"lines": ["$ python3 mydiff.py old.txt new.txt", "--- old.txt", "+++ new.txt", "@@ -1,6 +1,6 @@", " host = localhost", "-port = 8080", "-debug = true", "+port = 9090"], "caption": "A space marks context, minus a removed line, plus an added line."},
    {"lines": ["$ python3 mydiff.py old.txt new.txt", "--- old.txt", "+++ new.txt", "@@ -1,6 +1,6 @@", " host = localhost", "-port = 8080", "-debug = true", "+port = 9090", " workers = 4", " timeout = 30", "+retries = 3", " log = info"], "caption": "One more insertion. Three context lines around each change keep it in one hunk."}
  ]
}
```
Same hunk as GNU diff -u and difflib for this input.

???
Two header lines name the files. The hunk header gives the 1-based start and the line count on each side. Each body line starts with a space for context, minus for removed or plus for added. Changes whose gap is at most twice the context size share one hunk.

---

<!-- layout: compare -->
# difflib is a reference, not a twin
## difflib SequenceMatcher
- Longest contiguous block first, then recurse
- Ratcliff/Obershelp-style "gestalt" matching
- Junk heuristic for popular items
- Not guaranteed minimal
## Myers
- Shortest edit script, guaranteed
- O((N + M) × D) time
- What `git diff` uses by default

???
difflib aims for matches that look right to people, and its documentation says it does not produce minimal edit sequences. On a small example it reports nine changed lines where the minimum is seven. Use it to check formatting on the same edit script, not to check edit counts.

---

<!-- layout: quiz -->
# Two unrelated 100,000-line files. What is Myers' main risk?
- It returns a non-minimal diff
- D is near N + M, so the run is quadratic (correct)
- It runs out of diagonals
- Interning fails on long lines

???
Myers is fast because real edits are small. For unrelated files the edit count is about the total length, so the cost is quadratic again. Real tools cap the work and fall back to a quicker, non-minimal answer, which nobody minds because a minimal diff of unrelated files is not useful anyway.

---

<!-- layout: recap -->
# Recap
- A minimal diff keeps a longest common subsequence
- The LCS table is O(nm) time and space, even for identical files
- Myers' O(ND) algorithm keeps the furthest point per diagonal
- Unified hunks: `@@ -start,count +start,count @@` with context
- difflib uses gestalt matching and is not minimal

???
Start from the table to explain correctness, then switch to Myers for speed, because real edits are small. Keep the engine and the formatter separate, and test both: the round trip and edit count for the engine, and a reference comparison for the format.
