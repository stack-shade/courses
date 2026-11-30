---
title: "Dynamic programming fundamentals"
slug: "26-dynamic-programming-fundamentals"
number: 26
module: "dynamic-programming"
summary: "Spot overlapping subproblems, define a state and a transition, then solve it top-down with a cache or bottom-up with a table."
objectives:
  - "Recognise dynamic programming problems"
  - "Define states, transitions, base cases and where the answer lives"
  - "Convert memoization to tabulation and shrink the table"
prerequisites: ["05-recursion", "25-backtracking"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), chapter 14: Dynamic Programming"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020), dynamic programming lectures"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Richard Bellman, Dynamic Programming (Princeton University Press, 1957; reprinted 2010)"
    url: "https://press.princeton.edu/books/paperback/9780691146683/dynamic-programming"
  - title: "Python docs: functools.cache"
    url: "https://docs.python.org/3/library/functools.html#functools.cache"
---

## Why this matters

Here is the textbook Fibonacci function, written exactly as the maths reads: `fib(n) = fib(n - 1) + fib(n - 2)`, with `fib(0) = 0` and `fib(1) = 1`.

It is correct, and it is hopeless. To compute `fib(40)` it makes **331,160,281** calls. On the laptop-class machine used to write this lesson, Python managed about 17 million calls per second, so `fib(40)` takes roughly 20 seconds (illustrative; your machine will differ). `fib(50)` would take over half an hour.

Yet there are only 41 different questions in that whole computation: `fib(0)` up to `fib(40)`. The function asks the same 41 questions hundreds of millions of times. Store each answer the first time and reuse it, and the call count drops from 331 million to **79**.

That one idea, solve each subproblem once and remember it, is **dynamic programming** (DP). It turns many exponential searches into polynomial ones. It is behind spell checkers and file diffs (lesson 27), route and resource planning (lesson 28) and a large share of interview questions that ask for "the number of ways", "the minimum cost" or "the longest" something.

The hard part is not the caching. The hard part is choosing *what* to cache: the state. This lesson gives you a four-part recipe for that, then shows the two ways to implement it, top-down and bottom-up, and how to shrink the memory.

## Mental model

Draw the calls of naive recursion as a tree. Then merge every node that asks the same question. The tree collapses into a much smaller graph: a **directed acyclic graph (DAG) of subproblems**, where an edge means "this answer needs that answer".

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

Notice that the tree for `fib(5)` has 15 nodes, but the DAG has only 6. Each node is solved once. The DP running time is roughly *number of states × work per state*, here 6 × O(1).

Dynamic programming is two moves on that picture:

1. **Name the nodes.** Decide what one subproblem is (the state) and how a node's answer is built from the nodes it points to (the transition).
2. **Visit each node once.** Either recurse from the top and cache (top-down), or fill nodes from the bottom in an order where every arrow points to something already done (bottom-up).

Here is the waste you are removing. The animation runs the naive recursion for `f(4)` and badges every call that repeats a subproblem already solved.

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

Notice that the whole right branch, `f(2)` and both of its children, is a repeat of work finished on the left. In the `f(40)` tree almost every call is a repeat.

The name, by the way, is not descriptive. Richard Bellman developed the method at the RAND Corporation in the 1950s and published the book *Dynamic Programming* in 1957. In his later autobiography he explained that he picked the name partly because it sounded impressive. "Programming" meant planning, as in a schedule, not writing code.

## Two signs that a problem wants DP

Not every recursive problem is a DP problem. Two properties must both hold.

### Overlapping subproblems

The same smaller question comes up many times. Fibonacci has it. Merge sort does not: it splits an array into halves that never overlap, so caching would never hit. When subproblems do not overlap, plain divide and conquer is already efficient.

A quick test: write the brute-force recursion and look at its arguments. If two different call paths can reach the same argument values, you have overlap. Then count how many distinct argument values exist. That count is your number of states, and it must be small (polynomial) for DP to pay off.

### Optimal substructure

The best answer to the big problem is built from the best answers to smaller problems. CLRS uses this name. In practice it means you can write a recurrence such as `best(x) = min over choices c of (cost(c) + best(smaller x))`, and the smaller problem's best answer does not depend on how you reached it.

Shortest paths have this property: any piece of a shortest path is itself a shortest path. The *longest simple path* in a general graph does not, because the best path from A to B might reuse a vertex that the best path from B to C also needs. The smaller answers interfere, so DP fails there.

