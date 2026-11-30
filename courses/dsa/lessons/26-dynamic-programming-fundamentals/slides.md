---
title: "Dynamic programming fundamentals"
subtitle: "Module 6: Dynamic programming and beyond"
---

<!-- layout: title -->
# Dynamic programming fundamentals
Solve each subproblem once, remember it, and exponential becomes polynomial.

???
This lesson starts the dynamic programming module. We will learn to spot problems where the same subproblem comes up again and again, define a state for it, and solve it either top-down with a cache or bottom-up with a table.

---

<!-- layout: numbers -->
# Naive Fibonacci asks the same questions
- **331,160,281** calls to compute fib(40)
- **41** distinct questions: fib(0) to fib(40)
- **79** calls once answers are cached
- **About 20 s** versus instant (illustrative, one laptop)

???
The textbook recursion for Fibonacci is correct but makes over three hundred million calls for fib of forty. There are only forty-one different questions in that whole computation. Caching each answer the first time drops the work to seventy-nine calls.

---

<!-- layout: anim -->
# Watch the repeated work

```anim
{
  "type": "graph",
  "title": "Naive recursion tree for f(4)",
  "nodes": [
    {"id": "c0", "label": "f(4)", "col": 2, "row": 0},
    {"id": "c1", "label": "f(3)", "col": 1, "row": 1},
    {"id": "c2", "label": "f(2)", "col": 0, "row": 2},
    {"id": "c3", "label": "f(1)", "col": 0, "row": 3},
    {"id": "c4", "label": "f(0)", "col": 1, "row": 3},
    {"id": "c5", "label": "f(1)", "col": 2, "row": 2},
    {"id": "c6", "label": "f(2)", "col": 4, "row": 1},
    {"id": "c7", "label": "f(1)", "col": 3, "row": 2},
    {"id": "c8", "label": "f(0)", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "c0", "to": "c1"},
    {"from": "c1", "to": "c2"},
    {"from": "c2", "to": "c3"},
    {"from": "c2", "to": "c4"},
    {"from": "c1", "to": "c5"},
    {"from": "c0", "to": "c6"},
    {"from": "c6", "to": "c7"},
    {"from": "c6", "to": "c8"}
  ],
  "frames": [
    {"active": ["c0"], "status": {}, "caption": "Call f(4). It needs f(3) and f(2)."},
    {"active": ["c1"], "status": {}, "caption": "Call f(3). First time this subproblem appears.", "edges": [["c0", "c1"]]},
    {"active": ["c2"], "status": {}, "caption": "Call f(2). First time this subproblem appears.", "edges": [["c1", "c2"]]},
    {"active": ["c3"], "status": {}, "caption": "Call f(1): a base case, returns 1 at once.", "edges": [["c2", "c3"]]},
    {"active": ["c4"], "status": {"c3": "=1"}, "caption": "Call f(0): a base case, returns 0 at once.", "edges": [["c2", "c4"]]},
    {"active": ["c5"], "status": {"c3": "=1", "c4": "=0", "c2": "=1", "c5": "repeat"}, "caption": "Call f(1) again: solved before, so this call repeats work.", "edges": [["c1", "c5"]]},
    {"active": ["c6"], "status": {"c3": "=1", "c4": "=0", "c2": "=1", "c5": "again =1", "c1": "=2", "c6": "repeat"}, "caption": "Call f(2) again: solved before, so its whole subtree repeats work.", "edges": [["c0", "c6"]]},
    {"active": ["c7"], "status": {"c3": "=1", "c4": "=0", "c2": "=1", "c5": "again =1", "c1": "=2", "c7": "repeat"}, "caption": "Call f(1) again: solved before, so this call repeats work.", "edges": [["c6", "c7"]]},
    {"active": ["c8"], "status": {"c3": "=1", "c4": "=0", "c2": "=1", "c5": "again =1", "c1": "=2", "c7": "again =1", "c8": "repeat"}, "caption": "Call f(0) again: solved before, so this call repeats work.", "edges": [["c6", "c8"]]},
    {"active": ["c5", "c6", "c7", "c8"], "status": {"c3": "=1", "c4": "=0", "c2": "=1", "c5": "again =1", "c1": "=2", "c7": "again =1", "c8": "again =0", "c6": "again =1", "c0": "=3"}, "caption": "f(4) = 3 after 9 calls; 4 of them repeat a solved subproblem."}
  ]
}
```

