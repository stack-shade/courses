---
title: "Stacks and monotonic stacks"
slug: "12-stacks-and-monotonic-stacks"
number: 12
module: "linear-structures"
summary: "Stack basics, matching brackets, expression evaluation and next-greater-element problems in linear time."
objectives:
  - "Use stacks for nested structure"
  - "Apply a monotonic stack"
  - "Solve next greater element problems in linear time"
prerequisites: ["02-big-o-and-complexity", "05-recursion"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python tutorial: Using lists as stacks"
    url: "https://docs.python.org/3/tutorial/datastructures.html#using-lists-as-stacks"
  - title: "Python docs: collections.deque"
    url: "https://docs.python.org/3/library/collections.html#collections.deque"
---

## Why this matters

A weather service stores the daily high temperature for the last 100,000 days. For each day it wants to show "days until a warmer day". The obvious solution scans forward from every day until it finds a warmer one. On a long cooling trend that scan runs to the end of the data, so the worst case is about 100,000 × 100,000 / 2 = 5 billion comparisons. At a rough (illustrative) 50 million simple Python operations per second, that is close to two minutes for one report.

The same answer can be computed with one pass and a stack, doing at most 2 operations per day: one push and at most one pop. That is about 200,000 stack operations, which takes well under a second.

The tool is a **stack**: a pile where you only touch the top. Stacks also check that brackets in code are balanced, evaluate arithmetic, power the undo button, and run every function call your program makes. This lesson covers plain stacks for nested structure and then the **monotonic stack**, a stack kept in sorted order that answers "next greater" and "next smaller" questions in linear time.

## Mental model

Think of a stack of plates. You add a plate on top and you take a plate from the top. The last plate you put down is the first one you pick up: **last in, first out** (LIFO).

```mermaid
flowchart TD
    P["push(x): put x on top"] --> T["top: newest item"]
    T --> M["older items"]
    M --> B["bottom: oldest item"]
    T --> O["pop(): remove and return top"]
```

Notice that only the top is visible. That restriction is the point. A stack remembers things in exactly the order you need to *undo* them: the most recent open bracket is the one the next close bracket must match, and the most recent function call is the one that returns first.

When you see a problem where the latest unfinished item must be dealt with first, think stack.

## Stacks in Python

A Python `list` is already a good stack. `append` pushes onto the end and `pop()` with no argument removes from the end. Both are O(1) amortised, because they touch only the last slot and the list over-allocates spare capacity as it grows.

```python
stack = []
stack.append(3)        # push
stack.append(5)
assert stack[-1] == 5  # peek at the top without removing it
assert stack.pop() == 5
assert stack.pop() == 3
assert not stack       # an empty list is falsy
```

| Operation | Python code | Time | Note |
|---|---|---|---|
| push | `s.append(x)` | O(1) amortised | occasional resize copies the list |
| pop | `s.pop()` | O(1) | raises `IndexError` on an empty list |
| peek | `s[-1]` | O(1) | also raises `IndexError` when empty |
| is empty | `not s` | O(1) | use before pop or peek |
| pop from the bottom | `s.pop(0)` | O(n) | shifts every item; never do this on a stack |

`collections.deque` also works as a stack and has O(1) `append` and `pop` with no resize copies. Use a list unless you also need the other end.

### The call stack is a stack

Every time a function calls another, the interpreter pushes a frame holding local variables and the return point. When the function returns, its frame is popped. That is why recursion depth is limited: the frames have to fit somewhere. In CPython the default limit is about 1,000 frames.

Any recursive algorithm can be rewritten with an explicit stack that you manage yourself. You do this when the recursion could get deep, for example a depth-first search on a graph with 100,000 nodes in a long chain.

```python
def depth_first_order(graph, start):
    """Iterative DFS with an explicit stack.
    Time O(V + E). Space O(V) for the stack and the visited set."""
    seen, order, stack = set(), [], [start]
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        order.append(node)
        for nb in reversed(graph[node]):   # reversed so the first neighbour is visited first
            if nb not in seen:
                stack.append(nb)
    return order


g = {"a": ["b", "c"], "b": ["d"], "c": [], "d": []}
assert depth_first_order(g, "a") == ["a", "b", "d", "c"]
chain = {i: [i + 1] for i in range(100_000)}
chain[100_000] = []
assert len(depth_first_order(chain, 0)) == 100_001   # no RecursionError
```

## Nested structure: brackets and expressions

### Balanced brackets

A string of brackets is balanced when every closer matches the most recent unmatched opener of the same kind. "Most recent unmatched" is exactly what the top of a stack holds.

```mermaid
flowchart TD
    C["read next char"] --> Q{"opener?"}
    Q -->|"yes"| PU["push it"]
    Q -->|"no, closer"| E{"stack empty or top does not match?"}
    E -->|"yes"| F["return False"]
    E -->|"no"| PO["pop the top"]
    PU --> C
    PO --> C
    C -->|"end of string"| D{"stack empty?"}
```

Notice the two ways to fail: a closer with nothing to match, and openers left over at the end.

```python
def is_balanced(s):
    """Time O(n): one pass. Space O(n): the stack holds at most n openers."""
    match = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif ch in match:
            if not stack or stack[-1] != match[ch]:
                return False
            stack.pop()
    return not stack


assert is_balanced("{[()]}")
assert is_balanced("a(b)[c]{d}")
assert not is_balanced("([)]")
assert not is_balanced("((")
assert not is_balanced(")(")
assert is_balanced("")
```

The table below was filled by running this function on `{[()]}` and recording the stack after each character.

```anim
{
  "type": "table",
  "title": "Checking {[()]} with a stack",
  "columns": ["i", "char", "action", "stack (bottom to top)"],
  "interval": 1600,
  "frames": [
    {"rows": [[0, "{", "push", "{"]], "highlightRows": [0], "caption": "Opener {: push it."},
    {"rows": [[0, "{", "push", "{"], [1, "[", "push", "{ ["]], "highlightRows": [1], "caption": "Opener [: push it."},
    {"rows": [[0, "{", "push", "{"], [1, "[", "push", "{ ["], [2, "(", "push", "{ [ ("]], "highlightRows": [2], "caption": "Opener (: push it."},
    {"rows": [[0, "{", "push", "{"], [1, "[", "push", "{ ["], [2, "(", "push", "{ [ ("], [3, ")", "pop ( (match)", "{ ["]], "highlightRows": [3], "caption": "Closer ) matches the top (: pop it."},
    {"rows": [[0, "{", "push", "{"], [1, "[", "push", "{ ["], [2, "(", "push", "{ [ ("], [3, ")", "pop ( (match)", "{ ["], [4, "]", "pop [ (match)", "{"]], "highlightRows": [4], "caption": "Closer ] matches the top [: pop it."},
    {"rows": [[0, "{", "push", "{"], [1, "[", "push", "{ ["], [2, "(", "push", "{ [ ("], [3, ")", "pop ( (match)", "{ ["], [4, "]", "pop [ (match)", "{"], [5, "}", "pop { (match)", "empty"]], "highlightRows": [5], "caption": "The stack is empty at the end, so the string is balanced."}
  ]
}
```

Notice that the stack grows while we go deeper and shrinks while we come back out. Its height at any moment is the current nesting depth, which is why the same idea parses JSON, HTML and code.

### Evaluating an expression

People write `(3 + 4) * 2 - 7` with brackets and precedence rules. Postfix notation, also called reverse Polish notation (RPN), writes the same thing as `3 4 + 2 * 7 -`: every operator comes after its two operands, so no brackets are needed. A stack evaluates it in one pass. Numbers are pushed; an operator pops two values, applies itself, and pushes the result.

```python
import operator

OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul}


def eval_rpn(tokens):
    """Time O(n). Space O(n) for the operand stack."""
    stack = []
    for t in tokens:
        if t in OPS:
            b = stack.pop()          # right operand is on top
            a = stack.pop()
            stack.append(OPS[t](a, b))
        else:
            stack.append(int(t))
    if len(stack) != 1:
        raise ValueError("malformed expression")
    return stack[0]


assert eval_rpn("3 4 + 2 * 7 -".split()) == 7
assert eval_rpn("5 1 2 + 4 * + 3 -".split()) == 14
assert eval_rpn(["42"]) == 42
```

```anim
{
  "type": "table",
  "title": "Evaluating 3 4 + 2 * 7 -",
  "columns": ["token", "action", "stack"],
  "interval": 1700,
  "frames": [
    {"rows": [["3", "push 3", "3"]], "highlightRows": [0], "caption": "A number: push 3."},
    {"rows": [["3", "push 3", "3"], ["4", "push 4", "3 4"]], "highlightRows": [1], "caption": "A number: push 4."},
    {"rows": [["3", "push 3", "3"], ["4", "push 4", "3 4"], ["+", "pop 3, 4; push 7", "7"]], "highlightRows": [2], "caption": "Operator + pops 4 and 3 and pushes 7."},
    {"rows": [["3", "push 3", "3"], ["4", "push 4", "3 4"], ["+", "pop 3, 4; push 7", "7"], ["2", "push 2", "7 2"]], "highlightRows": [3], "caption": "A number: push 2."},
    {"rows": [["3", "push 3", "3"], ["4", "push 4", "3 4"], ["+", "pop 3, 4; push 7", "7"], ["2", "push 2", "7 2"], ["*", "pop 7, 2; push 14", "14"]], "highlightRows": [4], "caption": "Operator * pops 2 and 7 and pushes 14."},
    {"rows": [["3", "push 3", "3"], ["4", "push 4", "3 4"], ["+", "pop 3, 4; push 7", "7"], ["2", "push 2", "7 2"], ["*", "pop 7, 2; push 14", "14"], ["7", "push 7", "14 7"]], "highlightRows": [5], "caption": "A number: push 7."},
    {"rows": [["3", "push 3", "3"], ["4", "push 4", "3 4"], ["+", "pop 3, 4; push 7", "7"], ["2", "push 2", "7 2"], ["*", "pop 7, 2; push 14", "14"], ["7", "push 7", "14 7"], ["-", "pop 14, 7; push 7", "7"]], "highlightRows": [6], "caption": "Operator - pops 7 and 14 and pushes 7: (3 + 4) * 2 - 7."}
  ]
}
```

Notice the order of the pops. The first pop is the *right* operand. For `+` and `*` it does not matter, but for `-` it does: `14 7 -` is 14 − 7 = 7, not −7.

Converting normal infix notation into postfix is itself a stack algorithm, Dijkstra's shunting-yard algorithm, which holds pending operators on a stack until an operator of lower precedence arrives.

## Monotonic stacks

A **monotonic stack** is a stack whose values are kept in sorted order from bottom to top. Before pushing a new item, you pop every item that would break the order. The interesting work happens in those pops: an item is popped exactly when the first item that "beats" it arrives.

### Next greater element

For each value in an array, find the first value to its right that is larger, or −1 if there is none.

The brute force checks every later item for every item: O(n²). The monotonic version keeps a stack of **indices whose answer is still unknown**. Their values are in decreasing order from bottom to top, because if a smaller value sat above a larger one, the smaller one would already have its answer.

```python
def next_greater(nums):
    """Time O(n): each index is pushed once and popped at most once.
    Space O(n): the stack and the answer list."""
    ans = [-1] * len(nums)
    stack = []                        # indices; nums[stack] strictly decreasing
    for i, x in enumerate(nums):
        while stack and nums[stack[-1]] < x:
            ans[stack.pop()] = x      # x is the first greater value to its right
        stack.append(i)
    return ans


assert next_greater([2, 7, 3, 5, 4, 6, 1, 8]) == [7, 8, 5, 6, 6, 8, 8, -1]
assert next_greater([5, 4, 3]) == [-1, -1, -1]
assert next_greater([]) == []
assert next_greater([1, 1]) == [-1, -1]      # equal is not greater
```

Here is a run on `[2, 7, 3, 5, 4, 6, 1, 8]`. Highlighted cells are the indices on the stack after each step; done cells have their answer. Every frame was recorded from the function above.

```anim
{
  "type": "array",
  "title": "Next greater element with a decreasing stack",
  "caption": "Highlighted cells are on the stack; green cells have their answer.",
  "interval": 1900,
  "frames": [
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {}, "caption": "Find each value's next greater element. The stack starts empty."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 0}, "highlight": [0], "done": [], "caption": "Push index 0 (value 2)."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 1}, "highlight": [1], "done": [0], "caption": "7 pops 2: its answer is 7. Push 7."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 2}, "highlight": [1, 2], "done": [0], "caption": "3 is not greater than the top, so just push it."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 3}, "highlight": [1, 3], "done": [0, 2], "caption": "5 pops 3: its answer is 5. Push 5."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 4}, "highlight": [1, 3, 4], "done": [0, 2], "caption": "4 is not greater than the top, so just push it."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 5}, "highlight": [1, 5], "done": [0, 2, 3, 4], "caption": "6 pops 4, 5: their answer is 6. Push 6."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 6}, "highlight": [1, 5, 6], "done": [0, 2, 3, 4], "caption": "1 is not greater than the top, so just push it."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {"i": 7}, "highlight": [7], "done": [0, 1, 2, 3, 4, 5, 6], "caption": "8 pops 1, 6, 7: their answer is 8. Push 8."},
    {"values": [2, 7, 3, 5, 4, 6, 1, 8], "pointers": {}, "highlight": [7], "done": [0, 1, 2, 3, 4, 5, 6], "caption": "Indices left on the stack have no greater element: answer -1."}
  ]
}
```

Notice what happens when 8 arrives: it pops 1, 6 and 7 in one step. That looks like it could make the algorithm quadratic. It does not.

### Why it is linear

Count operations per index instead of per loop iteration. Each index is pushed exactly once, and once popped it never returns. So across the whole run there are at most n pushes and at most n pops, which is at most 2n stack operations no matter how they are spread. A single step can pop many items, but those items were cheap to push and are gone for good. This is **amortised analysis**: the total cost is O(n), so the average per step is O(1).

```mermaid
flowchart LR
    N["new value x"] --> W{"top value < x?"}
    W -->|"yes"| A["pop top; its answer is x"]
    A --> W
    W -->|"no or empty"| P["push x"]
    P --> I["invariant: stack decreasing"]
```

Notice the loop between the check and the pop. That inner loop is where the amortised argument applies: the total number of times it runs is bounded by the number of pushes.

### Choosing the variant

Four questions map onto four variants. The rule of thumb: the stack holds items still waiting for their answer, and you pop when the new item is the answer.

| Question | Scan direction | Stack order (bottom to top) | Pop while |
|---|---|---|---|
| Next greater to the right | left to right | decreasing | `nums[top] < x` |
| Next smaller to the right | left to right | increasing | `nums[top] > x` |
| Previous greater to the left | left to right | decreasing | `nums[top] <= x`, then top is the answer |
| Previous smaller to the left | left to right | increasing | `nums[top] >= x`, then top is the answer |

For circular arrays, where the search wraps around the end, loop over the indices twice (`for k in range(2 * n): i = k % n`) and push only during the first pass. That stays O(n).

### Largest rectangle in a histogram

The same stack solves a harder classic: given bar heights, find the largest rectangle that fits under the bars. For each bar, the widest rectangle at its height spreads left and right until a shorter bar. Those two boundaries are the previous smaller and next smaller elements, so an increasing stack finds both in one pass.

```python
def largest_rectangle(heights):
    """Time O(n): each bar is pushed and popped once. Space O(n)."""
    best = 0
    stack = []                                   # indices with increasing heights
    for i, h in enumerate(heights + [0]):        # the 0 flushes the stack at the end
        while stack and heights[stack[-1]] > h:
            top = stack.pop()
            left = stack[-1] + 1 if stack else 0  # previous smaller is the new top
            best = max(best, heights[top] * (i - left))
        stack.append(i)
    return best


assert largest_rectangle([2, 1, 5, 6, 2, 3]) == 10    # heights 5 and 6, width 2
assert largest_rectangle([2, 4]) == 4
assert largest_rectangle([]) == 0
assert largest_rectangle([3, 3, 3]) == 9
```

## Worked example

**Problem.** Given daily temperatures, return for each day the number of days until a warmer temperature, or 0 if none comes. Input: `[73, 74, 75, 71, 69, 72, 76, 73]`.

**Step 1: recognise the pattern.** "The first later day that is warmer" is "next greater element", but the answer is a distance in days, not the value. So the stack must hold indices.

**Step 2: run the scan.** The stack holds indices of days still waiting for a warmer day; their temperatures decrease from bottom to top.

- Day 0 (73): stack empty, push 0. Stack: [0].
- Day 1 (74): 74 > 73, pop 0, answer[0] = 1 − 0 = 1. Push 1. Stack: [1].
- Day 2 (75): 75 > 74, pop 1, answer[1] = 1. Push 2. Stack: [2].
- Day 3 (71): 71 < 75, push. Stack: [2, 3].
- Day 4 (69): push. Stack: [2, 3, 4].
- Day 5 (72): pop 4 (69), answer[4] = 1; pop 3 (71), answer[3] = 2. 72 < 75, so stop and push 5. Stack: [2, 5].
- Day 6 (76): pop 5, answer[5] = 1; pop 2, answer[2] = 4. Push 6. Stack: [6].
- Day 7 (73): push. Stack: [6, 7].

**Step 3: leftovers.** Days 6 and 7 never see a warmer day, so they keep the default 0.

Result: `[1, 1, 4, 2, 1, 1, 0, 0]`. There were 8 pushes and 6 pops, 14 operations for 8 days, comfortably under the 2n = 16 bound.

```python
def days_until_warmer(temps):
    """Time O(n). Space O(n)."""
    ans = [0] * len(temps)
    stack = []                                   # indices; temps strictly decreasing
    for i, t in enumerate(temps):
        while stack and temps[stack[-1]] < t:
            j = stack.pop()
            ans[j] = i - j
        stack.append(i)
    return ans


def days_brute(temps):
    """Reference answer. Time O(n^2). Space O(n) for the output."""
    n = len(temps)
    return [next((j - i for j in range(i + 1, n) if temps[j] > temps[i]), 0) for i in range(n)]


assert days_until_warmer([73, 74, 75, 71, 69, 72, 76, 73]) == [1, 1, 4, 2, 1, 1, 0, 0]
import random
rng = random.Random(7)
for _ in range(300):
    t = [rng.randint(30, 40) for _ in range(rng.randint(0, 25))]
    assert days_until_warmer(t) == days_brute(t)
```

The randomised test compares the fast version against the slow one on 300 inputs with many repeated temperatures, which is where `<` versus `<=` bugs hide. For the 100,000-day archive, the stack version does at most 200,000 stack operations instead of up to 5 billion comparisons.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Recursion | Short, mirrors the problem | Limited depth in CPython, O(depth) frames | Depth is small and known, for example a balanced tree |
| Explicit stack (`list`) | No depth limit, full control | More code; you manage the order of work | Depth could reach thousands |
| Brute force scan | Trivial to write and check | O(n²) on adversarial input | n is tiny, or as a test oracle |
| Monotonic stack | O(n) next or previous greater and smaller | Strict vs non-strict comparisons are easy to get wrong | Any "first element to the left or right that beats me" query |
| Sorting first | Reuses known tools | O(n log n), loses original order | You need order statistics, not nearest neighbours |

Failure modes:

- **Popping an empty stack.** `[].pop()` raises `IndexError`. In bracket matching, a leading `)` hits this; check `if not stack` first.
- **Forgetting leftovers.** After the loop, items still on the stack are unanswered. The bracket check must return `not stack`, and next-greater must default to −1.
- **Wrong comparison for duplicates.** With `<`, equal values wait on the stack; with `<=`, an equal value pops them. Decide whether "greater" means strictly greater and test with repeated values.
- **Storing values instead of indices.** Values cannot tell you a distance or where to write an answer. Store indices and look values up.

## Common mistakes

- Using `list.pop(0)` or `list.insert(0, x)` for a stack: both are O(n). Push and pop at the end with `append` and `pop()`.
- Swapping operands in RPN: the first pop is the right operand. Write `b = pop(); a = pop(); push(a op b)`.
- Calling the monotonic stack "O(n²) because of the nested loop": the inner loop's total runs are bounded by n pushes. State the amortised argument.
- Picking the stack order by guesswork: write down which items are still waiting for an answer and what event answers them. The order follows.
- Recursing on deep input in Python: a chain of 10,000 nodes overflows the default limit. Use an explicit stack.
- Peeking with `s[-1]` without checking emptiness: guard with `if s` first.

## In an interview

Stacks appear in two shapes. The first is nested structure: valid parentheses, simplify a file path, decode a string like `3[a2[c]]`, evaluate an expression, or an iterative tree traversal. The second is monotonic: daily temperatures, next greater element, stock span, largest rectangle in a histogram, trapping rain water, or removing digits to make the smallest number.

A strong answer names the pattern ("the latest unmatched item must be handled first" or "for each item I need the first later item that beats it"), states what the stack holds and the invariant on it, writes the loop, and gives the amortised O(n) argument. It tests with an empty input, all-equal values, strictly increasing and strictly decreasing input.

Likely follow-ups:

- **"Your loop is nested. Why isn't this O(n²)?"** Each index is pushed once and popped at most once, so the inner loop runs at most n times in total across the whole scan.
- **"What if the array is circular?"** Iterate 2n times using `i % n`, and push indices only during the first n iterations.
- **"Can you support `get_min()` in O(1) on a stack?"** Keep a second stack of running minimums, pushed and popped alongside the main stack. Every operation stays O(1), at the cost of O(n) extra space.

## Practice

1. Design a stack that supports `push`, `pop`, `top` and `get_min`, all in O(1) time. Show what both internal stacks hold after pushing 5, 3, 7, 3, then popping once.

> [!TIP]
> **Answer:** Keep a value stack and a min stack where each entry is the minimum of everything at or below that level. Pushes: 5 gives mins [5]; 3 gives [5, 3]; 7 gives [5, 3, 3]; 3 gives [5, 3, 3, 3]. After one pop, values are [5, 3, 7] and mins are [5, 3, 3], so `get_min()` returns 3. Each operation is O(1) time; extra space is O(n).

2. For each day's stock price, compute the span: how many consecutive days ending today had a price less than or equal to today's. For `[100, 80, 60, 70, 60, 75, 85]` the answer is `[1, 1, 1, 2, 1, 4, 6]`. Which stack variant is this?

> [!TIP]
> **Answer:** Previous greater element. Keep indices with strictly decreasing prices; pop while the top price is less than or equal to today's. The span is `i - stack[-1]` if the stack is non-empty, otherwise `i + 1`. For 85 at index 6, it pops 75 and 80 (70 was already popped by 75), leaving index 0 (100), so the span is 6 − 0 = 6. O(n) time and space.

3. Given a string of digits and k, remove k digits to make the smallest possible number. For `"1432219"` with k = 3 the answer is `"1219"`. Sketch the stack approach.

> [!TIP]
> **Answer:** Scan left to right with an increasing stack. While k > 0 and the top digit is larger than the current digit, pop it and decrease k, because a smaller digit earlier always wins. Push the current digit. If k is still positive at the end, remove digits from the top. Strip leading zeros and return "0" if nothing is left. O(n) time and space.

## Recap

- A stack is last in, first out; in Python use `list.append` and `list.pop()`, both O(1) amortised.
- Use a stack whenever the most recent unfinished item must be handled first: brackets, expressions, undo, depth-first search.
- Replace deep recursion with an explicit stack to avoid CPython's recursion limit.
- A monotonic stack keeps its values sorted by popping items as soon as the item that answers them arrives.
- Each index is pushed once and popped once, so monotonic stack algorithms run in O(n) amortised time.
- Store indices, not values, and test duplicate values to settle strict versus non-strict comparisons.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 10 defines stacks and queues on arrays; the amortised analysis chapter covers the "multipop" stack argument used here.
- [MIT OCW 6.006 Introduction to Algorithms, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): sequence interfaces and amortised dynamic arrays, the basis of Python's list.
- [Python tutorial: Using lists as stacks](https://docs.python.org/3/tutorial/datastructures.html#using-lists-as-stacks): the official note on `append` and `pop` as stack operations.
- [Python docs: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque): an alternative stack and queue with O(1) operations at both ends.