```mermaid
flowchart TD
    Q["Asked for count, min, max or yes or no?"] --> C{"Choices at each step?"}
    C -->|no| O["Probably not DP"]
    C -->|yes| G{"Does a greedy rule always work?"}
    G -->|yes, provably| GR["Use greedy, lesson 15"]
    G -->|no| S{"Same subproblem reached twice?"}
    S -->|no| BT["Backtracking or divide and conquer"]
    S -->|yes| DP["Dynamic programming"]
```

Notice the greedy check in the middle. Many DP problems look greedy at first. Try a small counter-example before you commit to greedy; if one exists, DP is the usual fix.

Phrases that often signal DP: "number of ways", "minimum cost", "maximum profit", "longest", "can you reach", "is it possible", combined with choices at each step and an input small enough that n² or n·k work is fine.

## The recipe: state, transition, base cases, answer

Every DP solution, in every lesson of this module, is defined by four things. Write them down in words before you write code.

1. **State.** The smallest set of facts that fully describes a subproblem. Usually one or two indices or values: "the best for the first `i` items", "the answer for amount `a`". If you need the path that got you here to decide the future, your state is missing something.
2. **Transition.** How a state's answer is built from smaller states. This is the recurrence, and it encodes the choice you make at each step.
3. **Base cases.** The smallest states whose answers you know without recursion. They stop the recursion and seed the table.
4. **Answer location.** Which state (or which combination of states) is the final answer. Often it is the last cell, but not always.

Here are four classic problems in this form.

| Problem | State | Transition | Base cases | Answer |
|---|---|---|---|---|
| Fibonacci | `f(i)`: the i-th number | `f(i) = f(i-1) + f(i-2)` | `f(0) = 0`, `f(1) = 1` | `f(n)` |
| Climb stairs, steps of 1 or 2 | `w(i)`: ways to reach step i | `w(i) = w(i-1) + w(i-2)` | `w(0) = 1`, `w(1) = 1` | `w(n)` |
| Fewest coins for an amount | `c(a)`: fewest coins making a | `c(a) = 1 + min c(a - coin)` | `c(0) = 0` | `c(A)`, or -1 if infinite |
| Rob houses, never two adjacent | `r(i)`: best from the first i houses | `r(i) = max(r(i-1), r(i-2) + v[i-1])` | `r(0) = 0`, `r(1) = v[0]` | `r(n)` |

Look at the climbing-stairs row. Its recurrence is Fibonacci again, with different base cases. That happens often: once you name the state, many problems collapse to a pattern you already know.

The house-robber row shows the most important habit. The transition is a *choice*: skip house `i` and keep `r(i-1)`, or take it, add its value, and jump back to `r(i-2)`. A DP transition is usually "try each choice, combine with the subproblem it leaves, keep the best".

> [!TIP]
> Say the state as a full English sentence: "`c(a)` is the fewest coins whose values sum to exactly `a`". If you cannot finish the sentence, you are not ready to code.

## Top-down: recursion plus a cache

Top-down DP, also called **memoization**, is the naive recursion with one change: before computing, look the arguments up in a cache; after computing, store the result.

Python ships the cache. `functools.cache` (Python 3.9 and later) wraps a function in an unbounded dictionary keyed by its arguments. The docs describe it as the same as `lru_cache(maxsize=None)`, and it adds `cache_info()` and `cache_clear()` to the function. Arguments must be hashable, so pass tuples, not lists.

```python
from functools import cache

@cache
def fib(n: int) -> int:
    if n < 2:              # base cases
        return n
    return fib(n - 1) + fib(n - 2)   # transition

assert fib(40) == 102_334_155
info = fib.cache_info()
assert (info.hits, info.misses) == (38, 41)   # 79 calls instead of 331 million
print(info)
```

Time is O(n): 41 states, O(1) work each. Space is O(n) for the cache plus O(n) for the call stack.

The animation shows the cache filling for `fib(6)`. The memo row is the dictionary; the hits row counts lookups that found an answer.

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

Notice the fill order: `fib(1)` and `fib(0)` are stored first, because the recursion dives all the way down the left side before anything returns. After that, every value is stored exactly once and each later need is a hit. 7 misses plus 4 hits gives 11 calls, which is 2n − 1.

### The recursion depth trap