Badged calls redo a subproblem that was already solved.

???
Here is the naive recursion for f of four, one call per step. The left side computes f of two for the first time. Then the right branch computes f of two again, together with both of its children. Four of the nine calls repeat finished work, and in bigger trees almost every call does.

---

<!-- layout: diagram -->
# The tree collapses into a DAG
```mermaid
flowchart TD
    F5["fib(5)"] --> F4["fib(4)"]
    F5 --> F3["fib(3)"]
    F4 --> F3
    F4 --> F2["fib(2)"]
    F3 --> F2
    F3 --> F1["fib(1)"]
    F2 --> F1
    F2 --> F0["fib(0)"]
```
15 calls in the tree, 6 distinct subproblems in the DAG.

???
Merge every node that asks the same question and the tree becomes a small directed acyclic graph. Dynamic programming visits each node of that graph once. So the cost is the number of states times the work per state.

---

<!-- layout: compare -->
# Two signs of a DP problem
## Overlapping subproblems
- The same arguments recur on different paths
- Fibonacci: yes
- Merge sort halves: no, so no gain
## Optimal substructure
- Best answer built from best sub-answers
- Shortest paths: yes
- Longest simple path: no

???
You need both properties. Overlap is what makes caching pay off. Optimal substructure is what lets you write a recurrence where the best answer for a smaller problem can be reused without caring how you got there.

---

<!-- layout: section -->
# The recipe
Four things to write down before any code.

???
Every DP in this module is defined by the same four parts. If you can say all four in plain English, the code is short.

---

<!-- layout: bullets -->
# State, transition, base cases, answer
- **State:** the fewest facts that describe a subproblem
- **Transition:** build a state from smaller states
- **Base cases:** answers known without recursion
- **Answer location:** which state holds the result
- Say the state as a full sentence

???
The state is the hard part. If the future depends on how you got here, the state is missing a fact. The transition is usually try each choice, combine with what it leaves, and keep the best. And decide up front where the answer lives, because it is not always the last cell.

---

<!-- layout: code -->
# Top-down: the recurrence plus a cache
```python
from functools import cache

@cache
def fib(n: int) -> int:
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)

assert fib(40) == 102_334_155
print(fib.cache_info())  # hits=38, misses=41
```

???
functools dot cache wraps the function in an unbounded dictionary keyed by its arguments. The code is the recurrence, unchanged. Thirty-eight hits plus forty-one misses is seventy-nine calls, against three hundred million without it.

---

<!-- layout: anim -->
# The memo fills from the bottom up

