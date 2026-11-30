---
title: "Recursion"
subtitle: "Module 1: Foundations"
---

<!-- layout: title -->
# Recursion
Base cases, the call stack, recursion trees and iteration.

???
Recursion is how we will handle trees, graphs, backtracking and dynamic programming later in the course. In this lesson you learn to write recursive functions that are correct, predict their cost, and convert them to loops when the stack gets too deep.

---

<!-- layout: numbers -->
# Correct, but it blows up
- **2,692,537** calls for naive `fib(30)`
- **about 0.3 s** measured on one machine, illustrative
- **1,000** default recursion limit in CPython
- **5,000** items crash a recursive list sum

???
Both of these functions are correct. The Fibonacci one explodes in time, because it repeats work. The list sum explodes in depth, because every item adds a stack frame and Python stops at a thousand.

---

<!-- layout: diagram -->
# The shape of every recursive function
```mermaid
flowchart TD
    P["solve(problem)"] --> B{"Base case?"}
    B -->|yes| R["return answer"]
    B -->|no| S["smaller problems"]
    S --> C["solve each"]
    C --> R
```
Every chain of calls must reach a base case.

???
A base case answers directly. The recursive case shrinks the problem, calls itself, and combines the answers. If the problem does not strictly shrink, or the base case is unreachable, the function never stops.

---

<!-- layout: bullets -->
# Trust the smaller call
- Define the function in words: inputs and exact output
- Base case first, tested alone
- Build answer for n from answers for smaller inputs
- Check every call shrinks toward a base case

???
Do not trace every call in your head. Assume the smaller call returns the right answer, and check only the base case and one step. That is proof by induction, and it is why recursive code can be short and correct.

---

<!-- layout: code -->
# Pass an index, not a slice
```python
def total(a, i=0):
    """Sum of a[i:]. Time O(n), stack O(n)."""
    if i == len(a):
        return 0
    return a[i] + total(a, i + 1)

# total(a[1:]) would copy the list each call: O(n^2)
```

???
Slicing in a recursive call copies the rest of the list at every level, which turns linear work into quadratic. Passing an index keeps each call constant time. The stack still grows by one frame per item.

---

<!-- layout: anim -->
# The call stack for fact(4)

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

Deepest just as the base case is reached.

???
Each call pushes a frame that waits for the call below it. Four frames are on the stack when fact of one returns one. Then they pop in reverse: two times one, three times two, four times six. Depth, not call count, decides the memory used.

---

<!-- layout: statement -->
# CPython stops at 1,000 nested frames by default
`sys.setrecursionlimit` can raise it, but too high can crash the interpreter.

???
The limit protects the real, fixed-size stack underneath. Raising it a little for a known depth is fine. For depth that grows with the input, convert to iteration. CPython also does not optimise tail calls, so putting the call last does not help.

---

<!-- layout: section -->
# Recursion trees
Time is total work over all nodes; space is depth.

???
When a function calls itself more than once, the calls form a tree. Summing the work at every node gives the time. Only one root-to-leaf path is on the stack at once, so the depth gives the space.

---

<!-- layout: anim -->
# The recursion tree for fib(4)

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

fib(2) is computed twice.

???
Calls finish from the bottom left. The leaves return one or zero, and each parent adds its children. Fib of four is three after nine calls. Notice fib of two appears twice. For larger n the repeats explode, about one point six one eight to the n calls.

---

<!-- layout: compare -->
# Naive versus memoised Fibonacci
## Naive
- **2·fib(n + 1) − 1** calls
- About **1.618ⁿ** time
- O(n) stack
## With `@cache`
- Each n computed once
- **O(n)** time
- O(n) cache and stack

???
Memoisation stores each result the first time it is computed. Every repeated subtree becomes a dictionary lookup, so the tree collapses to a single path. This is the first step toward dynamic programming in module six.

---

<!-- layout: bullets -->
# Common recurrence shapes
- T(n − 1) + O(1): **O(n)**, a chain
- T(n/2) + O(1): **O(log n)**, binary search
- 2T(n/2) + O(n): **O(n log n)**, merge sort
- 2T(n − 1) + O(1): **O(2ⁿ)**, all subsets

???
Most recursive code you meet has one of these shapes. Draw the tree, add up the work per level, and multiply by the number of levels. For divide and conquer, CLRS gives the general master theorem.

---

<!-- layout: diagram -->
# Recursion to iteration
```mermaid
flowchart LR
    R["Recursive call"] --> P["Push onto a list"]
    P --> L["Loop while not empty"]
    L --> Q["Pop, process, push children"]
    Q --> L
```
The list replaces the call stack and has no depth limit.

???
Any recursion can become a loop with an explicit stack, because that is what the call stack is. The list lives on the heap, so ten thousand levels of nesting are no problem. For a single tail call, a plain loop with an accumulator is enough.

---

<!-- layout: section -->
# Worked example: integer power
From O(n) calls to O(log n).

???
Compute x to the n without the built-in operator. The brute force multiplies n times and recurses n deep, which fails near a thousand in Python. Squaring a half result removes almost all of that work.

---

<!-- layout: anim -->
# Fast power: power(2, 13)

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

n goes 13, 6, 3, 1, 0.

???
Each call halves n and makes exactly one recursive call. On the way back, even n squares the half result, odd n squares it and multiplies by x once more. Five calls instead of thirteen, and for n of a billion only about thirty-one.

---

<!-- layout: code -->
# Binary exponentiation without recursion
```python
def power_iter(x, n):
    """O(log n) multiplications, O(1) space."""
    result, base = 1, x
    while n > 0:
        if n & 1:
            result *= base
        base *= base
        n >>= 1
    return result
```

???
Read the bits of n from lowest to highest. The base squares at every step, and when the current bit is one we multiply it into the result. No stack frames at all, so no recursion limit.

---

<!-- layout: quiz -->
# Fast power calls power(x, n // 2) twice per level. Cost?
- Still O(log n)
- O(n) calls, because the chain becomes a full tree (correct)
- O(2ⁿ) calls

???
Two calls per level doubles the number of nodes at each of about log n levels, which adds up to about n calls. Computing the half once and reusing it is what makes fast power logarithmic.

---

<!-- layout: recap -->
# Recap
- Base case plus a strictly shrinking recursive case
- Every call is a stack frame: space is O(depth)
- CPython default limit: **1,000** frames
- Recursion tree: time is total work, space is depth
- Memoise repeated subtrees; use an explicit stack for deep input

???
That completes the foundations module. You can now analyse code, choose between arrays and hash tables, and write and convert recursive functions. Next module starts the core patterns, beginning with two pointers.
