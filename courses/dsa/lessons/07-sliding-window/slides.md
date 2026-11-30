---
title: "Sliding window"
subtitle: "Module 2: Core patterns"
---

<!-- layout: title -->
# Sliding window
Update a summary as elements enter and leave, instead of recomputing it.

???
This lesson covers windows over arrays and strings. We will see fixed windows, windows that find the longest valid stretch, and windows that find the shortest one. The key is a summary you can update in constant time and a rule that is monotone.

---

<!-- layout: numbers -->
# Busiest hour of the day
- **86,400** readings, one per second
- **298 million** additions to recompute every hour-long window
- **172,800** additions with a running sum

???
With one reading per second, there are about eighty-three thousand hour-long windows in a day. Summing each from scratch costs three thousand six hundred additions. A running sum adds one reading and subtracts one per step, so about two operations per window.

---

<!-- layout: diagram -->
# The window loop
```mermaid
flowchart TD
    E["R moves: add a[R]"] --> V{"Valid?"}
    V -->|"no"| S["Remove a[L], L moves"]
    S --> V
    V -->|"yes"| R["Record answer"]
    R --> E
```
Both edges only move forward.

???
R moves every step and adds one element to the summary. If the window breaks the rule, L moves forward until it is valid again. Then you record. Because each element is added once and removed at most once, the total work is linear.

---

<!-- layout: anim -->
# A fixed window of size 3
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

???
The first window sums to seven. Each slide adds the entering value and subtracts the leaving one. The best sum, sixteen, comes from seven, eight and one. Every step costs one addition and one subtraction regardless of k.

---

<!-- layout: code -->
# Fixed window in code
```python
def max_window_sum(a, k):
    s = sum(a[:k])
    best = s
    for r in range(k, len(a)):
        s += a[r] - a[r - k]
        best = max(best, s)
    return best

assert max_window_sum([4, 2, 1, 7, 8, 1, 2, 8], 3) == 16
```

???
This is O(n) time and O(1) extra space. A fixed window works even with negative values, because it never has to decide when to shrink. The real version should check that k is between one and the length.

---

<!-- layout: compare -->
# Two kinds of variable window
## Longest valid
- Grow R every step
- Shrink L only when invalid
- Record after shrinking
## Shortest valid
- Grow R until valid
- Shrink L while still valid
- Record inside the shrink loop

???
Longest and shortest windows use the same moves but record at different moments. For longest, the window is valid after the shrink, so you record then. For shortest, the window is only valid during the shrink, so you record inside it.

---

<!-- layout: anim -->
# Longest stretch without a repeat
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

???
We store the last index of each letter. When b repeats inside the window, L jumps past the earlier b. When a repeats but its earlier copy is left of L, we ignore it. The answer is bage, length four.

---

<!-- layout: statement -->
# Each element enters once and leaves at most once.
So a nested loop is still O(n) in total.

???
The inner while loop looks quadratic. But L only moves forward and can move at most n times over the whole run. That amortised argument is what you say in an interview when you state the complexity.

---

<!-- layout: anim -->
# Shortest window with sum at least 8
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

???
We grow R until the sum reaches eight. Then we record the length and shrink from the left while the sum is still at least eight. The best window, one two five, is recorded during a shrink and then left behind. The answer is length three.

---

<!-- layout: section -->
# When windows fail
Monotonicity is the precondition.

???
The variable window only works if growing the window always moves the rule one way and shrinking moves it the other way. Without that, you cannot know which edge to move.

---

<!-- layout: compare -->
# Positive versus negative values
## All positive
- Growing raises the sum
- Shrinking lowers the sum
- Variable window is correct
## Negatives present
- Shrinking can raise the sum
- `[5, -10, 6]`, target 6: misses `[6]`
- Use prefix sums (lesson 08)

???
With positive values, the sum is monotone in the window size. With a negative value inside, removing it raises the sum, so the loop can stop shrinking too early. Prefix sums with a hash map handle that case.

---

<!-- layout: bullets -->
# Choosing the summary
- **Sum or count:** add and subtract, O(1)
- **Counts per value:** dict, delete keys at zero
- **Max or min:** cannot undo, use a monotonic deque
- **Median:** two heaps, O(log k) per update

???
The summary must update in constant or logarithmic time when one element enters or leaves. Sums and counts are easy. A maximum cannot be undone when it leaves, which is why lesson 13 introduces the monotonic deque.

---

<!-- layout: code -->
# Exactly k from at most k
```python
def at_most(a, k):
    count, lo, total = {}, 0, 0
    for r, x in enumerate(a):
        count[x] = count.get(x, 0) + 1
        while len(count) > k:
            count[a[lo]] -= 1
            if count[a[lo]] == 0:
                del count[a[lo]]
            lo += 1
        total += r - lo + 1
    return total

assert at_most([1, 2, 1, 2, 3], 2) - at_most([1, 2, 1, 2, 3], 1) == 7
```

???
Exactly k distinct values is not monotone, but at most k is. Count windows with at most k, subtract those with at most k minus one. The line total plus equals r minus lo plus one counts every valid window ending at r.

---

<!-- layout: bullets -->
# Minimum window cover
- Need every code in `ABC` inside `ADOBECODEBANC`
- Track `missing`: required characters not yet covered
- Grow until `missing == 0`, then shrink and record
- Answer `BANC`, length 4, in **O(n + m)**

???
This is the classic shortest-cover problem. A count map plus a single missing counter makes the validity check constant time. Each character enters and leaves once, so it runs in linear time.

---

<!-- layout: quiz -->
# Which question breaks a variable window?
- Longest substring with at most 2 distinct letters
- Shortest run of positive values with sum at least 50
- Shortest subarray with sum at least 5, values may be negative (correct)
- Longest substring with no repeated letter

???
The third one breaks the window, because a negative value makes the sum non-monotone in the window size. The others all have monotone rules. For that case, use prefix sums.

---

<!-- layout: recap -->
# Recap
- Keep a summary; update it as elements enter and leave
- Fixed windows work for any values
- Variable windows need a monotone rule
- Record after shrinking for longest, during for shortest
- Exactly k equals at most k minus at most k − 1

???
Sliding windows turn many quadratic substring and subarray questions into linear ones. Check monotonicity first, choose a summary you can update cheaply, and record at the right moment. Next, prefix sums handle the cases windows cannot.