The call stack is the weak point of top-down DP in Python. CPython's default recursion limit is 1,000 frames (see `sys.getrecursionlimit()`). The first call to `fib(5000)` dives 5,000 levels before any value is cached, and raises `RecursionError`.

You have three ways out:

- Warm the cache bottom-up: call `fib(i)` for i = 0, 500, 1,000 and so on, so no single call goes deep.
- Raise the limit with `sys.setrecursionlimit`. This is a stopgap; very deep recursion can crash the interpreter, not just raise an error.
- Switch to bottom-up, which uses no recursion at all.

Top-down still has real advantages. You write the recurrence directly, so it is quick to get right. And it only visits states that are actually reachable, which matters when most of a huge state space is never needed.

## Bottom-up: fill a table in dependency order

Bottom-up DP, also called **tabulation**, removes the recursion. You allocate an array (or grid) with one cell per state, write the base cases into it, then loop over the states in an order where every cell's inputs are already filled.

```python
def fib_table(n: int) -> int:
    if n < 2:
        return n
    dp = [0] * (n + 1)        # dp[i] = fib(i)
    dp[1] = 1                 # base cases: dp[0] = 0, dp[1] = 1
    for i in range(2, n + 1): # increasing i: dp[i-1], dp[i-2] are ready
        dp[i] = dp[i - 1] + dp[i - 2]
    return dp[n]              # answer location

assert [fib_table(i) for i in range(10)] == [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
assert fib_table(5000) % 1000 == 125   # no recursion, so no depth limit
print(fib_table(90))
```

Time O(n), space O(n), and no stack. The loop order is the whole trick: because `dp[i]` reads only smaller indices, increasing `i` is a valid order. For a 2D table, you will check the same thing for each neighbour a cell reads.

```mermaid
flowchart LR
    B["Write base cases"] --> O["Pick a fill order"]
    O --> L["Loop: apply the transition"]
    L --> A["Read the answer cell"]
    A --> S{"Only the last rows read?"}
    S -->|yes| R["Keep a rolling window"]
```

Notice the last step. Once the table works, ask which cells each step actually reads. That question drives space optimisation.

### Space optimisation

`dp[i]` reads only the two previous cells. Everything older is dead weight. Keep two variables instead of a list:

```python
def fib_small(n: int) -> int:
    prev, cur = 0, 1          # fib(0), fib(1)
    for _ in range(n):
        prev, cur = cur, prev + cur
    return prev

assert [fib_small(i) for i in range(10)] == [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]
assert fib_small(40) == 102_334_155
```

Time O(n), space O(1). The general rule: if row `i` of a table reads only rows `i - 1` and `i - 2`, keep only those rows. Lessons 27 and 28 apply this to 2D tables, cutting O(n·m) memory to O(m). The cost is that you lose the full table, and with it the ability to trace back *which* choices produced the answer. Shrink only when you need the value alone.

| Aspect | Top-down (memoization) | Bottom-up (tabulation) |
|---|---|---|
| How you write it | The recurrence, plus `@cache` | Explicit loops in dependency order |
| States computed | Only reachable ones | Every cell in the table |
| Stack depth | Up to the longest chain of calls | None |
| Overhead per state | A function call and a hash lookup | An array index |
| Space optimisation | Hard | Easy: keep only the rows you read |
| Reconstructing the choices | Re-run the recurrence on cached values | Walk back through the table |

## Worked example

A vending machine gives change in coins worth 1, 3 and 4 units. It must return 6 units using as few coins as possible.

**Step 1: try greedy.** Take the biggest coin that fits, repeatedly: 4, then 1, then 1. That is 3 coins. But 3 + 3 is only 2 coins. Greedy fails for this coin set, so we need to consider every choice.

**Step 2: brute force.** To make amount `a`, the last coin is one of 1, 3 or 4. Try each, and recursively make what is left. With amount 6 that recursion asks about amount 2 along several paths (6 − 4, and 6 − 3 − 1, and 6 − 1 − 3, ...). Overlap, so DP applies. The number of distinct amounts is A + 1 = 7.

**Step 3: the recipe.**

- State: `c(a)` = the fewest coins whose values add up to exactly `a`.
- Transition: `c(a) = 1 + min(c(a - coin))` over coins with `coin <= a`.
- Base case: `c(0) = 0`. An amount with no way to make it is infinity.
- Answer: `c(6)`. If it is infinity, return −1.

**Step 4: top-down.**

