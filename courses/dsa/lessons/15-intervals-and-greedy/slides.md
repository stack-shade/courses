---
title: "Intervals and greedy algorithms"
subtitle: "Module 3: Linear structures"
---

<!-- layout: title -->
# Intervals and greedy algorithms
Sort, sweep once, and prove the choice you made.

???
This lesson covers interval problems: merging, inserting, scheduling and counting rooms. Almost all of them follow the same recipe, sort and then make a greedy choice in one pass. We finish by proving that the greedy choice is correct with an exchange argument.

---

<!-- layout: numbers -->
# Cleaning up a busy calendar
- **10,000** overlapping calendar entries
- **50 million** pairwise comparisons without sorting
- **About 140,000** comparisons to sort, then one pass

???
Checking every pair of entries is quadratic. Sorting by start time puts overlapping entries next to each other, so one left-to-right pass merges them all. The sort dominates the cost.

---

<!-- layout: diagram -->
# The recipe
```mermaid
flowchart LR
    U["intervals"] --> S["sort"]
    S --> P["one pass"]
    P --> D{"overlaps kept?"}
    D -->|"yes"| M["extend or skip"]
    D -->|"no"| N["new block"]
```
Never look back further than what you kept.

???
Sort by the right key, walk left to right, and compare each interval only with what you have kept so far. That is the greedy pattern: choose, never undo, move on. It is fast, but it needs a reason to be correct.

---

<!-- layout: bullets -->
# Fix the boundary convention first
- Half-open `[s, e)`: 9 to 10 and 10 to 11 do not clash
- Overlap test: `a_start < b_end and b_start < a_end`
- Closed intervals: change `<` to `<=`
- Always test touching intervals

???
Before writing any interval code, decide whether touching intervals overlap. Meetings are usually half-open, so one ending at ten does not clash with one starting at ten. Many off-by-one bugs come from skipping this decision.

---

<!-- layout: code -->
# Merge overlapping intervals
```python
def merge(intervals):
    out = []
    for s, e in sorted(intervals):
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out
```

???
Sort by start, then either extend the last merged block or start a new one. The max matters: an interval inside the current block must not shrink it. Time is n log n for the sort and linear for the pass.

---

<!-- layout: anim -->
# Merging six intervals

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

Each row is one decision after sorting by start.

???
After sorting, one and three starts the first block, and two and six extends it to six. Eight and ten starts a new block, and nine and twelve extends it. The same happens at fifteen, so three blocks remain.

---

<!-- layout: section -->
# Greedy scheduling
Most talks in one room.

???
Now a classic greedy problem. One room, many talk requests, and we want the largest number of talks that do not overlap. Several greedy rules sound right, and only one is.

---

<!-- layout: compare -->
# Which greedy rule?
## Wrong rules
- Earliest start: `[0,10]` blocks two short talks
- Shortest: `[4,7]` blocks `[1,5]` and `[6,10]`
## Right rule
- **Earliest finish** first
- Sort by end, keep if it starts after the last end
- O(n log n)

???
One small counterexample kills a greedy rule, so always try to break yours with three or four intervals. Earliest start and shortest first both fail. Earliest finish survives, and we will prove it.

---

<!-- layout: anim -->
# Earliest finish on eight talks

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

Rows are in end-time order.

???
A ends first, so we keep it, and the room is free at four. B and C clash with A and are skipped. D starts at five and is kept, then E, F and G clash with D. H starts at eight and is kept, giving three talks, which brute force confirms is optimal.

---

<!-- layout: diagram -->
# The exchange argument
```mermaid
flowchart TD
    O["optimal O, first talk o1"] --> G["greedy g1 ends no later"]
    G --> X["swap o1 for g1"]
    X --> V["still valid, same size"]
    V --> R["repeat on the rest"]
```
The greedy choice is never a mistake.

???
Take any optimal schedule and look at its first talk. Greedy's first talk ends no later, so swapping it in cannot clash with the second talk. The new schedule is valid and just as large, so some optimal schedule starts with the greedy choice, and induction does the rest.

---

<!-- layout: bullets -->
# Worked through on A to H
- Suppose optimal is **B, D, H**
- Greedy's first is **A**, ending at 4, before B ends at 5
- Swap B for A: **A, D, H** has no clash
- Greedy then picks D and H: the same schedule

???
Here is the argument on real numbers. A ends no later than B, so A fits wherever B was. After the swap, greedy's next choices already match the optimal schedule, so there is nothing left to swap.

---

<!-- layout: statement -->
# When the swap breaks, greedy breaks
Coins 1, 3, 4 for amount 6: greedy uses 3 coins, the best is 2.

???
Greedy takes four, then one and one, three coins, while three plus three uses two. Swapping the greedy coin into an optimal answer makes it worse, so there is no exchange argument. Problems like this need dynamic programming.

---

<!-- layout: anim -->
# Meeting rooms with a heap of end times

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

Index 0 is the room that frees up soonest.

???
We sort meetings by start and keep a min-heap of end times. If the soonest-free room is free by the new start, we reuse it; otherwise we open a room. The heap peaks at three end times, so three rooms are needed.

---

<!-- layout: bullets -->
# Worked example: free slots for two people
- Convert to minutes: 9:00 is **540**, 17:00 is **1020**
- Merge both calendars into busy blocks
- Gaps: **11:00 to 12:00** and **14:00 to 15:30**
- O(n log n) for n busy entries

???
Merging both calendars gives three busy blocks. The free time is the gaps between them inside the working day. Both gaps are at least thirty minutes, so both are valid answers.

---

<!-- layout: quiz -->
# Minimum intervals to remove so none overlap?
- Sort by start and count overlaps with the next interval
- n minus the size of an earliest-finish greedy schedule (correct)
- The number of intervals longer than average
- n minus the number of rooms needed

???
The intervals you keep form a non-overlapping set, so removing as few as possible means keeping as many as possible. Earliest finish first finds that maximum. Subtract it from n to get the answer.

---

<!-- layout: recap -->
# Recap
- Sort first; overlaps become neighbours
- Merge with `max`; insert in O(n) on sorted input
- Most non-overlapping: sort by **end**
- Prove greedy with an exchange argument
- Rooms: heap of end times or a sweep

???
Interval problems reward sorting by the right key and fixing the boundary convention. For greedy choices, try a quick counterexample, then give the exchange argument. When the exchange breaks, switch to dynamic programming.
