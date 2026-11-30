---
title: "Sliding window"
slug: "07-sliding-window"
number: 7
module: "patterns"
summary: "Fixed and variable windows over arrays and strings, kept valid by counts and an invariant, in linear time."
objectives:
  - "Recognise sliding window problems"
  - "Maintain a window invariant"
  - "Solve longest and shortest subarray problems"
prerequisites: ["04-hash-maps-and-sets", "06-two-pointers"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python docs: collections.Counter and defaultdict"
    url: "https://docs.python.org/3/library/collections.html"
---

## Why this matters

A monitoring service stores one request count per second. You want the busiest 60-second stretch of the last 24 hours. That is 86,400 readings and 86,341 possible windows of 60 seconds.

Summing each window from scratch costs 60 additions per window: about 5.2 million additions. Not terrible, until the window becomes an hour (3,600 readings) and the question runs for every customer. Then it is about 298 million additions per customer.

A sliding window keeps a running sum. Moving the window one second forward adds the new reading and subtracts the one that fell off the back: 2 operations per step, about 172,800 in total, whatever the window size.

The same idea answers harder questions, where the window grows and shrinks: the longest stretch of a string with no repeated character, the shortest run of orders worth at least a target, the smallest part of a log that mentions every service. Each is O(n) once you know what to keep in the window and when it becomes invalid.

## Mental model

Picture a frame laid over the array, with a left edge `L` and a right edge `R`. The frame only ever moves to the right. `R` steps forward to take in a new element. `L` steps forward to let an old element go. You never recompute the whole frame; you update a small summary (a sum, a count map, a set) as elements enter and leave.

```mermaid
flowchart TD
    S["L = 0, empty summary"] --> E["Move R: add a[R] to the summary"]
    E --> V{"Window still valid?"}
    V -->|"no"| SH["Remove a[L] from the summary, move L"]
    SH --> V
    V -->|"yes"| REC["Record the answer for this window"]
    REC --> M{"More input?"}
    M -->|"yes"| E
    M -->|"no"| D[Done]
```

Notice that both edges only move forward. Each element is added once, when `R` reaches it, and removed at most once, when `L` passes it. So the total work is at most 2n summary updates, which is O(n), even though there is a loop inside a loop.

The window is a two-pointer pattern (lesson 06) where the region between the pointers matters, not just the values under them. The **window invariant** is the property every recorded window must satisfy: "sum at least 8", "no repeated letters", "at most 2 distinct values".

There are two kinds of windows:

| Kind | Size | When L moves | Typical questions |
|---|---|---|---|
| Fixed | Always k | Every step once the window is full | Best average over k days, anagram positions, k-second throughput |
| Variable, longest | Grows while valid | Only when the window breaks the rule | Longest substring with a property |
| Variable, shortest | Shrinks while valid | While the window still satisfies the rule | Shortest subarray reaching a target |

## Fixed-size windows

A fixed window of size k is the simplest case. Build the first window, then slide: add the element entering on the right, subtract the one leaving on the left.

```python
def max_window_sum(a: list[int], k: int) -> int:
    """Largest sum of k consecutive values. Time O(n), extra space O(1)."""
    if not 1 <= k <= len(a):
        raise ValueError("need 1 <= k <= len(a)")
    s = sum(a[:k])
    best = s
    for r in range(k, len(a)):
        s += a[r] - a[r - k]          # a[r] enters, a[r - k] leaves
        best = max(best, s)
    return best


assert max_window_sum([4, 2, 1, 7, 8, 1, 2, 8], 3) == 16
assert max_window_sum([-3, -1, -2], 2) == -3
assert max_window_sum([5], 1) == 5
```

```anim
{
  "type": "array",
  "title": "Maximum sum of any 3 consecutive values",
  "frames": [
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 0, "R": 2}, "highlight": [0, 1, 2], "muted": [3, 4, 5, 6, 7], "caption": "First window of size 3: 4 + 2 + 1 = 7. Best so far is 7."},
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 1, "R": 3}, "highlight": [1, 2, 3], "muted": [0, 4, 5, 6, 7], "caption": "Add 7, drop 4. Sum is 10; best is 10."},
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 2, "R": 4}, "highlight": [2, 3, 4], "muted": [0, 1, 5, 6, 7], "caption": "Add 8, drop 2. Sum is 16; best is 16."},
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 3, "R": 5}, "highlight": [3, 4, 5], "muted": [0, 1, 2, 6, 7], "caption": "Add 1, drop 1. Sum is 16; best is 16."},
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 4, "R": 6}, "highlight": [4, 5, 6], "muted": [0, 1, 2, 3, 7], "caption": "Add 2, drop 7. Sum is 11; best is 16."},
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 5, "R": 7}, "highlight": [5, 6, 7], "muted": [0, 1, 2, 3, 4], "caption": "Add 8, drop 8. Sum is 11; best is 16."},
    {"values": [4, 2, 1, 7, 8, 1, 2, 8], "pointers": {"L": 2, "R": 4}, "muted": [0, 1, 5, 6, 7], "done": [2, 3, 4], "caption": "Best window is indices 2 to 4 with sum 16. Each step cost O(1)."}
  ]
}
```

Notice that each frame changes the sum with one addition and one subtraction, no matter how large k is. Fixed windows also work with negative numbers, because the window never has to decide when to shrink.

### Fixed windows with counts

When the question is about which values are inside, not their sum, the summary becomes a count map. To find every position where a rearrangement of a short pattern appears in a text (an anagram search), slide a window of the pattern's length and compare counts.

```python
from collections import Counter


def anagram_starts(text: str, pattern: str) -> list[int]:
    """Start indices where some rearrangement of pattern occurs.

    Time O(n) for a fixed alphabet (each Counter comparison is O(alphabet)).
    Extra space O(alphabet).
    """
    k = len(pattern)
    if k == 0 or k > len(text):
        return []
    need = Counter(pattern)
    window = Counter(text[:k])
    out = [0] if window == need else []
    for r in range(k, len(text)):
        window[text[r]] += 1
        window[text[r - k]] -= 1
        if window[text[r - k]] == 0:
            del window[text[r - k]]   # keep zero counts out so == works
        if window == need:
            out.append(r - k + 1)
    return out


assert anagram_starts("cbaebabacd", "abc") == [0, 6]
assert anagram_starts("abab", "ab") == [0, 1, 2]
assert anagram_starts("a", "ab") == []
```

Deleting zero counts matters: on Python versions before 3.10, `Counter` equality treats a missing key and a zero count as different. Deleting them keeps the comparison correct everywhere.

### Choosing the summary

The summary is whatever lets you answer the question for the current window in O(1) or close to it, and update it in O(1) when one element enters or leaves. Some aggregates are easy and some are not:

- **Sum, count, average.** Add on enter, subtract on leave. O(1).
- **Counts per value.** Increment on enter, decrement on leave, delete at zero. O(1) per update, and `len(count)` gives the number of distinct values.
- **Maximum or minimum.** Easy to update on enter, impossible to update on leave: when the current maximum falls off the back, you do not know the second largest. A monotonic deque (lesson 13) solves this in O(n) total.
- **Median.** Needs two heaps with lazy deletion, or a sorted container. Each update is O(log k).

If you cannot name an O(1) or O(log k) update for your summary, the window pattern may still apply, but the summary is the part that needs more thought.

## Variable windows: longest valid stretch

For "longest" questions, grow `R` every step. When the new element breaks the rule, move `L` until the rule holds again. Then record the window length.

### Longest stretch without a repeated character

The rule is "no character appears twice". Store the last index where each character was seen. When `s[R]` was seen inside the current window, the window must start after that earlier copy.

```python
def longest_unique(s: str) -> int:
    """Length of the longest substring with no repeated character.

    Time O(n), extra space O(min(n, alphabet)).
    """
    last = {}
    lo = 0
    best = 0
    for r, ch in enumerate(s):
        if ch in last and last[ch] >= lo:
            lo = last[ch] + 1          # jump past the earlier copy
        last[ch] = r
        best = max(best, r - lo + 1)
    return best


assert longest_unique("cabbage") == 4      # "bage"
assert longest_unique("") == 0
assert longest_unique("aaaa") == 1
assert longest_unique("abcdef") == 6
```

```anim
{
  "type": "array",
  "title": "Longest stretch without a repeated letter",
  "frames": [
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 0, "R": 0}, "caption": "Find the longest stretch with no repeated letter. The window starts empty at index 0."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 0, "R": 0}, "highlight": [0], "muted": [1, 2, 3, 4, 5, 6], "caption": "Add 'c', which is new. Window length 1, best 1."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 0, "R": 1}, "highlight": [0, 1], "muted": [2, 3, 4, 5, 6], "caption": "Add 'a', which is new. Window length 2, best 2."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 0, "R": 2}, "highlight": [0, 1, 2], "muted": [3, 4, 5, 6], "caption": "Add 'b', which is new. Window length 3, best 3."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 3, "R": 3}, "highlight": [3], "muted": [0, 1, 2, 4, 5, 6], "caption": "'b' repeats inside the window. Jump L past its last index 2. Window length 1, best 3."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 3, "R": 4}, "highlight": [3, 4], "muted": [0, 1, 2, 5, 6], "caption": "'a' was seen at 1, but that is left of L, so ignore it. Window length 2, best 3."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 3, "R": 5}, "highlight": [3, 4, 5], "muted": [0, 1, 2, 6], "caption": "Add 'g', which is new. Window length 3, best 3."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 3, "R": 6}, "highlight": [3, 4, 5, 6], "muted": [0, 1, 2], "caption": "Add 'e', which is new. Window length 4, best 4."},
    {"values": ["c", "a", "b", "b", "a", "g", "e"], "pointers": {"L": 3, "R": 6}, "muted": [0, 1, 2], "done": [3, 4, 5, 6], "caption": "Longest window is 'bage', length 4. L and R each moved at most n times."}
  ]
}
```

Notice frame six. The letter `a` was seen at index 1, but `L` is already at 3, so that old copy is outside the window and must be ignored. Forgetting the check `last[ch] >= lo` would move `L` backwards and produce wrong lengths.

### At most k distinct values

A common variant: the longest stretch containing at most k distinct values (for example, the longest run of a fruit-picking row using at most two baskets, one kind of fruit per basket). Now the summary is a count per value, and `L` moves one step at a time until the number of distinct values drops back to k.

```python
from collections import defaultdict


def longest_at_most_k_distinct(a: list, k: int) -> int:
    """Longest subarray with at most k distinct values. Time O(n), space O(k)."""
    count = defaultdict(int)
    lo = 0
    best = 0
    for r, x in enumerate(a):
        count[x] += 1
        while len(count) > k:          # invalid: shrink from the left
            count[a[lo]] -= 1
            if count[a[lo]] == 0:
                del count[a[lo]]
            lo += 1
        best = max(best, r - lo + 1)
    return best


assert longest_at_most_k_distinct([1, 2, 1, 2, 3, 3, 3, 2], 2) == 5
assert longest_at_most_k_distinct([], 2) == 0
assert longest_at_most_k_distinct([7, 7, 7], 0) == 0
```

The inner `while` looks like it makes this O(n²). It does not. `lo` only increases, and it can increase at most n times over the whole run, so the inner loop does at most n iterations in total. This is called **amortised** analysis: the cost is spread over all steps of the outer loop.

## Variable windows: shortest valid stretch

For "shortest" questions, flip the logic. Grow `R` until the window becomes valid. Then, while it is still valid, record its length and shrink from the left to look for something shorter.

### Shortest subarray with sum at least a target

All values are positive. Find the length of the shortest contiguous run whose sum is at least `target`.

```python
def shortest_at_least(a: list[int], target: int) -> int:
    """Shortest subarray with sum >= target, values all positive. 0 if none.

    Time O(n), extra space O(1).
    """
    lo = 0
    s = 0
    best = len(a) + 1
    for r, x in enumerate(a):
        s += x
        while s >= target:             # valid: record, then try shorter
            best = min(best, r - lo + 1)
            s -= a[lo]
            lo += 1
    return best if best <= len(a) else 0


assert shortest_at_least([3, 1, 2, 5, 1, 1, 4], 8) == 3
assert shortest_at_least([1, 1, 1], 10) == 0
assert shortest_at_least([10], 10) == 1
```

```anim
{
  "type": "array",
  "title": "Shortest window with sum at least 8",
  "frames": [
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 0, "R": 0}, "caption": "All values are positive. Find the shortest window with sum at least 8."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 0, "R": 0}, "highlight": [0], "muted": [1, 2, 3, 4, 5, 6], "caption": "Add 3. Sum is 3, still below 8. Grow R."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 0, "R": 1}, "highlight": [0, 1], "muted": [2, 3, 4, 5, 6], "caption": "Add 1. Sum is 4, still below 8. Grow R."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 0, "R": 2}, "highlight": [0, 1, 2], "muted": [3, 4, 5, 6], "caption": "Add 2. Sum is 6, still below 8. Grow R."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 2, "R": 3}, "highlight": [2, 3], "muted": [0, 1, 4, 5, 6], "caption": "Add 5. Sum reached 8 or more, so record length and shrink. Now L=2, sum 7, best 3."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 3, "R": 4}, "highlight": [3, 4], "muted": [0, 1, 2, 5, 6], "caption": "Add 1. Sum reached 8 or more, so record length and shrink. Now L=3, sum 6, best 3."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 3, "R": 5}, "highlight": [3, 4, 5], "muted": [0, 1, 2, 6], "caption": "Add 1. Sum is 7, still below 8. Grow R."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 4, "R": 6}, "highlight": [4, 5, 6], "muted": [0, 1, 2, 3], "caption": "Add 4. Sum reached 8 or more, so record length and shrink. Now L=4, sum 6, best 3."},
    {"values": [3, 1, 2, 5, 1, 1, 4], "pointers": {"L": 1, "R": 3}, "muted": [0, 4, 5, 6], "done": [1, 2, 3], "caption": "Shortest window is indices 1 to 3, length 3."}
  ]
}
```

Notice that the shortest window, `[1, 2, 5]`, is recorded during a shrink, and only appears briefly: by the end of that step `L` has already moved past it. That is why the answer is recorded inside the loop, not after it.

### Why positive values matter

The shrink rule says "if the window is valid, dropping the leftmost element is worth trying". That rests on monotonicity: with positive values, growing the window can only raise the sum, and shrinking can only lower it. So once the sum drops below the target, no shorter window ending at `R` can work, and `L` never needs to move back.

With negative values, that breaks. In `[5, -10, 6]` with target 6, the window `[5, -10, 6]` has sum 1, but the shorter window `[6]` has sum 6. Shrinking increased the sum. No rule tells you which edge to move, so the window cannot be used. Lesson 08 solves sum questions with negative values using prefix sums and a hash map.

```mermaid
flowchart TD
    Q["Subarray question"] --> F{"Fixed length k?"}
    F -->|"yes"| W1["Fixed window: works with any values"]
    F -->|"no"| M{"Does shrinking always help or always hurt?"}
    M -->|"yes, monotone"| W2["Variable window, O(n)"]
    M -->|"no, e.g. negative values"| P["Prefix sums plus hash map, lesson 08"]
```

Notice that the decisive question is monotonicity, not the data type. A count of distinct values is monotone (a bigger window never has fewer distinct values), so it works even though the values are not numbers.

### Exactly k: subtract two "at most" answers

"Count the subarrays with exactly k distinct values" is not monotone: a window can have too few, then exactly k, then too many. But "at most k" is monotone. So count both and subtract:

```python
def count_at_most_k_distinct(a: list, k: int) -> int:
    """Number of subarrays with at most k distinct values. O(n) time, O(k) space."""
    if k < 0:
        return 0
    count = defaultdict(int)
    lo = 0
    total = 0
    for r, x in enumerate(a):
        count[x] += 1
        while len(count) > k:
            count[a[lo]] -= 1
            if count[a[lo]] == 0:
                del count[a[lo]]
            lo += 1
        total += r - lo + 1            # every window ending at r and starting in [lo, r]
    return total


def count_exactly_k_distinct(a: list, k: int) -> int:
    return count_at_most_k_distinct(a, k) - count_at_most_k_distinct(a, k - 1)


assert count_exactly_k_distinct([1, 2, 1, 2, 3], 2) == 7
assert count_exactly_k_distinct([1, 1, 1], 1) == 6
```

The line `total += r - lo + 1` counts windows, not just the longest one: if `[lo, r]` is valid, so is every window that starts later and ends at `r`.

## Worked example

**Problem.** A log line is a string of service codes, one letter each. Given the log `"ADOBECODEBANC"` and the set of codes you need, `"ABC"`, find the shortest stretch of the log that contains every needed code at least once. This is the classic minimum window substring problem.

**Step 1: brute force.** Try every start and every end, and check each stretch. There are about n² / 2 stretches, and checking one costs up to O(n), so O(n³). For a 10,000-character log that is around 10¹² character checks.

**Step 2: pick the window type.** "Shortest stretch that satisfies a rule" is a shortest-window problem. The rule "contains every needed code" is monotone: adding characters never removes a code. So grow `R` until valid, then shrink `L` while still valid.

**Step 3: choose the summary.** Keep `need`, a count of each required code, and `missing`, the number of required characters not yet covered. A window is valid when `missing == 0`. Updating `missing` costs O(1) per character, so validity checks are O(1).

**Step 4: trace it.** Indices in `ADOBECODEBANC`: A0 D1 O2 B3 E4 C5 O6 D7 E8 B9 A10 N11 C12.

- `R` = 0 to 5: A, B and C enter. At `R` = 5, `missing` hits 0. Window `ADOBEC`, length 6. Record it.
- Shrink: removing A at index 0 makes A missing again. Stop with `L` = 1.
- `R` = 6 to 9: O, D, E, B enter. A is still missing.
- `R` = 10: A enters. Valid again: window from 1 to 10, length 10. Shrink: D, O, B (index 3; another B is at 9, so still covered), E, C... removing C at index 5 makes C missing. The best seen in this phase is from 5 to 10, `CODEBA`, length 6, which ties but does not beat 6.
- `R` = 11: N enters. Still missing C.
- `R` = 12: C enters. Valid: window from 6 to 12. Shrink past O, D, E: window from 9 to 12, `BANC`, length 4. Record it. Removing B at 9 makes B missing. Stop.

Answer: `BANC`, length 4.

```python
from collections import Counter


def min_window(log: str, codes: str) -> str:
    """Shortest substring of log containing every char of codes (with multiplicity).

    Time O(len(log) + len(codes)), extra space O(alphabet).
    """
    if not codes:
        return ""
    need = Counter(codes)
    missing = len(codes)
    lo = 0
    best = (0, len(log) + 1)                # (start, length)
    for r, ch in enumerate(log):
        if need[ch] > 0:
            missing -= 1
        need[ch] -= 1                       # negative means a surplus copy
        while missing == 0:
            if r - lo + 1 < best[1]:
                best = (lo, r - lo + 1)
            need[log[lo]] += 1
            if need[log[lo]] > 0:
                missing += 1                # removed a needed copy
            lo += 1
    start, length = best
    return log[start:start + length] if length <= len(log) else ""


assert min_window("ADOBECODEBANC", "ABC") == "BANC"
assert min_window("AA", "AA") == "AA"
assert min_window("A", "AA") == ""
```

**Step 5: complexity.** Each character enters once and leaves at most once: O(n + m) time for a log of length n and a code list of length m. The count map holds at most one entry per distinct character, so O(alphabet) space. For a 10,000-character log that is about 20,000 updates instead of 10¹².

```mermaid
flowchart LR
    G["Grow R until missing = 0"] --> R1["Record window if shorter"]
    R1 --> S["Shrink L by one"]
    S --> C{"missing still 0?"}
    C -->|"yes"| R1
    C -->|"no"| G
```

Notice that the answer is checked at the top of every shrink step, while the window is still valid.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Recompute each window | Simple, works for any aggregate | O(n·k) time | k is tiny or the aggregate cannot be updated incrementally |
| Fixed window with running summary | O(n) time, works with negative values | Needs an aggregate you can update in O(1) (sum, counts) | The window length is given |
| Variable window | O(n) time, O(alphabet) or O(k) space | Requires a monotone rule | Longest or shortest stretch with a monotone property |
| Prefix sums plus hash map (lesson 08) | Handles negative values, counts exact sums | O(n) extra memory | Sum questions with negative numbers |
| Monotonic deque (lesson 13) | Window max or min in O(n) | More complex state | You need the max or min of every window |

Failure modes:

- **Non-monotone rules.** A variable window on data with negative values gives wrong answers with no error. Check monotonicity before you write the loop.
- **Aggregates you cannot undo.** A running sum can subtract the leaving element. A running maximum cannot: when the max leaves, you do not know the next one. Use a monotonic deque or a heap instead.
- **Stale entries in a last-seen map.** Positions left of `L` are outside the window. Always compare with `L` before moving it.
- **Recording at the wrong moment.** For shortest windows, record inside the shrink loop. For longest windows, record after the shrink loop.

## Common mistakes

- **Using a variable window when values can be negative:** shrinking can raise the sum, so you skip valid answers. Use prefix sums with a hash map instead.
- **Moving L backwards with a last-seen index:** `lo = last[ch] + 1` without the `last[ch] >= lo` check can move the window left and count repeated characters. Take the maximum or check first.
- **Leaving zero counts in the map:** `len(count)` then over-counts distinct values, and equality checks may fail. Delete a key when its count reaches zero.
- **Recomputing the summary inside the loop:** calling `sum(a[lo:r+1])` or `len(set(...))` each step makes the solution O(n·k) or O(n²). Update the summary incrementally.
- **Assuming the inner while loop is quadratic:** it is not if `L` only moves forward. Say "each element enters and leaves once" when you state the complexity.
- **Off-by-one window length:** the window from `lo` to `r` inclusive has `r - lo + 1` elements.

## In an interview

Sliding window problems usually say "contiguous", "substring" or "subarray", together with "longest", "shortest", "at most" or "of length k". A brute-force answer is O(n²) or O(n³); the interviewer wants O(n).

A strong answer states the window type (fixed, longest, shortest), the summary you keep, the validity rule and why it is monotone, and when you record the answer. Then it gives O(n) time with the "each element enters and leaves once" argument, and the space for the summary.

Likely follow-ups:

- **"What if the values can be negative?"** The shrink rule is no longer monotone, so the variable window fails. Use prefix sums with a hash map for exact sums, or a monotonic deque over prefix sums for "at least k".
- **"Count subarrays with exactly k distinct values."** Exactly k is not monotone, but at most k is. Answer = atMost(k) − atMost(k − 1).
- **"What is the space complexity?"** The count map holds at most one entry per distinct value in the window: O(k) or O(alphabet), not O(n) in general.

## Practice

1. Given daily temperatures and a window length k, return the average of every k-day window. For `[2, 4, 6, 8]` and k = 2 the answer is `[3.0, 5.0, 7.0]`.

> [!TIP]
> **Answer:** Fixed window. Compute the first sum, then for each new day add the entering value and subtract the leaving one, appending `s / k` each time. O(n) time, O(1) extra space besides the output list.

2. A string of uppercase letters and an integer k are given. You may replace up to k letters. What is the longest stretch you can turn into a single repeated letter? For `"AABABBA"` with k = 1 the answer is 4.

> [!TIP]
> **Answer:** Variable window with a count per letter and the highest count seen in the window. Let `max_count` be the highest count in the window (recompute it from the 26 counts, O(26) per step). A window is valid when `length − max_count <= k`, because the other letters are the ones to replace. Grow `R`; while the window is invalid, drop `s[L]` from the counts and move `L`. Record `r − lo + 1` after the shrink. For `AABABBA`, the best stretches are `AABA` (replace the B) and `BABB` (replace the A), length 4. O(26·n) = O(n) time, O(26) space.

3. Run `shortest_at_least` on `[3, -2, 4]` with target 4. What does it return, what is the right answer, and why does the loop go wrong?

> [!TIP]
> **Answer:** At `R` = 2 the window `[3, -2, 4]` sums to 5, so the loop records length 3, removes 3 (sum 2, invalid) and stops. It returns 3. The right answer is 1: `[4]` alone reaches the target. Removing 3 lowered the sum, but removing −2 next would have raised it again. With a negative value inside, shrinking is not monotone, so "stop shrinking once invalid" skips valid windows.

## Recap

- A sliding window keeps a summary of a contiguous range and updates it as elements enter on the right and leave on the left.
- Fixed windows work for any values; slide by adding one element and removing one.
- Variable windows need a monotone validity rule: positive sums, distinct counts, coverage of required characters.
- For longest windows, record after shrinking; for shortest windows, record while shrinking.
- Each element enters once and leaves at most once, so the nested loop is O(n) amortised.
- "Exactly k" equals "at most k" minus "at most k − 1".
- Negative values break the variable window; use prefix sums instead.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 16 on amortised analysis, the tool behind the "each element enters and leaves once" argument.
- [MIT OCW 6.006 Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on arrays, hashing and amortised cost.
- [Python docs: collections](https://docs.python.org/3/library/collections.html): `Counter` and `defaultdict`, the count maps used in this lesson, including how `Counter` equality works.
- [Python docs: mapping types (dict)](https://docs.python.org/3/builtins/stdtypes.html#typesmapping): the dictionary operations the window summary relies on.