```python
from functools import cache
from math import inf

def min_coins_memo(coins: tuple[int, ...], amount: int) -> int:
    @cache
    def c(a: int) -> float:
        if a == 0:
            return 0
        best = inf
        for coin in coins:
            if coin <= a:
                best = min(best, 1 + c(a - coin))
        return best
    ans = c(amount)
    return -1 if ans == inf else int(ans)

assert min_coins_memo((1, 3, 4), 6) == 2
assert min_coins_memo((2,), 3) == -1
assert min_coins_memo((1, 3, 4), 0) == 0
```

**Step 5: bottom-up, and keep the choice.** Fill amounts 0 to 6 in increasing order, because `c(a)` reads only smaller amounts. Store the coin that achieved each minimum so you can list the coins at the end.

```python
from math import inf

def min_coins(coins: list[int], amount: int) -> tuple[int, list[int]]:
    dp = [0] + [inf] * amount          # dp[a] = fewest coins for a
    last = [0] * (amount + 1)          # coin used last for dp[a]
    for a in range(1, amount + 1):
        for coin in coins:
            if coin <= a and dp[a - coin] + 1 < dp[a]:
                dp[a] = dp[a - coin] + 1
                last[a] = coin
    if dp[amount] == inf:
        return -1, []
    used, a = [], amount
    while a:                           # walk back through the choices
        used.append(last[a])
        a -= last[a]
    return dp[amount], used

assert min_coins([1, 3, 4], 6) == (2, [3, 3])
assert min_coins([2], 3) == (-1, [])
assert sorted(min_coins([1, 5, 10, 25], 63)[1]) == [1, 1, 1, 10, 25, 25]
print(min_coins([1, 3, 4], 6))
```

The table fills left to right. Each frame shows the real `dp` and `last` arrays after one amount.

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

Notice amount 6. Its three candidates are `dp[5]`, `dp[3]` and `dp[2]`, which are 2, 1 and 2. The smallest is `dp[3]`, reached with coin 3, so 6 costs 1 + 1 = 2 coins. The `last` row then lets you walk back 6 → 3 → 0.

**Step 6: complexity.** With A the amount and k the number of coin types: time O(A·k), here 6 × 3 = 18 transition checks. Space O(A) for the table. Compare the brute-force recursion, which branches k ways at every level and can go A levels deep: up to O(k^A).

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Plain recursion | Shortest code | Exponential time when subproblems overlap | Subproblems never repeat, or n is tiny |
| Top-down with `@cache` | Mirrors the recurrence; skips unreachable states | Recursion depth limit; call and hashing overhead | You are exploring a new recurrence, or few states are reachable |
| Bottom-up table | No recursion; fast loops; easy traceback | Must find a valid fill order; computes every cell | The state space is dense and you need speed or the chosen items |
| Bottom-up with rolling rows | O(1) or O(width) memory | Cannot reconstruct the choices | You only need the final value and memory is tight |
| Greedy | O(n) or O(n log n), tiny memory | Wrong unless the greedy choice is proven | You can prove the exchange argument, as in lesson 15 |

Failure modes to watch for:

- **State explosion.** If the state includes a set of used items, there are 2ⁿ states. That is still exponential, though often far better than n! (lesson 29 shows bitmask DP for n up to about 20).
- **Hidden state.** The transition secretly depends on something not in the state, such as the previous choice. Results come out wrong only on some inputs. Add the missing fact to the state.
- **Unbounded cache growth.** `@cache` never evicts. Caching a function called with millions of distinct arguments in a long-running service is a memory leak. Use a local cache inside the solving function, as the coin example does, or `lru_cache(maxsize=...)`.

## Common mistakes

- **Coding before naming the state:** you end up patching the recurrence case by case. Write the state as a sentence, plus the transition, base cases and answer location, first.
- **Using a mutable argument with `@cache`:** lists are unhashable, so you get a `TypeError`. Pass a tuple, or keep the list outside the cached function and pass only indices.
- **Wrong fill order:** a cell reads a neighbour that is not filled yet and silently uses the initial 0 or infinity. For each cell, check which cells it reads and loop so those come first.
- **Forgetting the impossible case:** `min` over an empty set of choices, or returning 0 for "no way", makes impossible amounts look free. Use infinity for "impossible" and convert at the end.
- **Reading the answer from the wrong cell:** some problems put it in `dp[n]`, others in `max(dp)`, as in the longest increasing subsequence (lesson 27). Decide the answer location as part of the recipe.
- **Assuming greedy works:** coin systems like {1, 3, 4} break it. Test a few small cases against a brute force before trusting a greedy rule.

