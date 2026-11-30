---
title: "How to solve algorithm problems"
subtitle: "Module 1: Foundations"
---

<!-- layout: title -->
# How to solve algorithm problems
A repeatable method: understand, examples, brute force, optimise, code, test.

???
This lesson gives you a method you can use on any coding problem. By the end you will go from a blank page to a tested, efficient solution in six steps, and you will know why each step is there.

---

<!-- layout: statement -->
# Buy once, sell later: what is the best profit?
Prices 7, 1, 5, 3, 6, 4. The answer is 5, not 6.

???
Here is the problem we will use. You buy on one day and sell on a later day. Maximum minus minimum gives six, but the seven comes before the one, so that trade is impossible. The right answer is five.

---

<!-- layout: diagram -->
# The six-step loop
```mermaid
flowchart LR
    U[Understand] --> E[Examples]
    E --> B[Brute force]
    B --> O[Optimise]
    O --> C[Code]
    C --> T[Test]
    T -->|"wrong"| E
    T -->|"slow"| O
```
Move forward on solid output; move back when a step finds a hole.

???
Each station has one job and one output you can write down. A wrong answer usually sends you back to examples, because you misread a case. A slow answer sends you back to optimise. The one rule: never leave brute force without a correct solution.

---

<!-- layout: bullets -->
# Understand: restate and ask
- Restate: largest `prices[j] - prices[i]` with `j > i`, else 0
- Can the answer be negative? Here, **no**
- How big is **n**? It sets your complexity budget
- What about empty or single-item input?

???
Restating the problem in your own words exposes the questions. The input size matters most. If n is at most a hundred, anything works. If n reaches a hundred thousand, a quadratic solution means about five billion steps.

---

<!-- layout: numbers -->
# Turn input size into a budget
- **n ≤ 20** exponential search can work
- **n ≤ 5,000** O(n²) is usually fine
- **n ≤ 10⁶** aim for O(n log n) or O(n)

???
These are rules of thumb, not laws. They come from the rough number of simple operations a machine does per second, which is lower in Python than in compiled languages. Use them to decide early which ideas are worth trying.

---

<!-- layout: bullets -->
# Examples: pick them on purpose
- Given: `[7, 1, 5, 3, 6, 4]` gives **5**
- Falling: `[5, 4, 3]` gives **0**
- Min after max: `[9, 5, 1, 1]` gives **0**
- Tiny: `[]` and `[3]` give **0**

???
Write the expected output before you run anything. The minimum-after-maximum case is the one that kills the shortcut. Tiny inputs catch crashes and wrong initial values.

---

<!-- layout: code -->
# Brute force: correct first
```python
def max_profit_brute(prices):
    """Time O(n^2), space O(1)."""
    best = 0
    for i in range(len(prices)):
        for j in range(i + 1, len(prices)):
            best = max(best, prices[j] - prices[i])
    return best
```

???
Try every buy day and every later sell day. For six prices that is fifteen pair checks. It is slow, but it is correct, and correctness is what makes it useful later as a test oracle.

---

<!-- layout: anim -->
# Brute force, one buy day at a time

```anim
{
  "type": "array",
  "title": "Brute force: try every buy day",
  "frames": [
    {"values": [7, 1, 5, 3, 6, 4], "caption": "Prices by day. Buy on one day, sell on a later day."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"buy": 0, "sell": 4}, "highlight": [0, 4], "muted": [], "caption": "Buy day 0 at 7: 5 pairs checked, best sale 6 - 7 = -1. Best so far 0."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"buy": 1, "sell": 4}, "highlight": [1, 4], "muted": [0], "caption": "Buy day 1 at 1: 4 pairs checked, best sale 6 - 1 = 5. Best so far 5."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"buy": 2, "sell": 4}, "highlight": [2, 4], "muted": [0, 1], "caption": "Buy day 2 at 5: 3 pairs checked, best sale 6 - 5 = 1. Best so far 5."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"buy": 3, "sell": 4}, "highlight": [3, 4], "muted": [0, 1, 2], "caption": "Buy day 3 at 3: 2 pairs checked, best sale 6 - 3 = 3. Best so far 5."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"buy": 4, "sell": 5}, "highlight": [4, 5], "muted": [0, 1, 2, 3], "caption": "Buy day 4 at 6: 1 pair checked, best sale 4 - 6 = -2. Best so far 5."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"buy": 5}, "highlight": [5], "muted": [0, 1, 2, 3, 4], "caption": "Buy on day 5: no later day. Answer 5 after 15 pair checks."}
  ]
}
```

Each buy day rescans every later day.

???
Watch the outer loop. For each buy day we scan all later days for the best sale. Buy day one at price one gives the best profit, five. Notice that buy day two rescans days three to five, which buy day one already looked at. That repeated scanning is the waste.

---

<!-- layout: section -->
# Optimise
Find the repeated work and remove it.

???
Optimising is not inspiration. It is a search for wasted work. We ask a short list of standard questions about the brute force.

---

<!-- layout: bullets -->
# Questions that find the waste
- Does the inner loop **recompute** something? Carry a running value
- Are you **searching** for a value? Use a hash map
- Does **order** help? Sort, then two pointers
- **Overlapping subproblems**? Memoise or build a table

???
Each question points at a family of techniques you will meet later in the course. For the stock problem the first question fires: the inner loop recomputes the cheapest earlier price every time.

---

<!-- layout: anim -->
# One pass: carry the minimum

