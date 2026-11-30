---
title: "Intervals and greedy algorithms"
slug: "15-intervals-and-greedy"
number: 15
module: "linear-structures"
summary: "Sorting intervals, merging and inserting, scheduling by earliest finish, counting rooms with a heap, and proving a greedy choice with an exchange argument."
objectives:
  - "Merge and insert intervals"
  - "Solve scheduling problems greedily"
  - "Argue when greedy is correct"
prerequisites: ["10-sorting", "14-heaps-and-priority-queues"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.046J Design and Analysis of Algorithms, Spring 2015"
    url: "https://ocw.mit.edu/courses/6-046j-design-and-analysis-of-algorithms-spring-2015/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python docs: heapq"
    url: "https://docs.python.org/3/library/heapq.html"
---

## Why this matters

A calendar service needs to show a user's busy time for the day. The user has 10,000 calendar entries pulled from several sources, many overlapping: a meeting from 9:00 to 10:00, a focus block from 9:30 to 11:00, a duplicate of the same meeting from another calendar. The screen should show a few clean blocks, not 10,000 boxes.

Checking every pair of entries for overlap is about 10,000 × 10,000 / 2 = 50 million comparisons, and it still leaves you to chain overlapping pairs together. Sorting by start time first costs about n log₂ n ≈ 10,000 × 14 = 140,000 comparisons, after which a single left-to-right pass merges everything, because overlapping entries are now next to each other.

Interval problems are everywhere: meeting rooms, CPU reservations, ad slots, IP ranges, genome segments, video ad breaks. Most of them fall to the same two moves: **sort**, then make a **greedy** choice in one pass. The hard part is not the code. It is knowing *which* greedy choice is correct, and being able to argue why. This lesson ends with that argument.

## Mental model

Picture each interval as a bar on a timeline. Unsorted, the bars are scattered and any bar might overlap any other. Sorted by start, the bars line up left to right, and a bar can only overlap the run of bars just before it.

```mermaid
flowchart LR
    U["unsorted intervals"] --> S["sort by start or by end"]
    S --> P["one pass, left to right"]
    P --> D{"overlaps what I kept?"}
    D -->|"yes"| M["extend, skip or count"]
    D -->|"no"| N["start a new block"]
```

Notice that the loop never looks back further than "what I kept". That is the greedy idea: at each step, make the choice that looks best right now, never undo it, and move on. Greedy algorithms are fast and short. They are also often wrong, so every greedy algorithm needs a reason it is right.

**Conventions in this lesson.** An interval `[s, e]` is half-open: it includes s and excludes e, like a meeting from 9:00 to 10:00 that does not clash with one starting at 10:00. Two half-open intervals overlap when `a_start < b_end and b_start < a_end`. Some problems treat touching intervals as overlapping; read the statement and adjust `<` to `<=`.

## Merging and inserting intervals

### Merge overlapping intervals

Sort by start. Keep a list of merged intervals. For each interval, if it starts before (or exactly when) the last merged interval ends, extend that interval's end. Otherwise, it begins a new merged interval.

```python
def merge(intervals):
    """Merge overlapping or touching intervals.
    Time O(n log n) for the sort, then O(n). Space O(n) for the sorted copy and output."""
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)   # max: the new one might sit inside
        else:
            out.append([s, e])
    return out


assert merge([[8, 10], [1, 3], [15, 18], [2, 6], [9, 12], [17, 20]]) == [[1, 6], [8, 12], [15, 20]]
assert merge([[1, 10], [2, 3]]) == [[1, 10]]          # contained interval
assert merge([[1, 2], [2, 3]]) == [[1, 3]]            # touching intervals join
assert merge([]) == []
```

The table below was filled by running this function and recording each decision.

```anim
{
  "type": "table",
  "title": "Merging intervals after sorting by start",
  "columns": ["interval", "decision", "merged so far"],
  "interval": 2000,
  "frames": [
    {"rows": [["[1,3]", "?", ""], ["[2,6]", "?", ""], ["[8,10]", "?", ""], ["[9,12]", "?", ""], ["[15,18]", "?", ""], ["[17,20]", "?", ""]], "caption": "Sort by start. Unsorted input was [8,10] [1,3] [15,18] [2,6] [9,12] [17,20]."},
    {"rows": [["[1,3]", "gap: start new", "[1,3]"], ["[2,6]", "?", ""], ["[8,10]", "?", ""], ["[9,12]", "?", ""], ["[15,18]", "?", ""], ["[17,20]", "?", ""]], "highlightRows": [0], "caption": "The first interval always starts a new merged interval."},
    {"rows": [["[1,3]", "gap: start new", "[1,3]"], ["[2,6]", "overlap: extend end to 6", "[1,6]"], ["[8,10]", "?", ""], ["[9,12]", "?", ""], ["[15,18]", "?", ""], ["[17,20]", "?", ""]], "highlightRows": [1], "caption": "[2,6] starts at or before 3, so extend the last merged interval."},
    {"rows": [["[1,3]", "gap: start new", "[1,3]"], ["[2,6]", "overlap: extend end to 6", "[1,6]"], ["[8,10]", "gap: start new", "[1,6] [8,10]"], ["[9,12]", "?", ""], ["[15,18]", "?", ""], ["[17,20]", "?", ""]], "highlightRows": [2], "caption": "[8,10] starts after the last end, so start a new merged interval."},
    {"rows": [["[1,3]", "gap: start new", "[1,3]"], ["[2,6]", "overlap: extend end to 6", "[1,6]"], ["[8,10]", "gap: start new", "[1,6] [8,10]"], ["[9,12]", "overlap: extend end to 12", "[1,6] [8,12]"], ["[15,18]", "?", ""], ["[17,20]", "?", ""]], "highlightRows": [3], "caption": "[9,12] starts at or before 10, so extend the last merged interval."},
    {"rows": [["[1,3]", "gap: start new", "[1,3]"], ["[2,6]", "overlap: extend end to 6", "[1,6]"], ["[8,10]", "gap: start new", "[1,6] [8,10]"], ["[9,12]", "overlap: extend end to 12", "[1,6] [8,12]"], ["[15,18]", "gap: start new", "[1,6] [8,12] [15,18]"], ["[17,20]", "?", ""]], "highlightRows": [4], "caption": "[15,18] starts after the last end, so start a new merged interval."},
    {"rows": [["[1,3]", "gap: start new", "[1,3]"], ["[2,6]", "overlap: extend end to 6", "[1,6]"], ["[8,10]", "gap: start new", "[1,6] [8,10]"], ["[9,12]", "overlap: extend end to 12", "[1,6] [8,12]"], ["[15,18]", "gap: start new", "[1,6] [8,12] [15,18]"], ["[17,20]", "overlap: extend end to 20", "[1,6] [8,12] [15,20]"]], "highlightRows": [5], "caption": "[17,20] overlaps [15,18]. Result: [1,6] [8,12] [15,20]."}
  ]
}
```

Notice two details. First, the `max` in the extend step: `[1, 10]` followed by `[2, 3]` must stay `[1, 10]`, not shrink to `[1, 3]`. Second, this version joins touching intervals (`s <= end`), which is what a busy-time display wants. Change it to `s < end` if touching intervals must stay separate.

Why is one pass enough after sorting? Once an interval starts after the current block ends, every later interval starts even later, so none of them can reach back into the closed block.

### Insert into a sorted, merged list

If the list is already sorted and non-overlapping, you can insert one new interval in O(n) without sorting again. Walk the list in three phases: copy intervals that end before the new one starts, absorb every interval that overlaps it, then copy the rest.

```python
def insert(intervals, new):
    """intervals: sorted, non-overlapping. Time O(n). Space O(n) for the output."""
    s, e = new
    out, i, n = [], 0, len(intervals)
    while i < n and intervals[i][1] < s:          # entirely before
        out.append(intervals[i])
        i += 1
    while i < n and intervals[i][0] <= e:         # overlaps: absorb
        s, e = min(s, intervals[i][0]), max(e, intervals[i][1])
        i += 1
    out.append([s, e])
    out.extend(intervals[i:])                     # entirely after
    return out


assert insert([[1, 2], [3, 5], [6, 7], [8, 10], [12, 16]], [4, 8]) == [[1, 2], [3, 10], [12, 16]]
assert insert([], [5, 7]) == [[5, 7]]
assert insert([[1, 5]], [6, 8]) == [[1, 5], [6, 8]]
```

## Greedy scheduling and the exchange argument

**Problem.** One room, many talk requests. Each talk has a start and an end. Pick the largest number of talks that do not overlap.

### Three greedy rules, two of them wrong

Several rules sound reasonable. Here is what happens when you test them.

| Greedy rule | Counterexample | Greedy picks | Best possible |
|---|---|---|---|
| Earliest start first | `[0,10] [1,2] [3,4]` | 1 talk: `[0,10]` | 2 talks |
| Shortest talk first | `[1,5] [4,7] [6,10]` | 1 talk: `[4,7]` | 2 talks |
| Earliest **finish** first | none exists | optimal | optimal |

Notice that a single small counterexample kills a greedy rule. When you design a greedy algorithm, spend two minutes trying to break it with three or four intervals before writing any code.

### Earliest finish first

Sort talks by end time. Walk through them, keeping a talk whenever it starts at or after the end of the last talk you kept.

```python
from itertools import combinations


def max_non_overlapping(talks):
    """talks: list of (start, end), half-open. Returns the chosen talks.
    Time O(n log n) for the sort. Space O(n) for the sorted copy."""
    chosen, free_at = [], float("-inf")
    for s, e in sorted(talks, key=lambda t: t[1]):
        if s >= free_at:
            chosen.append((s, e))
            free_at = e
    return chosen


def brute_force_max(talks):
    """Reference answer: try every subset. Time O(2^n * n log n)."""
    for r in range(len(talks), 0, -1):
        for c in combinations(talks, r):
            cs = sorted(c)
            if all(cs[i][1] <= cs[i + 1][0] for i in range(r - 1)):
                return r
    return 0


talks = [(1, 4), (3, 5), (0, 6), (5, 7), (3, 9), (5, 9), (6, 10), (8, 11)]
assert max_non_overlapping(talks) == [(1, 4), (5, 7), (8, 11)]
assert len(max_non_overlapping(talks)) == brute_force_max(talks) == 3

import random
rng = random.Random(15)
for _ in range(300):
    ts = []
    for _ in range(rng.randint(0, 9)):
        s = rng.randint(0, 20)
        ts.append((s, s + rng.randint(1, 8)))
    assert len(max_non_overlapping(ts)) == brute_force_max(ts)
```

Here it is on eight talks, labelled A to H. The rows are in end-time order, the order the algorithm visits them.

```anim
{
  "type": "table",
  "title": "Earliest finish first, sorted by end time",
  "columns": ["talk", "time", "decision", "kept"],
  "interval": 1800,
  "frames": [
    {"rows": [["A", "1-4", "keep", "A"]], "highlightRows": [0], "caption": "A starts at 1, after the last end. Keep it; free at 4."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"]], "highlightRows": [1], "caption": "B starts at 3, before 4. It clashes: skip."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"], ["C", "0-6", "skip", "A"]], "highlightRows": [2], "caption": "C starts at 0, before 4. It clashes: skip."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"], ["C", "0-6", "skip", "A"], ["D", "5-7", "keep", "A D"]], "highlightRows": [3], "caption": "D starts at 5, after the last end. Keep it; free at 7."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"], ["C", "0-6", "skip", "A"], ["D", "5-7", "keep", "A D"], ["E", "3-9", "skip", "A D"]], "highlightRows": [4], "caption": "E starts at 3, before 7. It clashes: skip."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"], ["C", "0-6", "skip", "A"], ["D", "5-7", "keep", "A D"], ["E", "3-9", "skip", "A D"], ["F", "5-9", "skip", "A D"]], "highlightRows": [5], "caption": "F starts at 5, before 7. It clashes: skip."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"], ["C", "0-6", "skip", "A"], ["D", "5-7", "keep", "A D"], ["E", "3-9", "skip", "A D"], ["F", "5-9", "skip", "A D"], ["G", "6-10", "skip", "A D"]], "highlightRows": [6], "caption": "G starts at 6, before 7. It clashes: skip."},
    {"rows": [["A", "1-4", "keep", "A"], ["B", "3-5", "skip", "A"], ["C", "0-6", "skip", "A"], ["D", "5-7", "keep", "A D"], ["E", "3-9", "skip", "A D"], ["F", "5-9", "skip", "A D"], ["G", "6-10", "skip", "A D"], ["H", "8-11", "keep", "A D H"]], "highlightRows": [7], "caption": "H starts at 8, after 7: keep. Greedy keeps A, D, H, and brute force confirms 3 is the maximum."}
  ]
}
```

Notice that greedy never reconsiders a choice. B, C, E, F and G are skipped the moment they clash with the last kept talk, and the final answer of 3 matches the brute force, which tried all 256 subsets.

### Why earliest finish is correct: the exchange argument

Testing on random inputs builds confidence, but it is not a proof. The standard proof technique for greedy algorithms is the **exchange argument**: take any optimal solution, and show you can swap its first choice for the greedy choice without making it worse. Then the greedy choice is safe, and the same reasoning repeats on what is left.

```mermaid
flowchart TD
    O["any optimal schedule O, sorted by end"] --> F["first talk in O: o1"]
    F --> G["greedy's first talk g1 ends no later than o1"]
    G --> X["swap: O' = O minus o1 plus g1"]
    X --> V["O' has no clashes and the same size"]
    V --> R["so some optimal schedule starts with g1"]
    R --> I["repeat on talks starting after g1 ends"]
```

Here is the argument in full.

1. **Setup.** Let g1 be the talk with the earliest end time overall; greedy picks it first. Let O be any optimal schedule, with its talks sorted by end time, o1, o2, ..., ok.
2. **Compare.** g1 ends no later than any talk, so `end(g1) <= end(o1)`.
3. **Exchange.** Build O' by replacing o1 with g1. Does O' have a clash? Talk o2 starts at or after `end(o1)`, because O has no clashes. And `end(o1) >= end(g1)`. So o2 starts at or after `end(g1)`, and g1 cannot clash with o2 or any later talk. O' is valid and has k talks, so O' is also optimal.
4. **Conclude the step.** There is an optimal schedule that contains g1. The greedy first choice is never a mistake.
5. **Repeat.** After choosing g1, the remaining problem is the same problem on the talks that start at or after `end(g1)`. By the same argument, greedy's next choice is also safe, and so on. By induction on the number of choices, greedy finds a schedule of the optimal size.

**Worked through on the talks above.** Suppose someone proposes the optimal schedule O = {B (3–5), D (5–7), H (8–11)}. Greedy's first pick is A (1–4), which ends at 4, no later than B's end of 5. Swap B for A: O' = {A, D, H}. D starts at 5, which is after A ends at 4, so there is no clash, and O' still has 3 talks. Now look at what is left after A, the talks starting at or after 4: D, F, G and H. Greedy picks D (ends at 7), which is already O's next talk, so there is nothing to swap. After D, only H starts at or after 7, and greedy takes it. Greedy's answer {A, D, H} is exactly O'.

Notice where the proof used the rule. Step 3 needed `end(g1) <= end(o1)`. "Earliest start" or "shortest" do not give you that inequality, and that is precisely where their counterexamples break.

### When greedy fails

Greedy is not a universal tool. Making change for 6 with coins of 1, 3 and 4: greedy takes the largest coin that fits, 4, then 1 and 1, for 3 coins. The optimum is 3 + 3, 2 coins. The exchange argument fails because swapping the greedy coin into an optimal solution can make it worse. Problems like this need dynamic programming, covered in module 6.

## Counting rooms with a heap

**Problem.** Given meetings, find the minimum number of rooms so that no two meetings in the same room overlap.

Sort meetings by start. Keep a min-heap of end times, one per room in use. For each meeting, if the earliest-ending room is free by its start, reuse that room (pop its end time). Then push the new meeting's end time. The heap's largest size is the answer.

```python
import heapq


def min_rooms(meetings):
    """Time O(n log n): sort plus one push and at most one pop per meeting.
    Space O(n) for the heap in the worst case."""
    ends, best = [], 0
    for s, e in sorted(meetings):
        if ends and ends[0] <= s:
            heapq.heappop(ends)            # that room is free again
        heapq.heappush(ends, e)
        best = max(best, len(ends))
    return best


def min_rooms_sweep(meetings):
    """Same answer by counting: +1 at each start, -1 at each end. Time O(n log n). Space O(n)."""
    events = sorted([(s, 1) for s, _ in meetings] + [(e, -1) for _, e in meetings])
    cur = best = 0
    for _, d in events:                    # (t, -1) sorts before (t, 1): ends free rooms first
        cur += d
        best = max(best, cur)
    return best


ms = [(0, 30), (5, 10), (15, 20), (10, 25), (25, 35), (32, 40)]
assert min_rooms(ms) == min_rooms_sweep(ms) == 3
assert min_rooms([(1, 5), (5, 10)]) == 1        # touching meetings share a room
assert min_rooms([]) == 0
```

```anim
{
  "type": "array",
  "title": "Meeting rooms: a min-heap of end times",
  "caption": "Values are the heap's array; index 0 is the earliest end time.",
  "interval": 1900,
  "frames": [
    {"values": [30], "pointers": {"min": 0}, "highlight": [0], "caption": "(0,30): first meeting opens room 1. Push end 30."},
    {"values": [10, 30], "pointers": {"min": 0}, "highlight": [0], "caption": "(5,10): earliest end is not free yet. Open room 2."},
    {"values": [25, 30], "pointers": {"min": 0}, "highlight": [0], "caption": "(10,25): a room freed at 10 is reused. Push end 25."},
    {"values": [20, 30, 25], "pointers": {"min": 0}, "highlight": [0], "caption": "(15,20): earliest end is not free yet. Open room 3."},
    {"values": [25, 30, 35], "pointers": {"min": 0}, "highlight": [2], "caption": "(25,35): a room freed at 20 is reused. Push end 35."},
    {"values": [30, 35, 40], "pointers": {"min": 0}, "highlight": [2], "caption": "(32,40) reuses the room freed at 25. Peak heap size 3 means 3 rooms."}
  ]
}
```

Notice that `heap[0]` is always the room that frees up soonest, so it is the only room worth checking. If that room is still busy, every room is busy, and a new one is needed. The heap peaks at 3 end times, so 3 rooms are enough, and they are also necessary: from 15 to 20, the meetings (0, 30), (10, 25) and (15, 20) all run at once.

The sweep version gives the same answer by counting how many meetings are active at each moment. Sorting `(t, -1)` before `(t, 1)` frees a room before the next meeting at the same time takes it, matching the half-open convention.

## Worked example

**Problem.** Two colleagues want a 30-minute meeting between 9:00 and 17:00. Alice is busy 9:00–10:30, 12:00–13:00 and 16:00–17:00. Bob is busy 9:30–11:00, 12:30–14:00 and 15:30–16:00. List every free slot of at least 30 minutes.

The plan is a short pipeline, and every stage reuses code from earlier in this lesson.

```mermaid
flowchart LR
    A["Alice busy list"] --> C["combine"]
    B["Bob busy list"] --> C
    C --> M["sort and merge"]
    M --> G["scan gaps in 9:00 to 17:00"]
    G --> F["keep gaps of 30 min or more"]
```

Notice that the merge step does the real work. Once the busy time is a sorted list of disjoint blocks, the free time is simply what lies between them.

**Step 1: put times in minutes.** Using minutes since midnight avoids clock arithmetic: 9:00 is 540 and 17:00 is 1020. Alice: [540, 630], [720, 780], [960, 1020]. Bob: [570, 660], [750, 840], [930, 960].

**Step 2: merge both calendars.** Combine the six intervals and merge. Sorted by start: [540, 630], [570, 660], [720, 780], [750, 840], [930, 960], [960, 1020].

- [540, 630] then [570, 660]: overlap, merge to [540, 660].
- [720, 780] then [750, 840]: overlap, merge to [720, 840].
- [930, 960] then [960, 1020]: touching, merge to [930, 1020].

Busy blocks: [540, 660], [720, 840], [930, 1020].

**Step 3: read the gaps.** Walk from the start of the day, 540, through the blocks:

- From 540 to 540: no gap before the first block.
- From 660 to 720: 60 minutes free (11:00–12:00).
- From 840 to 930: 90 minutes free (14:00–15:30).
- From 1020 to 1020: no gap after the last block.

**Step 4: filter by length.** Both gaps are at least 30 minutes. The answer is 11:00–12:00 and 14:00–15:30.

**Cost.** For calendars with n entries in total, this is O(n log n) for the sort and O(n) for the merge and the gap scan.

```python
def free_slots(calendars, day_start, day_end, min_len):
    """Time O(n log n) for n busy intervals. Space O(n)."""
    busy = merge([iv for cal in calendars for iv in cal])
    slots, t = [], day_start
    for s, e in busy:
        if s - t >= min_len:
            slots.append([t, s])
        t = max(t, e)
    if day_end - t >= min_len:
        slots.append([t, day_end])
    return slots


alice = [[540, 630], [720, 780], [960, 1020]]
bob = [[570, 660], [750, 840], [930, 960]]
assert free_slots([alice, bob], 540, 1020, 30) == [[660, 720], [840, 930]]
assert free_slots([[]], 540, 1020, 30) == [[540, 1020]]
assert free_slots([[[600, 610]]], 540, 1020, 30) == [[540, 600], [610, 1020]]
```

The `max(t, e)` in the loop keeps the function safe when a busy block ends before the working day starts, so `t` never moves backwards.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Sort then one pass | O(n log n), short code | Needs all intervals up front | Merging, scheduling, gaps |
| Pairwise comparison | No sorting needed | O(n²) | Tiny inputs, or as a test oracle |
| Heap of end times | Assigns actual rooms, streams by start | O(n log n), more code than a sweep | You need which room, not only how many |
| Sweep line of +1 and −1 events | Simple counting, easy to extend to weights | Only counts; tie order must be right | You need peak concurrency |
| Greedy by earliest finish | O(n log n), provably optimal for counting | Fails for weighted talks | Maximise the number of non-overlapping intervals |
| Dynamic programming | Handles weights and values | O(n log n) to O(n²) and more code | Weighted interval scheduling, coin change |

Failure modes:

- **Wrong boundary convention.** Treating `[1, 5]` and `[5, 10]` as overlapping when they should not (or the reverse) changes merges, schedules and room counts. Decide on half-open or closed intervals and test touching intervals.
- **Forgetting `max` when extending.** A contained interval shrinks the merged block and loses busy time.
- **Sorting by the wrong key.** Scheduling by start time instead of end time silently returns too few talks.
- **Trusting greedy without proof.** A greedy rule that passes a few examples can still be wrong. Try small counterexamples, and if none breaks it, write the exchange argument.
- **Weighted problems.** If talks have different values, earliest finish no longer maximises total value. That needs dynamic programming with binary search over end times.

## Common mistakes

- Merging without sorting first: overlapping intervals may be far apart in the input. Sort by start.
- Extending with `out[-1][1] = e`: a contained interval shrinks the block. Use `max(out[-1][1], e)`.
- Sorting by start for interval scheduling: the earliest-starting talk can block everything. Sort by end.
- Claiming greedy is optimal because it worked on the examples: give an exchange argument or a counterexample check against brute force.
- Counting rooms by comparing only adjacent meetings: three meetings can overlap even if no two neighbours look bad in isolation. Use a heap or a sweep.
- Sweep events sorted with starts before ends at equal times: you count touching meetings as overlapping. Put ends first for half-open intervals.

## In an interview

Interval questions are common and usually short: merge intervals, insert interval, meeting rooms (can one person attend all, and how many rooms), non-overlapping intervals (the minimum number to remove), minimum arrows to burst balloons, employee free time, and car pooling. Greedy also appears without intervals: jump game, gas station, task scheduling, assign cookies.

A strong answer starts by fixing the boundary convention, then sorts by the right key and says why, states O(n log n) time and the space used, and for any greedy choice gives a one-minute exchange argument: "take an optimal solution, swap its first choice for mine, it stays valid and the same size". Strong candidates also try one counterexample against a tempting wrong rule.

Likely follow-ups:

- **"What is the minimum number of intervals to remove so the rest do not overlap?"** n minus the maximum number of non-overlapping intervals. Run earliest-finish-first and subtract.
- **"Can one person attend all meetings?"** Sort by start and check whether any meeting starts before the previous one ends. O(n log n).
- **"What if each talk has a value and you maximise total value?"** Greedy fails. Sort by end and use dynamic programming: best(i) = max(best(i − 1), value(i) + best(p(i))), where p(i) is the last talk ending by talk i's start, found by binary search. O(n log n).

## Practice

1. Find the minimum number of intervals to remove from `[[1,2],[2,3],[3,4],[1,3]]` so that the rest do not overlap (touching is allowed).

> [!TIP]
> **Answer:** Sort by end: [1,2], [2,3], [1,3], [3,4]. Earliest finish keeps [1,2], [2,3] and [3,4], and skips [1,3] because it starts at 1, before the last end of 2. The maximum non-overlapping set has 3 intervals, so remove 4 − 3 = 1. O(n log n) time.

2. Balloons span closed ranges on a line: `[10,16], [2,8], [1,6], [7,12]`. An arrow shot at x bursts every balloon with start ≤ x ≤ end. What is the fewest arrows, and why is shooting at the earliest end safe?

> [!TIP]
> **Answer:** Sort by end: [1,6], [2,8], [7,12], [10,16]. Shoot at 6: it bursts [1,6] and [2,8]. The next unburst balloon is [7,12]; shoot at 12, bursting [7,12] and [10,16]. Two arrows. Exchange argument: some arrow must hit the earliest-ending balloon, so it lies at or before 6; moving it right to exactly 6 still hits that balloon and every balloon it hit before that starts at or before 6, so it never hurts.

3. Show that "pick the talk with the fewest clashes first" is not obviously safe by explaining what you would need to prove, and what the exchange step needs.

> [!TIP]
> **Answer:** An exchange argument needs an inequality like `end(g1) <= end(o1)`, which guarantees the greedy talk fits wherever the optimal first talk was. Fewest clashes gives no such inequality: the talk with the fewest clashes can end late and block two talks that an optimal schedule uses. Without the inequality the swap can create a clash, so the proof does not go through, and counterexamples with about a dozen intervals are known.

## Recap

- Sort intervals first: overlaps become neighbours and one pass does the rest, for O(n log n) total.
- Fix the boundary convention: half-open intervals overlap when `a_start < b_end and b_start < a_end`.
- Merge by extending with `max`; insert into a sorted list in O(n) with three phases.
- For the most non-overlapping intervals, sort by end and keep each interval that starts after the last kept end.
- Prove greedy choices with an exchange argument: swap the optimal's first choice for the greedy one and show it stays valid and the same size.
- Count rooms with a min-heap of end times or a sweep of +1 and −1 events.
- When the exchange fails, as with coin change or weighted talks, use dynamic programming.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the greedy algorithms chapter proves the activity-selection problem with the same exchange argument and discusses when greedy works.
- [MIT OCW 6.046J Design and Analysis of Algorithms, Spring 2015](https://ocw.mit.edu/courses/6-046j-design-and-analysis-of-algorithms-spring-2015/): lectures on interval scheduling, weighted scheduling and greedy correctness.
- [MIT OCW 6.006 Introduction to Algorithms, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): sorting and priority queues, the building blocks used here.
- [Python docs: heapq](https://docs.python.org/3/library/heapq.html): the min-heap used for room counting.