## In an interview

DP questions rarely say "use DP". They ask for the number of ways, a minimum, a maximum or feasibility, with choices at each step and an input of a few thousand elements.

A strong answer goes in this order:

1. State the brute-force recursion out loud and point at the repeated subproblems.
2. Give the four-part recipe: state as a sentence, transition, base cases, answer location.
3. Code it top-down with `@cache` if time is short, because it is hardest to get wrong.
4. Give time as *states × work per state* and space as *states*, plus the stack for top-down.
5. Offer bottom-up and the space optimisation as the next improvement.

Likely follow-ups:

- **"Can you do it without recursion?"** Yes: allocate the table, fill base cases, loop in dependency order. Mention that it avoids Python's recursion limit.
- **"Can you reduce the memory?"** Check which previous rows a cell reads. If only the last one or two, keep a rolling window: O(n) becomes O(1) for one-dimensional problems.
- **"How do you return the actual choices, not just the count?"** Keep the full table, or a parallel array of choices, and walk back from the answer cell.

## Practice

1. A child climbs a staircase of 5 steps, taking 1, 2 or 3 steps at a time. How many different sequences of moves reach the top? Give the state, transition, base case and answer.

> [!TIP]
> **Answer:** State `w(i)` = number of move sequences that land exactly on step `i`. Transition `w(i) = w(i-1) + w(i-2) + w(i-3)`, treating negative indices as 0. Base case `w(0) = 1` (the empty sequence). Then w(1) = 1, w(2) = 2, w(3) = 4, w(4) = 7, w(5) = 13. Answer: 13. Time O(n), and O(1) space with three rolling variables.

2. A parking app can top up a meter with coins of 1, 2 and 5 units. In how many different *combinations* (order does not matter) can it make exactly 5 units? Why does the loop order matter?

> [!TIP]
> **Answer:** 4: {5}, {2, 2, 1}, {2, 1, 1, 1}, {1, 1, 1, 1, 1}. Use `ways = [1, 0, 0, 0, 0, 0]` and loop coins in the outer loop, amounts in the inner loop: `for coin in coins: for a in range(coin, 6): ways[a] += ways[a - coin]`. If amounts are the outer loop, you count orderings instead (1 + 2 and 2 + 1 separately) and get 9.

3. A delivery drone collects parcels from lockers along a corridor, worth `[2, 7, 9, 3, 1]`. Its sensor fails if it opens two neighbouring lockers. What is the maximum value it can collect, and which lockers does it open?

> [!TIP]
> **Answer:** 12, from lockers 0, 2 and 4 (2 + 9 + 1). With `r(i) = max(r(i-1), r(i-2) + v[i-1])`: r = 0, 2, 7, 11, 11, 12. Walk back: r(5) ≠ r(4), so locker 4 is taken; jump to r(3) = 11 ≠ r(2), so locker 2 is taken; jump to r(1) = 2 ≠ r(0), so locker 0 is taken. Time O(n), space O(1) if you only need the value.

## Recap

- DP applies when subproblems overlap and the best answer is built from best answers to smaller problems.
- Picture the recursion tree collapsing into a DAG of distinct subproblems; cost is states × work per state.
- Write the recipe first: state as a sentence, transition, base cases, answer location.
- Top-down is the recurrence plus `functools.cache`; watch the recursion limit of about 1,000 frames.
- Bottom-up fills a table in an order where every input is ready, with no recursion.
- If a cell only reads the last row or two, keep a rolling window and drop the rest, at the cost of traceback.
- Test greedy ideas against a brute force; coins {1, 3, 4} for amount 6 break greedy.

## Further reading

- [Introduction to Algorithms (CLRS), chapter 14](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the standard treatment of optimal substructure, overlapping subproblems and reconstruction.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): the dynamic programming lectures frame every problem with a subproblem DAG and a fixed checklist.
- [Bellman, Dynamic Programming (1957)](https://press.princeton.edu/books/paperback/9780691146683/dynamic-programming): the original book on the principle of optimality, reprinted by Princeton University Press.
- [Python docs: functools.cache](https://docs.python.org/3/library/functools.html#functools.cache): the exact behaviour of `cache` and `lru_cache`, including `cache_info()`.
- [Python docs: sys.setrecursionlimit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit): what the recursion limit protects against and the risk of raising it.
