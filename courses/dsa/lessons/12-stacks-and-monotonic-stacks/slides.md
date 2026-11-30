---
title: "Stacks and monotonic stacks"
subtitle: "Module 3: Linear structures"
---

<!-- layout: title -->
# Stacks and monotonic stacks
Last in, first out, and the sorted stack that answers "who beats me next?"

???
This lesson covers stacks, the simplest linear structure with a rule. We use them for nested structure like brackets and expressions, and then we keep a stack sorted to answer next-greater questions in linear time.

---

<!-- layout: numbers -->
# Days until a warmer day
- **100,000** days of temperature history
- **5 billion** comparisons for the brute force worst case
- **200,000** stack operations at most with a monotonic stack

???
For each day we want the number of days until a warmer one. Scanning forward from every day is quadratic, about five billion comparisons on a long cooling trend. A stack does it with at most two operations per day.

---

<!-- layout: diagram -->
# Only the top is visible
```mermaid
flowchart TD
    P["push(x)"] --> T["top: newest"]
    T --> M["older items"]
    M --> B["bottom: oldest"]
    T --> O["pop()"]
```
The last item in is the first item out.

???
A stack is like a pile of plates. You add to the top and take from the top. That rule means the stack always hands back the most recent unfinished item, which is exactly what nested structure needs.

---

<!-- layout: bullets -->
# Stacks in Python
- Push: `s.append(x)`, O(1) amortised
- Pop: `s.pop()`, O(1); raises `IndexError` when empty
- Peek: `s[-1]`; check `if s` first
- Never `s.pop(0)`: it shifts every item, O(n)

???
A plain Python list is a good stack as long as you work at the end. Popping from the front shifts every remaining item, so it is linear time. Always guard pops and peeks with an emptiness check.

---

<!-- layout: statement -->
# The call stack is a stack
Deep recursion fails near 1,000 frames in CPython, so use an explicit stack.

???
Each function call pushes a frame and each return pops it. CPython limits the depth to about a thousand frames by default. When input could be deep, like a long chain in a graph, manage your own stack in a loop instead.

---

<!-- layout: section -->
# Nested structure
Brackets, expressions and undo.

???
The first family of stack problems is about nesting. Whenever the latest unfinished thing must be closed first, a stack holds it.

---

<!-- layout: code -->
# Balanced brackets
```python
def is_balanced(s):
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
```

???
Openers are pushed. A closer must match the top, or we fail. At the end the stack must be empty, otherwise some openers were never closed. This is O(n) time and O(n) space.

---

<!-- layout: anim -->
# Checking {[()]} step by step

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

The stack's height is the current nesting depth.

???
We push the three openers, so the stack grows to depth three. Then each closer matches the top and pops it. The stack ends empty, so the string is balanced.

---

<!-- layout: bullets -->
# Evaluate postfix with a stack
- `3 4 + 2 * 7 -` means `(3 + 4) * 2 - 7`
- Numbers: push
- Operators: pop right, pop left, push result
- One value left at the end is the answer

???
Postfix notation puts each operator after its operands, so it needs no brackets. A stack evaluates it in one pass. Be careful with the order of the pops: the first value popped is the right operand.

---

<!-- layout: section -->
# Monotonic stacks
Keep the stack sorted and let the pops do the work.

???
The second family is monotonic stacks. We keep the stack in sorted order, and every time an item is popped, we have just found its answer.

---

<!-- layout: code -->
# Next greater element
```python
def next_greater(nums):
    ans = [-1] * len(nums)
    stack = []            # indices, values decreasing
    for i, x in enumerate(nums):
        while stack and nums[stack[-1]] < x:
            ans[stack.pop()] = x
        stack.append(i)
    return ans
```

???
The stack holds indices still waiting for a larger value. Their values decrease from bottom to top. When a bigger value arrives, it is the answer for every smaller value on top, so we pop them and record it.

---

<!-- layout: anim -->
# The stack on 2 7 3 5 4 6 1 8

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

Highlighted cells are on the stack; done cells have their answer.

???
Watch the highlighted cells. Small values wait on the stack until a larger value arrives and pops them. The value 8 pops three items in one step, and the 8 itself is left with no answer at the end.

---

<!-- layout: statement -->
# At most n pushes and n pops in total
So a nested loop still runs in O(n) amortised time.

???
The inner while loop looks quadratic, but count per index instead of per step. Every index is pushed once and popped at most once. That bounds the total work at two n operations.

---

<!-- layout: compare -->
# Which variant?
## Next greater or smaller
- Scan left to right
- Pop when the new item beats the top
- Popped items get the answer
## Previous greater or smaller
- Scan left to right
- Pop items the new one makes useless
- The remaining top is the answer

???
Ask what each item is waiting for. For next greater, popped items get the new value as their answer. For previous greater, you pop what can never be an answer again, and whatever remains on top answers the current item.

---

<!-- layout: bullets -->
# Worked example: days until warmer
- Input `73 74 75 71 69 72 76 73`
- Stack holds indices of days still waiting
- Pop sets `ans[j] = i - j`
- Result `1 1 4 2 1 1 0 0`, 14 operations

???
This is next greater element where the answer is a distance, so the stack must store indices. Day five pops two cooler days, and day six pops two more. Eight pushes and six pops is under the two n bound.

---

<!-- layout: quiz -->
# On `[4, 4, 5]` with `pop while nums[top] < x`, what is the next greater of index 0?
- 4
- 5 (correct)
- -1
- It raises an error

???
The second 4 is not strictly greater, so index 0 stays on the stack under index 1. When 5 arrives it pops both, so index 0's answer is 5. Duplicates are where strict and non-strict comparisons differ, so always test them.

---

<!-- layout: recap -->
# Recap
- Stack: last in, first out; `append` and `pop()`
- Use it when the latest unfinished item comes first
- Replace deep recursion with an explicit stack
- Monotonic stack: pop when the answer arrives
- n pushes plus n pops means O(n)

???
Stacks hold unfinished work in the order you must finish it. Keep a stack sorted, and every pop answers a next-greater style question. The amortised count of pushes and pops proves the whole scan is linear.