```anim
{
  "type": "array",
  "title": "One pass: track the cheapest day so far",
  "frames": [
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"i": 0, "min": 0}, "highlight": [0], "caption": "Start: cheapest so far is 7, best profit 0."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"i": 1, "min": 1}, "highlight": [1], "done": [0], "caption": "Day 1: 1 is a new minimum. Best stays 0."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"i": 2, "min": 1}, "highlight": [2], "done": [0, 1], "caption": "Day 2: sell at 5 minus min 1 gives 4. New best 4."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"i": 3, "min": 1}, "highlight": [3], "done": [0, 1, 2], "caption": "Day 3: 3 - 1 = 2, not better. Best stays 4."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"i": 4, "min": 1}, "highlight": [4], "done": [0, 1, 2, 3], "caption": "Day 4: sell at 6 minus min 1 gives 5. New best 5."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"i": 5, "min": 1}, "highlight": [5], "done": [0, 1, 2, 3, 4], "caption": "Day 5: 4 - 1 = 3, not better. Best stays 5."},
    {"values": [7, 1, 5, 3, 6, 4], "pointers": {"min": 1}, "done": [0, 1, 2, 3, 4, 5], "caption": "One pass, 5 comparisons: the answer is 5."}
  ]
}
```

Five comparisons instead of fifteen.

???
We keep the cheapest price so far and the best profit so far. At each day we first check a sale at today's price, then update the minimum. The minimum moves once, at day one, and the best profit becomes four and then five. One pass, linear time, constant space.

---

<!-- layout: compare -->
# Brute force versus one pass
## Brute force
- Every pair: **O(n²)** time
- **O(1)** extra space
- 15 checks for n = 6
## One pass
- One scan: **O(n)** time
- **O(1)** extra space
- 5 checks for n = 6

???
Both use constant extra space. The difference is growth. At a hundred thousand prices the brute force needs about five billion checks, while one pass needs about a hundred thousand.

---

<!-- layout: statement -->
# At step j, `lowest` is the cheapest price before day j
That loop invariant is the whole correctness proof.

???
The best trade sells on some day j and buys at the cheapest earlier price. The loop holds exactly that price when it reaches day j, so it checks the best trade for every sell day. This style of argument is a loop invariant, and you will use it all course.

---

<!-- layout: diagram -->
# Test in three layers
```mermaid
flowchart LR
    G["Given examples"] --> EC["Edge cases"]
    EC --> R["Random stress test"]
    R --> P{"All agree?"}
    P -->|yes| D[Submit]
    P -->|no| F["Shrink the case"]
```

???
Given examples catch misreading. Edge cases catch crashes and bad initial values. A stress test compares your fast solution against the brute force on many small random inputs, and it finds bugs that hand-picked tests miss.

---

<!-- layout: anim -->
# A stress test catches the shortcut

```anim
{
  "type": "table",
  "title": "Stress test: brute force versus a shortcut",
  "columns": ["case", "prices", "brute", "max - min", "match"],
  "frames": [
    {"rows": [["1", "1 2 2 6", "5", "5", "yes"]], "caption": "Case 1: both give 5."},
    {"rows": [["1", "1 2 2 6", "5", "5", "yes"], ["2", "3 5 5 4", "2", "2", "yes"]], "caption": "Case 2: both give 2."},
    {"rows": [["1", "1 2 2 6", "5", "5", "yes"], ["2", "3 5 5 4", "2", "2", "yes"], ["3", "1 3 7 7", "6", "6", "yes"]], "caption": "Case 3: both give 6."},
    {"rows": [["1", "1 2 2 6", "5", "5", "yes"], ["2", "3 5 5 4", "2", "2", "yes"], ["3", "1 3 7 7", "6", "6", "yes"], ["4", "9 6 9 8", "3", "3", "yes"]], "caption": "Case 4: both give 3."},
    {"rows": [["1", "1 2 2 6", "5", "5", "yes"], ["2", "3 5 5 4", "2", "2", "yes"], ["3", "1 3 7 7", "6", "6", "yes"], ["4", "9 6 9 8", "3", "3", "yes"], ["5", "9 5 1 1", "0", "8", "NO"]], "caption": "Case 5: brute force says 0, the shortcut says 8. Bug found.", "highlightRows": [4]}
  ]
}
```

The brute force is the trusted oracle.

???
We compare the brute force with the max-minus-min shortcut on random lists of four prices. The first four cases agree. Case five, nine five one one, has its minimum after its maximum, so the shortcut says eight while the true answer is zero.

---

<!-- layout: bullets -->
# Worked example: contains-duplicate
- Brute force pairs: **O(n²)** time, O(1) space
- Sort, compare neighbours: **O(n log n)**, O(n) copy
- Hash set of seen values: **O(n)** average, O(n) space
- Stress test all three against each other

???
The same method on a second problem. The inner loop searches for a value, so the search question fires. Sorting puts duplicates side by side. A set answers "seen before?" in constant average time.

---

<!-- layout: quiz -->
# n can reach 200,000. Which target fits?
- O(n²), about 4 × 10¹⁰ steps
- O(n log n) or better (correct)
- O(2ⁿ) with pruning

???
Two hundred thousand squared is forty billion, which is far too slow. O(n log n) is about three and a half million steps. Exponential search is only for tiny inputs.

---

<!-- layout: recap -->
# Recap
- Six steps: understand, examples, brute force, optimise, code, test
- Input size sets the complexity budget
- Correct brute force first, with time and space
- Optimise by removing repeated work, prove with an invariant
- Stress test the fast version against the brute force

???
That is the method. Next lesson we make complexity precise with Big-O, and measure real timings to see growth rates in action.
