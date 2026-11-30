---
title: "Binary search"
slug: "09-binary-search"
number: 9
module: "patterns"
summary: "Invariant-based lower and upper bounds, first and last positions, rotated arrays and binary search on the answer."
objectives:
  - "Write bug-free binary search with clear invariants"
  - "Find first and last positions"
  - "Binary search over an answer space"
prerequisites: ["02-big-o-and-complexity", "06-two-pointers"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Python docs: bisect — Array bisection algorithm"
    url: "https://docs.python.org/3/library/bisect.html"
  - title: "Extra, Extra - Read All About It: Nearly All Binary Searches and Mergesorts are Broken (Joshua Bloch, Google Research blog, 2006)"
    url: "https://research.google/blog/extra-extra-read-all-about-it-nearly-all-binary-searches-and-mergesorts-are-broken/"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A fraud service keeps a sorted list of 1,000,000,000 blocked card fingerprints. Every payment checks whether its fingerprint is in the list.

A linear scan compares up to 1,000,000,000 entries per payment. Binary search halves the candidates at every comparison, so it needs at most ⌈log₂(10⁹ + 1)⌉ = 30 comparisons. That is the difference between reading gigabytes of fingerprints per payment and touching 30 of them.

Binary search is famous for a second reason: it is easy to get wrong. Jon Bentley's *Programming Pearls* describes asking professional programmers to write it and finding that most of their versions had bugs. Decades later, in 2006, Joshua Bloch reported a bug in the binary search of Java's standard library that had gone unnoticed for years. Off-by-one errors, infinite loops and integer overflow all hide in about ten lines of code.

This lesson gives you one formulation, built on an invariant, that avoids all three. Then it shows that the same ten lines solve a much wider class of problems: any question of the form "what is the smallest value that works?"

## Mental model

Do not think of binary search as "looking for a value". Think of it as **finding a boundary**. Picture the array split into two regions: a left region where some condition is false and a right region where it is true. Binary search finds the first index of the true region.

For "find x in a sorted array", the condition is `a[i] >= x`. In `[1, 3, 3, 5, 5, 5, 8, 9]` with x = 5, the condition is false, false, false, true, true, true, true, true. The boundary is index 3.

```mermaid
flowchart LR
    A["Indices before lo: condition is false"] --> B["lo to hi - 1: not yet known"]
    B --> C["hi onwards: condition is true"]
```

Notice that the unknown region is the only thing the loop works on. Each step looks at its middle element and moves `lo` or `hi` so the unknown region halves. When it is empty, `lo == hi`, and that index is the boundary.

The loop keeps this **invariant**:

- every index `i < lo` has `a[i] < x`, and
- every index `i >= hi` has `a[i] >= x`.

At the start, `lo = 0` and `hi = n`. Both statements are true because nothing is before 0 and nothing is at or after n. Everything else follows from keeping them true.

## Lower bound and upper bound

### lower_bound: the first index with a[i] >= x

```python
def lower_bound(a: list[int], x: int) -> int:
    """First index i with a[i] >= x, or len(a) if none. a must be sorted.

    Time O(log n), extra space O(1).
    """
    lo, hi = 0, len(a)            # half-open: the unknown region is [lo, hi)
    while lo < hi:                # unknown region is not empty
        mid = (lo + hi) // 2      # lo <= mid < hi, so mid is inside the region
        if a[mid] < x:
            lo = mid + 1          # mid and everything left of it are < x
        else:
            hi = mid              # mid and everything right of it are >= x
    return lo                     # lo == hi: the boundary


a = [1, 3, 3, 5, 5, 5, 8, 9]
assert lower_bound(a, 5) == 3
assert lower_bound(a, 4) == 3     # where 4 would be inserted
assert lower_bound(a, 0) == 0
assert lower_bound(a, 10) == 8    # past the end
assert lower_bound([], 7) == 0
```

Check each line against the invariant:

- **`mid = (lo + hi) // 2`.** Because `lo < hi`, `mid` is at least `lo` and strictly less than `hi`. So `mid` is a real index inside the unknown region.
- **`a[mid] < x` gives `lo = mid + 1`.** The array is sorted, so every index up to `mid` also holds a value below x. The first half of the invariant still holds.
- **Otherwise `hi = mid`.** `a[mid] >= x`, so every index from `mid` onwards holds a value at least x. The second half still holds.
- **Termination.** Both branches shrink `hi − lo` by at least 1, because `mid + 1 > lo` and `mid < hi`. So the loop always ends.
- **Result.** When `lo == hi`, everything before is below x and everything from there on is at least x. That is the definition of lower_bound.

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

Notice the extra "end" cell. It stands for index n, one past the last element: `hi` starts there because the answer can be n when every value is smaller than x. `mid` never lands on it.

### upper_bound: the first index with a[i] > x

Change one character: `<` becomes `<=`. Now the left region is "at most x" and the right region is "greater than x".

```python
def upper_bound(a: list[int], x: int) -> int:
    """First index i with a[i] > x, or len(a) if none. Time O(log n), space O(1)."""
    lo, hi = 0, len(a)
    while lo < hi:
        mid = (lo + hi) // 2
        if a[mid] <= x:
            lo = mid + 1
        else:
            hi = mid
    return lo


assert upper_bound(a, 5) == 6
assert upper_bound(a, 9) == 8
assert upper_bound(a, 0) == 0
```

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

Notice that this search ends just after the last 5, while lower_bound ended on the first 5. Together they bracket every copy of 5.

### First position, last position, count, membership

With the two bounds, the common questions become one-liners:

```python
def first_last(a: list[int], x: int) -> tuple[int, int]:
    """(first, last) index of x, or (-1, -1). Two binary searches: O(log n)."""
    lo = lower_bound(a, x)
    if lo == len(a) or a[lo] != x:
        return -1, -1
    return lo, upper_bound(a, x) - 1


def count(a: list[int], x: int) -> int:
    return upper_bound(a, x) - lower_bound(a, x)


def contains(a: list[int], x: int) -> bool:
    i = lower_bound(a, x)
    return i < len(a) and a[i] == x


assert first_last(a, 5) == (3, 5)
assert first_last(a, 4) == (-1, -1)
assert count(a, 3) == 2 and count(a, 7) == 0
assert contains(a, 8) and not contains(a, 2)
```

| Question | Expression | For x = 5 above |
|---|---|---|
| Is x present? | `i = lower_bound; i < n and a[i] == x` | True |
| First index of x | `lower_bound(a, x)` if present | 3 |
| Last index of x | `upper_bound(a, x) − 1` if present | 5 |
| How many copies of x | `upper_bound − lower_bound` | 3 |
| Where to insert x and keep order | `lower_bound` (before equals) or `upper_bound` (after equals) | 3 or 6 |
| Largest value below x | `a[lower_bound − 1]` if `lower_bound > 0` | 3 |

### Python's bisect module

You rarely need to write these by hand in Python. The standard library's `bisect` module has them: `bisect.bisect_left(a, x)` is lower_bound and `bisect.bisect_right(a, x)` (also spelled `bisect.bisect`) is upper_bound. `bisect.insort_left` and `bisect.insort_right` insert while keeping the list sorted. Since Python 3.10, all of them accept a `key` function.

```python
import bisect

assert bisect.bisect_left(a, 5) == lower_bound(a, 5) == 3
assert bisect.bisect_right(a, 5) == upper_bound(a, 5) == 6

scores = [(55, "Ana"), (71, "Ben"), (90, "Chen")]
i = bisect.bisect_left(scores, 71, key=lambda t: t[0])   # Python 3.10+
assert scores[i] == (71, "Ben")
```

One caution: `insort` finds the position in O(log n) but inserting into a Python list shifts elements, which is O(n). For many inserts, a balanced tree or a heap may be a better fit.

> [!NOTE]
> **Overflow in other languages.** Python integers never overflow, so `(lo + hi) // 2` is safe. In Java, C, C++ and similar languages, `lo + hi` can exceed the largest 32-bit integer when both are above about 2³⁰, which wraps to a negative number and crashes or loops. This is the bug Bloch's 2006 post describes. Write `mid = lo + (hi - lo) / 2` instead, which never exceeds `hi`.

## Rotated sorted arrays

A sorted array rotated at an unknown point, such as `[30, 40, 50, 10, 20]`, is no longer sorted, but it is two sorted runs. The boundary idea still works if you find the right condition.

With distinct values, every element of the second run is at most the last element, and every element of the first run is greater than it. So the condition `a[i] <= a[-1]` is false, false, ..., true, true: exactly the shape binary search needs. Its boundary is the index of the minimum.

```mermaid
flowchart LR
    R["30 40 50 | 10 20"] --> T{"a[i] <= a[-1]?"}
    T -->|"30, 40, 50: no"| F["first run"]
    T -->|"10, 20: yes"| S["second run, starts at the minimum"]
```

Notice that one comparison against the last element tells you which run an index belongs to. That makes the rotation point a normal boundary search.

```python
def first_true(lo: int, hi: int, pred) -> int:
    """Smallest i in [lo, hi) with pred(i) True, or hi if none.

    pred must be monotone: False ... False True ... True. O(log(hi - lo)) calls.
    """
    while lo < hi:
        mid = (lo + hi) // 2
        if pred(mid):
            hi = mid
        else:
            lo = mid + 1
    return lo


def search_rotated(a: list[int], x: int) -> int:
    """Index of x in a rotated sorted list of distinct values, or -1. O(log n)."""
    if not a:
        return -1
    k = first_true(0, len(a), lambda i: a[i] <= a[-1])   # index of the minimum
    lo, hi = (k, len(a)) if x <= a[-1] else (0, k)       # pick the run x would be in
    i = bisect.bisect_left(a, x, lo, hi)
    return i if i < hi and a[i] == x else -1


r = [30, 40, 50, 10, 20]
assert first_true(0, len(r), lambda i: r[i] <= r[-1]) == 3
assert search_rotated(r, 40) == 1
assert search_rotated(r, 20) == 4
assert search_rotated(r, 35) == -1
assert search_rotated([5], 5) == 0
```

`first_true` is the general form of everything above. lower_bound is `first_true(0, n, lambda i: a[i] >= x)`. Once you trust this one function, every binary search becomes "write a monotone predicate".

> [!WARNING]
> With duplicate values, a rotated array can defeat the predicate. In `[2, 2, 2, 0, 2]`, `a[i] <= a[-1]` is true at index 0 and false at index 3, so it is not monotone. The worst case then needs O(n) time, because no comparison can tell which half holds the minimum.

## Binary search on the answer

Here is the idea that makes binary search far more useful than "find x". Many optimisation problems ask for the **smallest value that works** (or the largest). If "works" is monotone, so that every value above a working value also works, then the answers form the same false-then-true shape. You can binary search over the answers themselves, without any sorted array.

The recipe:

1. Define the search range `[lo, hi]` of candidate answers, with `hi` known to work.
2. Write `feasible(v)`, a check that answers "does v work?".
3. Prove `feasible` is monotone.
4. Run `first_true` over the range.

The cost is O(log(range) × cost of `feasible`).

**Example.** A machine processes jobs of sizes `[4, 9, 5, 12]` units, one job at a time. At speed s units per hour, a job of size j takes ⌈j / s⌉ hours, and the machine does not start another job in the same hour. What is the slowest speed that finishes everything within 7 hours?

`feasible(s)` sums ⌈j / s⌉ over the jobs and compares with 7. It is monotone: a faster machine never needs more hours. Speed 12, the largest job, always finishes each job in one hour, so 4 hours: feasible. So the answer lies in 1 to 12.

```python
def min_speed(jobs: list[int], hours: int) -> int:
    """Slowest integer speed that finishes all jobs within `hours`.

    Time O(n log m), m = max(jobs). Extra space O(1).
    """
    if hours < len(jobs):
        raise ValueError("each job needs at least one hour")

    def feasible(s: int) -> bool:
        return sum((j + s - 1) // s for j in jobs) <= hours   # ceil without floats

    return first_true(1, max(jobs), feasible)   # max(jobs) is always feasible


assert min_speed([4, 9, 5, 12], 7) == 5
assert min_speed([4, 9, 5, 12], 4) == 12
assert min_speed([1], 100) == 1
```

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

Notice that the search never tests speeds 1, 2, 7 or above, and the first guess, 6, already rules out half the range. With jobs up to 10⁹ units, the range has 10⁹ speeds but the search needs only about 30 feasibility checks.

The search returns `hi` when nothing in `[lo, hi)` works. Here that is `max(jobs)`, which is always feasible, so the result is correct. When the top of the range might not work, check `feasible(result)` before trusting it.

### Recognising an answer-space problem

These phrases usually signal binary search on the answer:

- **"Minimum capacity", "minimum speed", "smallest time" such that a task finishes.** More capacity never hurts, so "finishes" is monotone.
- **"Maximise the minimum" or "minimise the maximum".** Fix the threshold as a guess, then check greedily whether it can be met.
- **Constraints with a huge value range but a small n.** Values up to 10⁹ with n up to 10⁵ suggest O(n log 10⁹), about 3 million steps.
- **A check that is much easier than the original question.** "Can we do it with capacity 18?" is a simple simulation; "what is the best capacity?" is not.

If you can write the check but cannot prove it is monotone, test it: run the check on every value of a small range and confirm it switches from false to true exactly once.

### Searching over real numbers

When the answer is a real number, such as a square root or a time in seconds, there is no "next value". Run a fixed number of halvings instead. Each halving shrinks the range by 2, so 60 iterations reduce a range of 10⁹ to about 10⁹ / 2⁶⁰ ≈ 10⁻⁹. A fixed count is safer than `while hi - lo > eps`, which can loop forever when floating-point rounding stops the range from shrinking.

## Worked example

**Problem.** A print shop must print a queue of documents in order. Document sizes in pages are `[7, 2, 5, 10, 8]`. The shop has 2 days. Each day it prints a contiguous run of documents from the front of the queue, and it cannot split a document across days. What is the smallest daily page capacity that finishes the queue in 2 days?

**Step 1: recognise the shape.** "Smallest capacity such that the job finishes" is a minimum-that-works question. Is it monotone? A larger capacity never needs more days. Yes.

**Step 2: bound the range.** Capacity must be at least the largest document, 10, or that document never prints. Capacity equal to the total, 32, prints everything in one day. So search 10 to 32.

**Step 3: write the check.** Simulate greedily: fill each day until the next document would overflow it, then start a new day. Count the days and compare with 2. Greedy filling is optimal for this check, because putting a document on an earlier day never makes later days fuller.

**Step 4: trace it.**

| lo | hi | mid | Days needed at mid | Decision |
|---|---|---|---|---|
| 10 | 32 | 21 | 2: [7, 2, 5], [10, 8] | Works: hi = 21 |
| 10 | 21 | 15 | 3: [7, 2, 5], [10], [8] | Fails: lo = 16 |
| 16 | 21 | 18 | 2: [7, 2, 5], [10, 8] | Works: hi = 18 |
| 16 | 18 | 17 | 3: [7, 2, 5], [10], [8] | Fails: lo = 18 |

`lo == hi == 18`. The answer is 18 pages per day, found with 4 checks over a range of 23 candidates.

```mermaid
flowchart TD
    R["Range 10 to 32"] --> M1["mid 21: 2 days, works"]
    M1 --> M2["mid 15: 3 days, fails"]
    M2 --> M3["mid 18: 2 days, works"]
    M3 --> M4["mid 17: 3 days, fails"]
    M4 --> A["Answer 18"]
```

Notice that the search alternates between "works" and "fails" here, but it does not have to; the only guarantee is that the range halves each time.

```python
def min_daily_capacity(pages: list[int], days: int) -> int:
    """Smallest capacity that prints `pages` in order within `days`.

    Time O(n log S), S = sum(pages). Extra space O(1).
    """
    def days_needed(cap: int) -> int:
        used, current = 1, 0
        for p in pages:
            if current + p > cap:
                used += 1
                current = 0
            current += p
        return used

    return first_true(max(pages), sum(pages), lambda c: days_needed(c) <= days)


assert min_daily_capacity([7, 2, 5, 10, 8], 2) == 18
assert min_daily_capacity([7, 2, 5, 10, 8], 5) == 10
assert min_daily_capacity([7, 2, 5, 10, 8], 1) == 32
```

**Complexity.** Each check is O(n). The range has S − max + 1 values, so there are O(log S) checks: O(n log S) in total. For 100,000 documents of up to 10,000 pages, S is at most 10⁹, so about 30 checks of 100,000 steps: 3 million steps.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Linear scan | No preconditions, O(1) space | O(n) per query | Unsorted data, or a single query on a small list |
| Binary search on a sorted array | O(log n) per query, O(1) extra space | O(n log n) to sort first; inserts cost O(n) | Many queries on mostly static data |
| Hash set | O(1) average membership | No order: no bounds, ranges or "nearest" | Only membership matters |
| Balanced tree or sorted container | O(log n) search and insert | More memory, larger constants | Frequent inserts mixed with ordered queries |
| Binary search on the answer | Turns optimisation into O(log range) checks | Needs a monotone check you can prove | "Smallest x that works" with a cheap feasibility test |

Failure modes:

- **Infinite loops.** `lo = mid` with `mid = (lo + hi) // 2` can leave `lo` unchanged when `hi = lo + 1`. The half-open template always moves past `mid` on the left, so it never stalls.
- **Off-by-one in the result.** Mixing a closed range `[lo, hi]` with `hi = mid` code, or a half-open range with `hi = mid - 1`, skips or repeats elements. Pick one template and keep it.
- **Non-monotone predicates.** Binary search on a check that is not false-then-true returns *some* boundary, not the right one. Prove monotonicity first.
- **Unsorted input.** Like two pointers, the result is silently wrong.
- **Overflow outside Python.** Use `lo + (hi - lo) / 2`.

## Common mistakes

- **Using `while lo <= hi` with `hi = len(a)`:** the loop can read `a[len(a)]`. Use `lo < hi` with the half-open range, or `hi = len(a) - 1` with a closed range, never a mix.
- **Returning as soon as `a[mid] == x` when you need the first copy:** you get some copy, not the first one. Use lower_bound and check the value after the loop.
- **Writing `lo = mid` in the left branch:** when the range has two elements, `mid == lo` and the loop never ends. Move to `mid + 1`.
- **Forgetting to check the result:** lower_bound returns an insertion point, which may be n or hold a different value. Check `i < n and a[i] == x`.
- **Binary searching on the answer without a proof of monotonicity:** if a larger value can fail where a smaller one works, the search can return a wrong answer. Write down why "works" is monotone.
- **Comparing floats with `while hi - lo > 1e-9`:** rounding can stop the gap from shrinking. Use a fixed number of iterations.

## In an interview

Binary search appears whenever the input is sorted, the constraints hint at O(log n) or O(n log n), or the question asks for a minimum or maximum value that satisfies a condition, such as a capacity, a speed, a time or a distance.

A strong answer states the invariant before coding, uses one consistent template (half-open, `lo < hi`, `hi = mid`, `lo = mid + 1`), and checks the result after the loop. For answer-space problems, it names the range, the feasibility check, the monotonicity argument and the total cost O(log range × check).

Likely follow-ups:

- **"Find the first and last position of a value."** lower_bound for the first, upper_bound minus one for the last, both O(log n).
- **"What if the array is rotated?"** Find the minimum with the predicate `a[i] <= a[-1]`, then search the correct run. With duplicates, the worst case degrades to O(n).
- **"How would this overflow in Java?"** `lo + hi` exceeds 2³¹ − 1 for very large arrays. Use `lo + (hi - lo) / 2`.

## Practice

1. Using lower_bound and upper_bound, how many values in `[2, 4, 4, 4, 7, 9]` are at least 4 and less than 9?

> [!TIP]
> **Answer:** Values in [4, 9) start at `lower_bound(a, 4) = 1` and end before `lower_bound(a, 9) = 5`, so 5 − 1 = 4 values (4, 4, 4, 7). Two O(log n) searches.

2. Find the integer square root of a non-negative integer n (the largest r with r² ≤ n) without floating point.

> [!TIP]
> **Answer:** "r² > n" is monotone in r: false then true. Use `first_true(0, n + 2, lambda r: r * r > n)` and subtract 1. For n = 26, the first r with r² > 26 is 6, so the answer is 5. O(log n) iterations. Python also has `math.isqrt`.

3. A list of positions of houses along a road is given, and you must place k phone masts at house positions. Maximise the smallest distance between any two masts. Describe the binary search.

> [!TIP]
> **Answer:** Sort the positions. For a candidate distance d, place masts greedily: put one at the first house, then at the next house at least d away, and so on. If you can place k masts, d works. A smaller d also works, so "works" is true-then-false; search for the last d that works, for example `first_true` on "d does not work" minus 1. Each check is O(n), so O(n log range) after an O(n log n) sort.

## Recap

- Think of binary search as finding the boundary between a false region and a true region.
- Keep the invariant: everything before `lo` is false, everything from `hi` on is true. Use `lo, hi = 0, n` and `while lo < hi`.
- lower_bound uses `a[mid] < x`; upper_bound uses `a[mid] <= x`. Together they give first, last and count.
- Python's `bisect_left` and `bisect_right` implement both, with a `key` argument since 3.10.
- In fixed-width languages, compute `mid = lo + (hi - lo) / 2` to avoid overflow.
- Rotated arrays become a boundary search with the predicate `a[i] <= a[-1]` (distinct values).
- Binary search on the answer needs a monotone feasibility check and costs O(log range × check).

## Further reading

- [Python docs: bisect](https://docs.python.org/3/library/bisect.html): `bisect_left`, `bisect_right`, `insort` and the `key` argument, with recipes for searching sorted lists.
- [Nearly All Binary Searches and Mergesorts are Broken (Joshua Bloch, 2006)](https://research.google/blog/extra-extra-read-all-about-it-nearly-all-binary-searches-and-mergesorts-are-broken/): the overflow bug in a widely used library, its link to the binary search in Bentley's *Programming Pearls*, and the safe midpoint fix.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): loop invariants (chapter 2) and binary search exercises with proofs.
- [MIT OCW 6.006 Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): sorted arrays, the set interface and logarithmic search.
