---
title: "Recursion"
slug: "05-recursion"
number: 5
module: "foundations"
summary: "Write recursive functions with sound base cases, follow them on the call stack, read their cost from a recursion tree, and convert them to iteration when depth becomes a problem."
objectives:
  - "Write correct recursive functions"
  - "Draw a recursion tree to find complexity"
  - "Convert recursion to iteration"
prerequisites: ["02-big-o-and-complexity"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Python docs: sys.setrecursionlimit and sys.getrecursionlimit"
    url: "https://docs.python.org/3/library/sys.html#sys.setrecursionlimit"
  - title: "Python docs: RecursionError"
    url: "https://docs.python.org/3/builtins/exceptions.html#RecursionError"
  - title: "Python docs: functools.cache and lru_cache"
    url: "https://docs.python.org/3/library/functools.html#functools.lru_cache"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

Here is a five-line Fibonacci function that matches the textbook definition exactly: `fib(n) = fib(n − 1) + fib(n − 2)`, with `fib(0) = 0` and `fib(1) = 1`. It is obviously correct. On one shared server with CPython 3.11, `fib(30)` made 2,692,537 calls and took about 0.3 seconds. `fib(35)` needs 29,860,703 calls, more than ten times as many, and `fib(50)` would need over 40 billion. Correct and useless.

Here is another recursive function that adds up a list by adding the first item to the sum of the rest. It works on 500 items. On 5,000 items it crashes with `RecursionError: maximum recursion depth exceeded`, because CPython stops any chain of nested calls at a limit that defaults to 1,000.

Both functions are correct. The first explodes in time, the second in depth. Recursion is the natural way to express trees, graphs, backtracking, divide and conquer and dynamic programming, which is most of the rest of this course. To use it you need to know three things: how to write a recursive function that is correct, how to predict its cost, and what to do when the call stack gets too deep.

## Mental model

A recursive function solves a problem by handing a *smaller* copy of the same problem to itself, trusting that copy to be solved, and then finishing the job.

```mermaid
flowchart TD
    P["solve(problem)"] --> B{"Small enough to answer directly?"}
    B -->|"yes: base case"| R["return the answer"]
    B -->|"no: recursive case"| S["split into smaller problems"]
    S --> C["call solve on each"]
    C --> M["combine their answers"]
    M --> R
```

Notice the two branches. The **base case** answers without recursing, and every chain of calls must eventually reach it. The **recursive case** must make the problem strictly smaller, so that it moves toward a base case. If either is missing or wrong, the function never stops.

The "trust" step is the part beginners find strange. When you write `fact(n) = n × fact(n − 1)`, you do not trace `fact(n − 1)` in your head. You assume it returns the right answer, and you check only two things: the base case is right, and the step from `n − 1` to `n` is right. This is proof by induction, and it is why recursive code can be both short and correct.

## Writing correct recursive functions

### A checklist

1. **Define the function in words**, including its inputs and exact output: "`total(a, i)` returns the sum of `a[i:]`".
2. **Pick the smallest inputs** and answer them directly: an empty range sums to 0.
3. **Express the answer for a bigger input in terms of smaller ones**: `total(a, i) = a[i] + total(a, i + 1)`.
4. **Check that every call gets smaller** and that every chain reaches a base case.
5. **State time and space**, remembering that space includes the call stack.

```python
def fact(n: int) -> int:
    """n! for n >= 0. Time O(n), space O(n) for the call stack."""
    if n <= 1:                  # base case covers 0 and 1
        return 1
    return n * fact(n - 1)


def total(a: list[int], i: int = 0) -> int:
    """Sum of a[i:]. Passing an index, not a slice, keeps each call O(1).
    Time O(n), space O(n) stack."""
    if i == len(a):
        return 0
    return a[i] + total(a, i + 1)


def flatten(x) -> list:
    """Flatten arbitrarily nested lists. Time O(total items), space O(depth + output)."""
    if not isinstance(x, list):
        return [x]                       # base case: a plain value
    out = []
    for item in x:
        out.extend(flatten(item))        # each item is a smaller problem
    return out


assert fact(0) == 1 and fact(4) == 24
assert total([]) == 0 and total([3, 4, 5]) == 12
assert flatten([1, [2, [3, [4]], 5], []]) == [1, 2, 3, 4, 5]
print("recursion basics pass")
```

`flatten` shows why recursion exists at all. The input is a tree of unknown depth, and there is no simple fixed set of loops that walks it. The recursive version mirrors the shape of the data: a list is a sequence of items, and each item is either a value or another list.

### Slices hide quadratic work

A common style is `total(a) = a[0] + total(a[1:])`. It reads nicely, but `a[1:]` copies n − 1 items, then n − 2, and so on: O(n²) time and O(n²) total allocation for a job that should be O(n). Passing an index, as `total(a, i)` does, avoids the copies.

## The call stack

### Frames, pushed and popped

Each time a function is called, Python creates a **stack frame** that holds its arguments, its local variables and where to resume when it finishes. Frames live on the **call stack**. A call pushes a frame; a return pops it. The caller's frame stays there, paused, until the callee returns.

```anim
{
  "type": "table",
  "title": "The call stack for fact(4)",
  "columns": ["frame", "n", "state"],
  "frames": [
    {"rows": [["fact(4)", "4", "waits on fact(3)"]], "caption": "fact(4) is pushed. It waits for fact(3).", "highlightRows": [0]},
    {"rows": [["fact(3)", "3", "waits on fact(2)"], ["fact(4)", "4", "waits on fact(3)"]], "caption": "fact(3) is pushed. It waits for fact(2).", "highlightRows": [0]},
    {"rows": [["fact(2)", "2", "waits on fact(1)"], ["fact(3)", "3", "waits on fact(2)"], ["fact(4)", "4", "waits on fact(3)"]], "caption": "fact(2) is pushed. It waits for fact(1).", "highlightRows": [0]},
    {"rows": [["fact(1)", "1", "returns 1"], ["fact(2)", "2", "waits on fact(1)"], ["fact(3)", "3", "waits on fact(2)"], ["fact(4)", "4", "waits on fact(3)"]], "caption": "fact(1) hits the base case and returns 1.", "highlightRows": [0]},
    {"rows": [["fact(2)", "2", "returns 2"], ["fact(3)", "3", "waits on fact(2)"], ["fact(4)", "4", "waits on fact(3)"]], "caption": "fact(2) resumes: 2 x 1 = 2.", "highlightRows": [0]},
    {"rows": [["fact(3)", "3", "returns 6"], ["fact(4)", "4", "waits on fact(3)"]], "caption": "fact(3) resumes: 3 x 2 = 6.", "highlightRows": [0]},
    {"rows": [["fact(4)", "4", "returns 24"]], "caption": "fact(4) resumes: 4 x 6 = 24.", "highlightRows": [0]},
    {"rows": [["(empty)", "-", "result 24"]], "caption": "The stack is empty again. fact(4) = 24 used 4 frames."}
  ]
}
```

Notice that the stack is deepest just as the base case is reached: four frames for `fact(4)`, all waiting. Then the frames pop in reverse order, each finishing its multiplication. The maximum depth, not the number of calls, sets the memory used: `fact(n)` needs O(n) stack space even though it builds no lists.

```mermaid
sequenceDiagram
    participant M as main
    participant F3 as fact(3)
    participant F2 as fact(2)
    participant F1 as fact(1)
    M->>F3: call
    F3->>F2: call, wait
    F2->>F1: call, wait
    F1-->>F2: return 1
    F2-->>F3: return 2
    F3-->>M: return 6
```

Notice that each frame waits for exactly one callee and resumes when it returns. For `fact` the calls form a single chain. Functions that call themselves more than once form a tree, which comes next.

### Python's recursion limit

CPython guards against runaway recursion with a **recursion limit**: by default, 1,000 nested frames. `sys.getrecursionlimit()` reports it. Calling deeper raises `RecursionError`. Because a few frames are already in use when your code starts, the deepest chain you can actually reach is a little under 1,000.

```python
import sys


def total(a: list[int], i: int = 0) -> int:
    if i == len(a):
        return 0
    return a[i] + total(a, i + 1)


def total_iter(a: list[int]) -> int:
    """Same result with a loop. Time O(n), space O(1)."""
    s = 0
    for x in a:
        s += x
    return s


print("limit:", sys.getrecursionlimit())          # 1000 unless something changed it
assert total(list(range(500))) == 124_750

try:
    total(list(range(5_000)))
except RecursionError as exc:
    print("RecursionError:", exc)

assert total_iter(list(range(5_000))) == 12_497_500
print("the loop handles 5,000 items")
```

`sys.setrecursionlimit(n)` raises the limit. The Python docs warn that the highest safe value depends on the platform, and that a limit set too high can crash the interpreter outright, because the real resource underneath is a fixed-size stack. Raising it a little for a known, bounded depth is fine. For depth that grows with input size, such as recursing once per list item or per node of a long linked list, convert to iteration instead. CPython also does not perform tail-call optimisation, so writing the recursive call last does not save stack space.

## Recursion trees

### Reading cost from the tree

When a function calls itself more than once, the calls form a **recursion tree**: each node is one call, and its children are the calls it makes. Total time is the sum of the work at every node. Space is the depth of the tree, because only one root-to-leaf path is on the stack at a time.

```anim
{
  "type": "graph",
  "title": "Recursion tree for fib(4)",
  "nodes": [
    {"id": "a", "label": "fib(4)", "col": 3, "row": 0},
    {"id": "b", "label": "fib(3)", "col": 1, "row": 1},
    {"id": "c", "label": "fib(2)", "col": 4, "row": 1},
    {"id": "d", "label": "fib(2)", "col": 0, "row": 2},
    {"id": "e", "label": "fib(1)", "col": 2, "row": 2},
    {"id": "h", "label": "fib(1)", "col": 4, "row": 2},
    {"id": "i", "label": "fib(0)", "col": 5, "row": 2},
    {"id": "f", "label": "fib(1)", "col": 0, "row": 3},
    {"id": "g", "label": "fib(0)", "col": 1, "row": 3}
  ],
  "edges": [
    {"from": "a", "to": "b"},
    {"from": "a", "to": "c"},
    {"from": "b", "to": "d"},
    {"from": "b", "to": "e"},
    {"from": "d", "to": "f"},
    {"from": "d", "to": "g"},
    {"from": "c", "to": "h"},
    {"from": "c", "to": "i"}
  ],
  "frames": [
    {"active": ["a"], "status": {}, "caption": "fib(4) calls fib(3) first, then fib(2)."},
    {"active": ["f", "d"], "status": {"f": "= 1"}, "caption": "fib(1) is a base case and returns 1.", "edges": [["d", "f"]]},
    {"active": ["g", "d"], "status": {"f": "= 1", "g": "= 0"}, "caption": "fib(0) is a base case and returns 0.", "edges": [["d", "g"]]},
    {"active": ["d", "b"], "status": {"f": "= 1", "g": "= 0", "d": "= 1"}, "caption": "fib(2) adds its children: 1 + 0 = 1.", "edges": [["b", "d"]]},
    {"active": ["e", "b"], "status": {"f": "= 1", "g": "= 0", "d": "= 1", "e": "= 1"}, "caption": "fib(1) is a base case and returns 1.", "edges": [["b", "e"]]},
    {"active": ["b", "a"], "status": {"f": "= 1", "g": "= 0", "d": "= 1", "e": "= 1", "b": "= 2"}, "caption": "fib(3) adds its children: 1 + 1 = 2.", "edges": [["a", "b"]]},
    {"active": ["h", "c"], "status": {"f": "= 1", "g": "= 0", "d": "= 1", "e": "= 1", "b": "= 2", "h": "= 1"}, "caption": "fib(1) is a base case and returns 1.", "edges": [["c", "h"]]},
    {"active": ["i", "c"], "status": {"f": "= 1", "g": "= 0", "d": "= 1", "e": "= 1", "b": "= 2", "h": "= 1", "i": "= 0"}, "caption": "fib(0) is a base case and returns 0.", "edges": [["c", "i"]]},
    {"active": ["c", "a"], "status": {"f": "= 1", "g": "= 0", "d": "= 1", "e": "= 1", "b": "= 2", "h": "= 1", "i": "= 0", "c": "= 1"}, "caption": "fib(2) adds its children: 1 + 0 = 1.", "edges": [["a", "c"]]},
    {"active": ["a", "c", "d"], "status": {"f": "= 1", "g": "= 0", "d": "= 1", "e": "= 1", "b": "= 2", "h": "= 1", "i": "= 0", "c": "= 1", "a": "= 3"}, "caption": "fib(4) = 3 after 9 calls. fib(2) was computed twice."}
  ]
}
```

Notice that `fib(2)` appears twice and the whole left side repeats work the right side also does. Each call does O(1) work outside its recursive calls, so the time is proportional to the number of nodes. For `fib(n)` the count is 2·fib(n + 1) − 1, which grows like about 1.618ⁿ: 9 calls for `fib(4)`, 21,891 for `fib(20)`, 2,692,537 for `fib(30)`. Depth is only `n`, so space is O(n).

```python
from functools import cache

calls = 0


def fib_naive(n: int) -> int:
    """Time O(phi^n) with phi about 1.618, space O(n) stack."""
    global calls
    calls += 1
    return n if n < 2 else fib_naive(n - 1) + fib_naive(n - 2)


@cache
def fib_memo(n: int) -> int:
    """Each n computed once. Time O(n), space O(n) for cache and stack."""
    return n if n < 2 else fib_memo(n - 1) + fib_memo(n - 2)


for n, expected_calls in ((4, 9), (20, 21_891), (25, 242_785)):
    calls = 0
    assert fib_naive(n) == fib_memo(n)
    assert calls == expected_calls, (n, calls)
assert fib_memo(90) == 2_880_067_194_370_816_120
print("call counts match 2*fib(n+1) - 1")
```

`@cache` (Python 3.9 and later; `@lru_cache(maxsize=None)` before that) stores each result the first time it is computed. Every repeated subtree collapses to a dictionary lookup, so the tree shrinks to a single path of `n` new calls. That is **memoisation**, and it is the first step toward dynamic programming in module 6.

### Common recurrence shapes

You can describe a recursive function's time with a **recurrence**: T(n) in terms of T on smaller inputs. A handful of shapes cover most code you will see.

```mermaid
flowchart TD
    A["n: work n"] --> B["n/2: work n/2"]
    A --> C["n/2: work n/2"]
    B --> D["n/4"]
    B --> E["n/4"]
    C --> F["n/4"]
    C --> G["n/4"]
    D --> H["... size 1"]
```

Notice that in this halving tree each level does n work in total (one n, two halves, four quarters), and there are about log₂ n levels. That gives O(n log n), the cost of merge sort in lesson 10.

| Recurrence | Tree shape | Solution | Example |
|---|---|---|---|
| T(n) = T(n − 1) + O(1) | A chain of n calls | O(n) | `fact`, `total` |
| T(n) = T(n/2) + O(1) | A chain of log n calls | O(log n) | binary search, fast power |
| T(n) = 2T(n/2) + O(n) | log n levels of n work each | O(n log n) | merge sort |
| T(n) = 2T(n − 1) + O(1) | Full binary tree of depth n | O(2ⁿ) | all subsets |
| T(n) = T(n − 1) + T(n − 2) + O(1) | Lopsided binary tree | O(1.618ⁿ) | naive Fibonacci |

CLRS gives the general tool for divide-and-conquer recurrences, the master theorem. For interviews, drawing the tree and summing the work per level is usually enough.

## From recursion to iteration

Every recursive function can be rewritten with a loop and an explicit stack, because that is what the call stack is. You convert when depth could exceed the recursion limit, or when you want to control memory.

```mermaid
flowchart LR
    R["Recursive call"] --> P["Push the pending work onto a list"]
    P --> L["Loop while the list is not empty"]
    L --> Q["Pop, process, push children"]
    Q --> L
```

Notice that the list plays the role of the call stack. It lives on the heap, so it can hold millions of items without touching the recursion limit.

Two cases:

- **One recursive call that is the last thing done** (tail position): replace it with a loop that updates the arguments. `total(a, i)` becomes `for` over `a` with an accumulator.
- **Several calls, or work after the call**: push pending items onto a list and loop. For tree walks, push children in reverse order to keep the same visiting order.

```python
def flatten_iter(x) -> list:
    """Explicit stack instead of recursion. Time O(total items), space O(total items)."""
    out = []
    stack = [x]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(reversed(item))   # reversed, so the first child is popped first
        else:
            out.append(item)
    return out


deep = 0
for _ in range(10_000):                    # nesting 10,000 levels deep
    deep = [deep]
assert flatten_iter(deep) == [0]
assert flatten_iter([1, [2, [3, [4]], 5], []]) == [1, 2, 3, 4, 5]
print("explicit stack handles depth 10,000")
```

The recursive `flatten` from earlier raises `RecursionError` on the 10,000-deep input; the iterative version does not, because its stack is an ordinary list.

## Worked example

**Problem: integer power.** Compute xⁿ for an integer `x` and a non-negative integer `n`, without using `**` or `pow`. Sizes: `n` up to 10⁹.

**Brute force: multiply n times.** Recursively, `power(x, n) = x · power(x, n − 1)` with `power(x, 0) = 1`. That is T(n) = T(n − 1) + O(1), so O(n) multiplications, and the recursion is n deep. In Python, that fails at n ≈ 1,000 with `RecursionError`, and even as a loop, 10⁹ multiplications is far too many.

**Find the waste.** x¹³ = x · x · … · x, thirteen times. But x¹³ = (x⁶)² · x, and x⁶ = (x³)², and x³ = (x¹)² · x. Squaring a result we already have replaces many multiplications with one. Halving `n` each step gives T(n) = T(n/2) + O(1): O(log n).

**Optimal recursive: fast power.** If `n` is 0, return 1. Otherwise compute `half = power(x, n // 2)` once, then return `half · half`, times `x` if `n` is odd.

```anim
{
  "type": "table",
  "title": "Fast power: power(2, 13)",
  "columns": ["call", "n", "parity", "state"],
  "frames": [
    {"rows": [["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "power(2, 13) halves n and calls power(2, 6)."},
    {"rows": [["power(2, 6)", "6", "even", "waits on n = 3"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "power(2, 6) halves n and calls power(2, 3)."},
    {"rows": [["power(2, 3)", "3", "odd", "waits on n = 1"], ["power(2, 6)", "6", "even", "waits on n = 3"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "power(2, 3) halves n and calls power(2, 1)."},
    {"rows": [["power(2, 1)", "1", "odd", "waits on n = 0"], ["power(2, 3)", "3", "odd", "waits on n = 1"], ["power(2, 6)", "6", "even", "waits on n = 3"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "power(2, 1) halves n and calls power(2, 0)."},
    {"rows": [["power(2, 0)", "0", "even", "returns 1"], ["power(2, 1)", "1", "odd", "waits on n = 0"], ["power(2, 3)", "3", "odd", "waits on n = 1"], ["power(2, 6)", "6", "even", "waits on n = 3"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "power(2, 0) is the base case: 1."},
    {"rows": [["power(2, 1)", "1", "odd", "returns 2"], ["power(2, 3)", "3", "odd", "waits on n = 1"], ["power(2, 6)", "6", "even", "waits on n = 3"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "n = 1 is odd: 1 x 1 x 2 = 2."},
    {"rows": [["power(2, 3)", "3", "odd", "returns 8"], ["power(2, 6)", "6", "even", "waits on n = 3"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "n = 3 is odd: 2 x 2 x 2 = 8."},
    {"rows": [["power(2, 6)", "6", "even", "returns 64"], ["power(2, 13)", "13", "odd", "waits on n = 6"]], "highlightRows": [0], "caption": "n = 6 is even: 8 x 8 = 64."},
    {"rows": [["power(2, 13)", "13", "odd", "returns 8192"]], "highlightRows": [0], "caption": "power(2, 13) = 8192 after 5 calls, not 13."}
  ]
}
```

Notice that `n` goes 13, 6, 3, 1, 0: five calls instead of thirteen, and the stack never holds more than five frames. For n = 10⁹ that is about 31 calls, far below the recursion limit. The trap is writing `power(x, n // 2) * power(x, n // 2)`: two calls per level turns the chain into a full binary tree, which is O(n) calls again.

**Optimal iterative: binary exponentiation.** Read the bits of `n` from lowest to highest. Keep a running `result` and a running `base` that squares each step; multiply `result` by `base` when the current bit is 1. No recursion, O(1) extra space.

```python
import sys


def power_linear(x: int, n: int) -> int:
    """Brute force. Time O(n), space O(n) stack."""
    if n == 0:
        return 1
    return x * power_linear(x, n - 1)


def power_fast(x: int, n: int) -> int:
    """Halve n each call. Time O(log n) multiplications, space O(log n) stack."""
    if n == 0:
        return 1
    half = power_fast(x, n // 2)        # one call, reused
    return half * half * (x if n % 2 else 1)


def power_iter(x: int, n: int) -> int:
    """Binary exponentiation. Time O(log n) multiplications, space O(1)."""
    result, base = 1, x
    while n > 0:
        if n & 1:
            result *= base
        base *= base
        n >>= 1
    return result


assert power_fast(2, 13) == power_iter(2, 13) == 8192
for x in range(-3, 4):
    for n in range(0, 40):
        want = x ** n
        assert power_linear(x, n) == power_fast(x, n) == power_iter(x, n) == want, (x, n)

try:
    power_linear(2, 5_000)
except RecursionError:
    print(f"linear recursion fails at n = 5,000 (limit {sys.getrecursionlimit()})")

assert power_fast(3, 10**5) == power_iter(3, 10**5) == 3 ** (10**5)
print("fast versions handle n = 100,000")
```

One honest caveat: with Python's big integers, the numbers themselves grow, so each multiplication of huge values costs more than O(1). Counting multiplications is the right measure for this comparison, and in many interview variants the result is taken modulo a fixed number, which keeps every value small.

| Version | Multiplications for n = 10⁹ | Stack depth | Extra space |
|---|---|---|---|
| Linear recursion | 10⁹ | 10⁹ (fails at about 1,000) | O(n) |
| Fast recursion | about 60 (two per level, 30 levels) | about 31 | O(log n) |
| Iterative bits | about 60 | 1 | O(1) |

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Plain recursion | Short code that mirrors the data's shape | Stack depth limit; call overhead | Depth is small or logarithmic: balanced trees, divide and conquer |
| Recursion with memoisation | Removes repeated subtrees | Memory for the cache | The tree has overlapping subproblems |
| Iteration with explicit stack | No recursion limit; full control | More code, easier to get order wrong | Depth grows with input: long lists, deep nesting |
| Simple loop | Fastest, O(1) stack | Only fits linear or tail-recursive shapes | One recursive call in tail position |
| Raising the recursion limit | Quick fix for a known bounded depth | Can crash the interpreter if set too high | Depth is known and modest, such as a few thousand |

Failure modes and common bugs:

- **Missing or unreachable base case.** `def f(n): return f(n - 2)` with base case `n == 0` never stops for odd `n`. Use `n <= 0` or handle both parities.
- **Off-by-one in the base case.** Returning 0 instead of 1 for `fact(0)` makes every factorial 0.
- **Duplicated recursive calls.** Calling `power(x, n // 2)` twice per level instead of once turns O(log n) into O(n).
- **Mutation of shared state.** A mutable default argument such as `def walk(node, seen=[])` is shared across *all* calls to the function, including later independent ones. Use `seen=None` and create the list inside.
- **Mutation while iterating.** Modifying a list inside a recursive loop over the same list skips or repeats items. Recurse over a copy or over indices.
- **Slicing in the recursive call.** `f(a[1:])` copies the list every level: O(n²) time and memory.

## Common mistakes

- **Writing the recursive case before the base case:** it is easy to forget the stopping rule. Write the base case first and test it alone.
- **Tracing every call in your head:** it is slow and error-prone. Trust the smaller call, check the base case and one step.
- **Ignoring stack space:** a recursion `n` deep uses O(n) memory and fails in Python near 1,000. Count depth in your space analysis.
- **Recursing once per element of a big list:** it will hit `RecursionError`. Use a loop or an explicit stack.
- **Recomputing the same subproblem:** naive Fibonacci makes millions of calls for n = 30. Memoise with `@cache` or build a table.
- **Assuming tail calls are free:** CPython does not optimise tail calls. Convert tail recursion to a loop yourself.

## In an interview

Recursion is the default tool for trees, nested structures, divide and conquer, backtracking and the first draft of most dynamic programming answers.

**Pattern cues.** "Nested" or "tree-shaped" input. A problem defined in terms of smaller versions of itself. "All combinations", "all subsets", "all paths". Halving the input. Phrases like "for each choice, solve the rest".

**How to talk through it.** State the function's contract in one sentence. Say the base case first. Then say how the answer for `n` is built from smaller answers. Draw a small recursion tree and read off time (total work over all nodes) and space (depth). If the tree has repeated nodes, say "these overlap, so I would memoise". If depth can reach the input size, say "Python's default recursion limit is 1,000, so for large inputs I would convert this to an explicit stack".

Likely follow-ups:

- **"What is the space complexity of your recursive solution?"** At least O(depth) for the call stack, plus whatever the function allocates.
- **"Can you do it without recursion?"** Yes: use a loop for tail recursion, or a list as an explicit stack for tree-shaped recursion.
- **"Why is naive Fibonacci slow, and how do you fix it?"** Its tree repeats subproblems, giving about 1.618ⁿ calls. Memoisation or a bottom-up loop makes it O(n).

## Practice

1. Write a recursive function that reverses a string, and state its complexity. Then say what is wrong with `return rev(s[1:]) + s[0]` for long strings.

> [!TIP]
> **Answer:** A clean version swaps characters in a list from both ends inward, recursing on `(lo + 1, hi − 1)` and stopping when `lo >= hi`: O(n) time, O(n) stack depth for n/2 calls. The slicing version copies `s[1:]` at every level and builds a new string with `+`, so it is O(n²) time, and with one call per character it hits the recursion limit near 1,000 characters.

2. Draw the recursion tree for a function that calls itself twice on `n − 1` and does O(1) other work. How many calls happen for n = 10, and what are the time and space?

> [!TIP]
> **Answer:** The tree is a full binary tree of depth n, with 2ⁿ⁺¹ − 1 nodes: 2,047 calls for n = 10. Time O(2ⁿ). Only one root-to-leaf path is on the stack at a time, so space is O(n).

3. A recursive tree walk on a degenerate tree (every node has one child) with 50,000 nodes raises `RecursionError`. Give two fixes and their trade-offs.

> [!TIP]
> **Answer:** Fix 1: convert to an explicit stack with a list; it handles any depth and costs a little more code. Fix 2: call `sys.setrecursionlimit` with a higher value; it is quick, but deep recursion can still overflow the real C stack and crash the interpreter, so it is unsafe for depths like 50,000. The explicit stack is the reliable fix.

## Recap

- A recursive function needs a base case and a recursive case that strictly shrinks the problem.
- Check correctness by induction: base case right, one step right, trust the smaller call.
- Each call pushes a stack frame; space is at least O(maximum depth).
- CPython's default recursion limit is 1,000 frames; going deeper raises `RecursionError`, and raising the limit too far can crash.
- A recursion tree shows the cost: time is the total work over all nodes, space is the depth.
- Repeated subtrees mean memoisation helps; naive Fibonacci drops from about 1.618ⁿ calls to n.
- Convert to a loop or an explicit stack when depth grows with input size.

## Further reading

- [Python docs: sys.setrecursionlimit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit): the recursion limit, its default and the warning about setting it too high.
- [Python docs: RecursionError](https://docs.python.org/3/builtins/exceptions.html#RecursionError): the exception raised when the limit is exceeded.
- [Python docs: functools.cache and lru_cache](https://docs.python.org/3/library/functools.html#functools.lru_cache): built-in memoisation for recursive functions.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the divide-and-conquer chapter covers recursion trees and the master theorem.
- [MIT OpenCourseWare 6.006](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on recursion, recurrences and dynamic programming.
