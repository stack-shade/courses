---
title: "Binary search"
subtitle: "Module 2: Core patterns"
---

<!-- layout: title -->
# Binary search
Find a boundary, keep an invariant, halve the work each step.

???
Binary search is short and famously easy to get wrong. In this lesson we use one invariant-based template for lower and upper bounds, apply it to rotated arrays, and then use it to search over answers instead of arrays.

---

<!-- layout: numbers -->
# One billion sorted fingerprints
- **1,000,000,000** comparisons for a linear scan
- **30** comparisons for binary search
- **O(1)** extra memory

???
Each comparison halves the candidates. Two to the thirtieth is just over a billion, so thirty comparisons are enough. A linear scan could need a billion.

---

<!-- layout: statement -->
# Binary search finds a boundary, not a value.
False, false, false, then true, true, true.

???
Instead of asking where x is, ask where the condition a of i at least x first becomes true. That reframing makes duplicates, insertion points and answer searches all the same problem.

---

<!-- layout: diagram -->
# The invariant
```mermaid
flowchart LR
    A["before lo: false"] --> B["lo to hi - 1: unknown"]
    B --> C["hi onwards: true"]
```
Start with lo = 0 and hi = n; stop when lo == hi.

???
Everything before lo is known false. Everything from hi on is known true. The loop only examines the unknown region in the middle and halves it each step. When it is empty, lo is the boundary.

---

<!-- layout: code -->
# lower_bound
```python
def lower_bound(a, x):
    lo, hi = 0, len(a)
    while lo < hi:
        mid = (lo + hi) // 2
        if a[mid] < x:
            lo = mid + 1
        else:
            hi = mid
    return lo

assert lower_bound([1, 3, 3, 5, 5, 5, 8, 9], 5) == 3
assert lower_bound([1, 3, 3, 5, 5, 5, 8, 9], 10) == 8
```

???
Mid is always inside the unknown region because lo is less than hi. Both branches shrink the region by at least one, so the loop ends. The result can be n, which means every value is smaller than x. This is O(log n) time and O(1) space.

---

<!-- layout: anim -->
# lower_bound for 5
```anim
{
  "type": "array",
  "title": "lower_bound for 5 with duplicates",
  "frames": [
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 0, "hi": 8}, "caption": "lower_bound(5): first index with value >= 5. lo=0, hi=n; the end cell is index n."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 0, "mid": 4, "hi": 4}, "highlight": [4], "muted": [5, 6, 7, 8], "caption": "a[4] = 5 is >= 5, so mid could be the answer. hi = 4."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 3, "mid": 2, "hi": 4}, "highlight": [2], "muted": [0, 1, 2, 5, 6, 7, 8], "caption": "a[2] = 3 is < 5, so the answer is right of mid. lo = 3."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 3, "mid": 3, "hi": 3}, "highlight": [3], "muted": [0, 1, 2, 4, 5, 6, 7, 8], "caption": "a[3] = 5 is >= 5, so mid could be the answer. hi = 3."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 3}, "muted": [0, 1, 2, 4, 5, 6, 7, 8], "done": [3], "caption": "lo == hi == 3. lower_bound(5) = 3, matching bisect.bisect_left."}
  ]
}
```

???
The end cell stands for index n. The first mid lands on a five, so hi moves to it. Then a three sends lo past it. The last check lands on the first five, and the search ends at index three.

---

<!-- layout: anim -->
# upper_bound for 5
```anim
{
  "type": "array",
  "title": "upper_bound for 5 with duplicates",
  "frames": [
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 0, "hi": 8}, "caption": "upper_bound(5): first index with value > 5. lo=0, hi=n; the end cell is index n."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 5, "mid": 4, "hi": 8}, "highlight": [4], "muted": [0, 1, 2, 3, 4], "caption": "a[4] = 5 is <= 5, so the answer is right of mid. lo = 5."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 5, "mid": 6, "hi": 6}, "highlight": [6], "muted": [0, 1, 2, 3, 4, 7, 8], "caption": "a[6] = 8 is > 5, so mid could be the answer. hi = 6."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 6, "mid": 5, "hi": 6}, "highlight": [5], "muted": [0, 1, 2, 3, 4, 5, 7, 8], "caption": "a[5] = 5 is <= 5, so the answer is right of mid. lo = 6."},
    {"values": [1, 3, 3, 5, 5, 5, 8, 9, "end"], "pointers": {"lo": 6}, "muted": [0, 1, 2, 3, 4, 5, 7, 8], "done": [6], "caption": "lo == hi == 6. upper_bound(5) = 6, matching bisect.bisect_right."}
  ]
}
```

???
Upper bound changes one comparison from less than to less than or equal. Now fives count as the left region. The search ends at index six, just after the last five. Upper bound minus lower bound gives the count, three.

---

<!-- layout: bullets -->
# Two bounds answer everything
- **First index:** `lower_bound` if `a[i] == x`
- **Last index:** `upper_bound − 1`
- **Count:** `upper_bound − lower_bound`
- **Python:** `bisect_left` and `bisect_right`, `key=` since 3.10