```anim
{
  "type": "table",
  "title": "Top-down fib(6): the memo fills",
  "columns": ["n", "0", "1", "2", "3", "4", "5", "6"],
  "frames": [
    {"rows": [["memo", "-", "-", "-", "-", "-", "-", "-"], ["hits", 0, 0, 0, 0, 0, 0, 0]], "highlight": [], "caption": "Start: the memo is empty. Call fib(6)."},
    {"rows": [["memo", "-", 1, "-", "-", "-", "-", "-"], ["hits", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[0, 2]], "caption": "fib(1) is a base case. Store 1."},
    {"rows": [["memo", 0, 1, "-", "-", "-", "-", "-"], ["hits", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[0, 1]], "caption": "fib(0) is a base case. Store 0."},
    {"rows": [["memo", 0, 1, 1, "-", "-", "-", "-"], ["hits", 0, 0, 0, 0, 0, 0, 0]], "highlight": [[0, 3]], "caption": "fib(2) = fib(1) + fib(0) = 1 + 0 = 1. Store it."},
    {"rows": [["memo", 0, 1, 1, 2, "-", "-", "-"], ["hits", 0, 1, 0, 0, 0, 0, 0]], "highlight": [[0, 4]], "caption": "fib(3) = fib(2) + fib(1) = 1 + 1 = 2. Store it."},
    {"rows": [["memo", 0, 1, 1, 2, 3, "-", "-"], ["hits", 0, 1, 1, 0, 0, 0, 0]], "highlight": [[0, 5]], "caption": "fib(4) = fib(3) + fib(2) = 2 + 1 = 3. Store it."},
    {"rows": [["memo", 0, 1, 1, 2, 3, 5, "-"], ["hits", 0, 1, 1, 1, 0, 0, 0]], "highlight": [[0, 6]], "caption": "fib(5) = fib(4) + fib(3) = 3 + 2 = 5. Store it."},
    {"rows": [["memo", 0, 1, 1, 2, 3, 5, 8], ["hits", 0, 1, 1, 1, 1, 0, 0]], "highlight": [[0, 7]], "caption": "fib(6) = 8. 7 computed values plus 4 cache hits: 11 calls in all.", "highlightRows": [1]}
  ]
}
```

Each value is computed once; later needs are cache hits.

???
Even though we call fib of six first, the first values stored are fib of one and fib of zero, because the recursion dives to the bottom before anything returns. Each later value is stored once, and every second use is a hit. Seven misses and four hits make eleven calls.

---

<!-- layout: statement -->
# Top-down in Python has a depth limit
CPython's default recursion limit is about 1,000 frames.

???
The first call to fib of five thousand dives five thousand levels before any value is cached, and raises RecursionError. You can warm the cache in steps, raise the limit carefully, or switch to bottom-up, which has no recursion at all.

---

<!-- layout: code -->
# Bottom-up: fill a table in order
```python
def fib_table(n: int) -> int:
    if n < 2:
        return n
    dp = [0] * (n + 1)
    dp[1] = 1
    for i in range(2, n + 1):
        dp[i] = dp[i - 1] + dp[i - 2]
    return dp[n]
```

???
Allocate one cell per state, write the base cases, then loop so that every cell's inputs are already filled. Here dp of i reads only smaller indices, so increasing i is a valid order. The answer is in the last cell.

---

<!-- layout: compare -->
# Top-down versus bottom-up
## Top-down
- Write the recurrence directly
- Only reachable states
- Stack depth and call overhead
## Bottom-up
- Explicit loops, no recursion
- Every cell computed
- Easy space optimisation and traceback

???
Top-down is the fastest way to a correct answer and skips states nobody needs. Bottom-up is faster per state, has no depth limit, and makes it easy to shrink memory or walk back through the choices.

---

<!-- layout: code -->
# Space optimisation: keep only what you read
```python
def fib_small(n: int) -> int:
    prev, cur = 0, 1
    for _ in range(n):
        prev, cur = cur, prev + cur
    return prev

assert fib_small(40) == 102_334_155
```

???
Each cell reads only the two before it, so two variables replace the whole list. Space drops from O of n to O of one. The price is that you can no longer trace back the choices, so shrink only when you need just the value.

---

<!-- layout: numbers -->
# Worked example: change for 6 units
- **Coins 1, 3, 4**
- **Greedy: 4 + 1 + 1 = 3 coins**
- **DP: 3 + 3 = 2 coins**
- **O(A·k):** 6 amounts × 3 coins = 18 checks

???
A vending machine must return six units with as few coins as possible. Greedy grabs the four and needs two ones. DP tries every last coin for every amount and finds three plus three. The cost is amounts times coin types.

---

<!-- layout: anim -->
# Coin change, one amount at a time

```anim
{
  "type": "table",
  "title": "Coin change: fewest coins for amount 6",
  "columns": ["amount", "0", "1", "2", "3", "4", "5", "6"],
  "frames": [
    {"rows": [["min coins", 0, "-", "-", "-", "-", "-", "-"], ["last coin", "-", "-", "-", "-", "-", "-", "-"]], "highlight": [[0, 1]], "caption": "Base case: amount 0 needs 0 coins. Coins are 1, 3 and 4."},
    {"rows": [["min coins", 0, 1, "-", "-", "-", "-", "-"], ["last coin", "-", 1, "-", "-", "-", "-", "-"]], "highlight": [[0, 2]], "caption": "dp[1] = 1 + min(dp[0]) = 1, using coin 1."},
    {"rows": [["min coins", 0, 1, 2, "-", "-", "-", "-"], ["last coin", "-", 1, 1, "-", "-", "-", "-"]], "highlight": [[0, 3]], "caption": "dp[2] = 1 + min(dp[1]) = 2, using coin 1."},
    {"rows": [["min coins", 0, 1, 2, 1, "-", "-", "-"], ["last coin", "-", 1, 1, 3, "-", "-", "-"]], "highlight": [[0, 4]], "caption": "dp[3] = 1 + min(dp[2], dp[0]) = 1, using coin 3."},
    {"rows": [["min coins", 0, 1, 2, 1, 1, "-", "-"], ["last coin", "-", 1, 1, 3, 4, "-", "-"]], "highlight": [[0, 5]], "caption": "dp[4] = 1 + min(dp[3], dp[1], dp[0]) = 1, using coin 4."},
    {"rows": [["min coins", 0, 1, 2, 1, 1, 2, "-"], ["last coin", "-", 1, 1, 3, 4, 1, "-"]], "highlight": [[0, 6]], "caption": "dp[5] = 1 + min(dp[4], dp[2], dp[1]) = 2, using coin 1."},
    {"rows": [["min coins", 0, 1, 2, 1, 1, 2, 2], ["last coin", "-", 1, 1, 3, 4, 1, 3]], "highlight": [[0, 7]], "caption": "dp[6] = 1 + min(dp[5], dp[3], dp[2]) = 2, using coin 3."},
    {"rows": [["min coins", 0, 1, 2, 1, 1, 2, 2], ["last coin", "-", 1, 1, 3, 4, 1, 3]], "highlight": [[0, 7], [0, 4], [0, 1]], "caption": "Follow last coin from 6: coin 3 to amount 3, coin 3 to 0. Two coins."}
  ]
}
```

The last-coin row lets you list the coins at the end.

???
Amount zero needs zero coins. Each later amount tries every coin as the last one and adds one to the best remaining amount. Amount six compares dp of five, three and two, picks dp of three, and so costs two coins. Then we follow the last-coin row from six to three to zero.

---

<!-- layout: quiz -->
# For coins 1, 3, 4, what is dp[5] in the fewest-coins table?
- 1
- 2 (correct)
- 3
- 5

???
Five can be made as four plus one, or one plus four, which is two coins. No single coin is worth five, so one coin is impossible. Greedy also gives two here; it is amount six where greedy fails.

---

<!-- layout: bullets -->
# Common mistakes
- Coding before the state is a sentence
- Passing a list to a `@cache` function
- Filling cells before their inputs are ready
- Treating "impossible" as 0 instead of infinity
- Trusting greedy without a counter-example check

???
Most DP bugs come from one of these. Write the recipe first. Use tuples or indices as cache keys. Check the fill order cell by cell, and use infinity for impossible states so they never look free.

---

<!-- layout: recap -->
# Recap
- DP = overlapping subproblems + optimal substructure
- Recipe: state, transition, base cases, answer location
- Top-down: recurrence plus `functools.cache`
- Bottom-up: table in dependency order, no recursion
- Keep only the rows you read to save memory

???
That is the core of dynamic programming. Next lesson applies the same recipe to sequences and strings: longest increasing subsequence, longest common subsequence and edit distance.