???
Once you have both bounds, first position, last position and count are one line each. In Python, the bisect module already provides them. Always check the value at the returned index before claiming x is present.

---

<!-- layout: statement -->
# In Java or C++, write mid = lo + (hi − lo) / 2.
lo + hi can overflow a 32-bit integer.

???
Python integers never overflow, so this is not a Python bug. In fixed-width languages, lo plus hi can exceed two to the thirty-one minus one on very large arrays. Joshua Bloch described exactly this bug in a widely used library in 2006.

---

<!-- layout: diagram -->
# Rotated sorted arrays
```mermaid
flowchart LR
    R["30 40 50 | 10 20"] --> T{"a[i] <= a[-1]?"}
    T -->|"no"| F["first run"]
    T -->|"yes"| S["second run"]
```
The boundary is the minimum.

???
A rotated array is two sorted runs. With distinct values, comparing with the last element tells you which run an index is in. That predicate is false then true, so a boundary search finds the minimum, and then you search the correct run.

---

<!-- layout: section -->
# Binary search on the answer
Search over possible answers, not over an array.

???
Many problems ask for the smallest value that works. If every larger value also works, the answers are false then true, and you can binary search over them with a feasibility check.

---

<!-- layout: code -->
# first_true: the general template
```python
def first_true(lo, hi, pred):
    while lo < hi:
        mid = (lo + hi) // 2
        if pred(mid):
            hi = mid
        else:
            lo = mid + 1
    return lo

jobs, hours = [4, 9, 5, 12], 7
fits = lambda s: sum(-(-j // s) for j in jobs) <= hours
assert first_true(1, max(jobs), fits) == 5
```

???
First true returns the smallest value in the range where the predicate holds, or hi if none does. Lower bound is just first true with the predicate a of i at least x. Here the predicate asks whether a speed finishes the jobs within seven hours.

---

<!-- layout: anim -->
# Minimum speed for 7 hours
```anim
{
  "type": "array",
  "title": "Binary search on the answer: minimum speed",
  "frames": [
    {"values": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "pointers": {"lo": 0, "hi": 11}, "caption": "Jobs [4, 9, 5, 12], limit 7 hours. Candidate speeds 1 to 12. Speed 12 always works."},
    {"values": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "pointers": {"lo": 0, "mid": 5, "hi": 5}, "highlight": [5], "muted": [6, 7, 8, 9, 10, 11], "caption": "Speed 6 needs 6 hours, within 7. Keep it as a candidate: hi = 6."},
    {"values": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "pointers": {"lo": 3, "mid": 2, "hi": 5}, "highlight": [2], "muted": [0, 1, 2, 6, 7, 8, 9, 10, 11], "caption": "Speed 3 needs 11 hours, over 7. Every slower speed fails too: lo = 4."},
    {"values": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "pointers": {"lo": 3, "mid": 4, "hi": 4}, "highlight": [4], "muted": [0, 1, 2, 5, 6, 7, 8, 9, 10, 11], "caption": "Speed 5 needs 7 hours, within 7. Keep it as a candidate: hi = 5."},
    {"values": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "pointers": {"lo": 4, "mid": 3, "hi": 4}, "highlight": [3], "muted": [0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11], "caption": "Speed 4 needs 9 hours, over 7. Every slower speed fails too: lo = 5."},
    {"values": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], "pointers": {"lo": 4}, "muted": [0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11], "done": [4], "caption": "Minimum speed is 5, taking 7 hours. Found with 4 feasibility checks."}
  ]
}
```

???
Speeds run from one to twelve, and twelve always works. Speed six needs six hours, so it works and hi moves down. Speed three needs eleven, so lo moves up. After four checks the answer is five.

---

<!-- layout: bullets -->
# Worked example: print shop
- Pages `[7, 2, 5, 10, 8]`, 2 days, in order
- Range: largest document **10** to total **32**
- Check: fill days greedily, count them
- Answer **18** after 4 checks, **O(n log S)**

???
The capacity must be at least the largest document and at most the total. The check simulates filling each day greedily. Bigger capacity never needs more days, so the check is monotone. Four checks find eighteen.

---

<!-- layout: quiz -->
# Which line makes binary search loop forever?
- `hi = mid` when the predicate is true
- `lo = mid` when the predicate is false (correct)
- `mid = (lo + hi) // 2`
- `while lo < hi`

???
With two elements left, mid equals lo. Setting lo to mid changes nothing, so the loop never ends. The half-open template always moves lo to mid plus one.

---

<!-- layout: recap -->
# Recap
- Binary search finds the boundary of a false-then-true condition
- Template: `lo, hi = 0, n`, `while lo < hi`, `hi = mid` or `lo = mid + 1`
- `bisect_left` and `bisect_right` are lower and upper bound
- Use `lo + (hi − lo) / 2` in fixed-width languages
- On the answer: monotone check, O(log range × check)

???
Write the invariant first and use one template everywhere. Check the result after the loop. When a problem asks for the smallest value that works, think binary search on the answer. Next, we look at sorting, which is often what makes binary search possible.
