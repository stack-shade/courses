---
title: "How to solve algorithm problems"
slug: "01-how-to-solve-problems"
number: 1
module: "foundations"
summary: "A repeatable method for any coding problem: understand it, work examples, write a brute force, optimise, code and test."
objectives:
  - "Apply a repeatable problem-solving method"
  - "Start from a correct brute force"
  - "Test with edge cases before submitting"
prerequisites: []
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python wiki: TimeComplexity"
    url: "https://wiki.python.org/moin/TimeComplexity"
  - title: "Python docs: random module"
    url: "https://docs.python.org/3/library/random.html"
---

## Why this matters

You are given a list of daily prices for one stock: `[7, 1, 5, 3, 6, 4]`. You may buy once and sell once, on a later day. What is the largest profit you can make? Here the answer is 5: buy at 1, sell at 6.

Most people who see this for the first time do one of two things. Some freeze, because no clever trick comes to mind. Others spot a "trick" at once: the answer is the maximum price minus the minimum price, 7 − 1 = 6. That is wrong, because the 7 comes *before* the 1, and you cannot sell before you buy.

Both failures have the same cause: no method. Freezing means you have no first step. Jumping to a trick means you skipped the steps that would have caught the mistake. A method fixes both. It gives you a first step that always works (a slow but correct solution), and it gives you checks that catch wrong ideas before they reach a judge, a reviewer or production.

The numbers show why speed matters too. The slow solution checks every buy-and-sell pair. For 100,000 days that is about 5 billion pairs. At a rough 50 million simple Python operations per second (an illustrative figure; it varies a lot by machine), that is over a minute and a half. The fast solution makes one pass of 100,000 steps and finishes in a few milliseconds. This lesson shows how to get from the first to the second on purpose, not by luck.

## Mental model

Treat problem solving as a loop with six stations. You move forward when each station's output is solid, and you move back when a later station finds a hole.

```mermaid
flowchart LR
    U[Understand] --> E[Examples]
    E --> B[Brute force]
    B --> O[Optimise]
    O --> C[Code]
    C --> T[Test]
    T -->|"wrong answer"| E
    T -->|"too slow"| O
    O -->|"stuck"| E
```

Notice the back edges. A failed test sends you back to examples, because a wrong answer usually means you misunderstood a case. A slow solution sends you back to optimise. Being stuck while optimising sends you back to examples too, because new examples are where new ideas come from.

The loop has one rule that matters more than the rest: **never leave the brute force station without a correct solution**. A correct slow solution is worth more than a fast wrong one. It gives you something to submit, something to test against, and a clear picture of where the wasted work is.

## The six steps in detail

Each step has one job and one output you can write down.

| Step | Job | Output you can check |
|---|---|---|
| Understand | Restate the problem and pin down inputs, outputs and limits | One sentence plus a list of constraints |
| Examples | Work small cases by hand, including awkward ones | 3 to 6 input and output pairs |
| Brute force | Find any correct solution, however slow | Code or pseudocode plus its complexity |
| Optimise | Find the repeated or wasted work and remove it | A faster idea with its complexity |
| Code | Write clean code for the chosen idea | Runnable code with clear names |
| Test | Run examples, edge cases and random checks | All tests pass |

### Understand: restate and ask

Restate the problem in your own words. For the stock problem: "Given a list of prices, return the largest `prices[j] − prices[i]` with `j > i`, or 0 if no pair makes money."

Writing it this way exposes questions you must answer before coding:

- **Can the profit be negative?** If prices only fall, do you return a negative number or 0? Here, 0: you can choose not to trade.
- **How big is the input?** The size of `n` decides which complexity is acceptable. If `n` is at most 100, a quadratic solution is fine. If `n` can reach 100,000, quadratic means about 5 billion steps and will be too slow.
- **What is the value range?** Prices from 0 to 10,000 fit easily. Values near the limits of fixed-size integers matter in other languages; Python integers do not overflow.
- **Can the list be empty or have one item?** Then no trade is possible, so the answer is 0.

A useful habit: turn the input size into a budget. A typical judge or interview expects about 10⁷ to 10⁸ simple operations per second in a compiled language and fewer in Python. So `n` ≤ 20 hints at exponential search, `n` ≤ 5,000 allows O(n²), and `n` ≤ 10⁶ needs O(n log n) or O(n). These are rules of thumb, not laws.

### Examples: work them by hand

Examples do two jobs. They check that you understood the problem, and they are the raw material for the optimising step. Pick them on purpose:

- **The given example:** `[7, 1, 5, 3, 6, 4]` gives 5.
- **Falling prices:** `[5, 4, 3]` gives 0.
- **Minimum after maximum:** `[9, 5, 1, 1]` gives 0. This is the case that kills the max-minus-min shortcut.
- **Tiny inputs:** `[]` and `[3]` give 0.
- **Ties:** `[2, 2, 2]` gives 0.

Write the expected output *before* you run any code. If you work out the expected answer after seeing the output, you will tend to believe the output.

### Brute force: be correct first

The brute force tries every possibility the problem allows. For the stock problem, that is every buy day `i` and every later sell day `j`.

```python
def max_profit_brute(prices: list[int]) -> int:
    """Try every (buy, sell) pair. Time O(n^2), space O(1)."""
    best = 0
    for i in range(len(prices)):
        for j in range(i + 1, len(prices)):
            best = max(best, prices[j] - prices[i])
    return best


assert max_profit_brute([7, 1, 5, 3, 6, 4]) == 5
assert max_profit_brute([5, 4, 3]) == 0
assert max_profit_brute([9, 5, 1, 1]) == 0
assert max_profit_brute([]) == 0
assert max_profit_brute([3]) == 0
print("brute force passes")
```

For `n` prices the inner line runs n(n − 1)/2 times. For 6 prices that is 15 pair checks. Time is O(n²) and extra space is O(1), because you keep only `best` and two indices.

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

Notice what each frame of the outer loop does: it scans the rest of the array to find the best sale for one buy day. For buy day 2 it scans days 3 to 5 again, even though the scan for day 1 already looked at them. That repeated scanning is the waste the next step removes.

## Finding the faster idea

Optimising is not about inspiration. It is a search for wasted work, guided by a few standard questions.

```mermaid
flowchart TD
    S["Brute force works"] --> Q1{"Repeated work across iterations?"}
    Q1 -->|yes| R1["Carry a running value"]
    Q1 -->|no| Q2{"Searching for a value?"}
    Q2 -->|yes| R2["Hash map or sort plus binary search"]
    Q2 -->|no| Q3{"Order of data helps?"}
    Q3 -->|yes| R3["Sort, then two pointers"]
    Q3 -->|no| Q4{"Overlapping subproblems?"}
    Q4 -->|yes| R4["Memoise or build a table"]
    Q4 -->|no| R5["Look for a bound to prune"]
```

Notice that each question points at a family of techniques this course covers later: running values here, hash maps in lesson 4, sorting and two pointers in module 2, dynamic programming in module 6. You do not need to know the techniques yet. You need the habit of asking.

### Ask: what does the inner loop recompute?

For a fixed sell day `j`, the brute force effectively asks "what is the cheapest price before day `j`?" It answers by scanning. But the cheapest price before day `j + 1` is just the cheapest price before day `j`, compared with `prices[j]`. One comparison updates it.

So carry two running values in a single pass:

- `lowest`: the cheapest price seen so far.
- `best`: the best profit seen so far.

At each day, first ask "if I sold today, would it beat `best`?" using the `lowest` from earlier days. Then update `lowest`.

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

Notice that the `min` pointer moves only once, at day 1, and every later day compares against it with one subtraction. The array is read once, left to right, with 5 comparisons instead of 15.

### Prove it before you trust it

A faster idea needs a short argument for why it is still correct. Here is one. The best trade sells on some day `j`. For that sell day, the best buy is the cheapest price on days 0 to `j − 1`. At step `j` the one-pass loop holds exactly that cheapest price in `lowest`, so it computes the best profit for sell day `j`. It does this for every `j` and keeps the maximum. So it finds the best trade.

This style of argument, "at step `j` my variables hold this exact fact", is called a **loop invariant**. CLRS uses invariants to prove almost every algorithm in the book. You will use them all through this course, especially for two pointers and binary search.

### Check the complexity

| Solution | Time | Extra space | Pair checks for n = 6 | For n = 100,000 |
|---|---|---|---|---|
| Brute force | O(n²) | O(1) | 15 | about 5 × 10⁹ |
| One pass | O(n) | O(1) | 5 | 99,999 |

The one-pass solution is not just faster on this input. It grows linearly, so doubling the input doubles the work instead of quadrupling it. Lesson 2 makes this precise.

## Code and test like an adversary

### Code: small, named, boring

Write the chosen idea plainly. Use names that say what a variable holds. Handle the edge cases the examples found, ideally without special `if` branches.

```python
def max_profit(prices: list[int]) -> int:
    """One pass, carrying the lowest price so far. Time O(n), space O(1)."""
    lowest = float("inf")
    best = 0
    for price in prices:
        best = max(best, price - lowest)   # sell today at the best earlier buy
        lowest = min(lowest, price)        # then let today be a future buy
    return best


assert max_profit([7, 1, 5, 3, 6, 4]) == 5
assert max_profit([5, 4, 3]) == 0
assert max_profit([9, 5, 1, 1]) == 0
assert max_profit([]) == 0
assert max_profit([3]) == 0
assert max_profit([2, 2, 2]) == 0
print("one pass passes")
```

Starting `lowest` at infinity means the first day computes `price − inf`, which is negative infinity and never beats `best = 0`. So the empty list and single-item list need no special branch. The order of the two lines matters. If you update `lowest` first, then on each day you compare the price with itself, which is harmless here but becomes a real bug in variants that forbid buying and selling on the same day.

### Test: three layers

Good testing has three layers, from cheapest to strongest.

```mermaid
flowchart LR
    G["Given examples"] --> EC["Edge cases"]
    EC --> R["Random stress test"]
    R --> P{"All agree?"}
    P -->|yes| D[Submit]
    P -->|no| F["Shrink the failing case"]
```

1. **Given examples.** If these fail, you misread the problem.
2. **Edge cases.** Empty input, one item, all equal, sorted ascending, sorted descending, the largest allowed size, negative numbers if allowed, duplicates.
3. **Stress test.** Generate many small random inputs, run the brute force and the fast solution on each, and compare. The brute force is your **oracle**: slow but trusted.

The stress test is why the brute force is never wasted work. Here it is, with the max-minus-min shortcut from the opening as the solution under test:

```python
import random


def max_profit_brute(prices: list[int]) -> int:
    best = 0
    for i in range(len(prices)):
        for j in range(i + 1, len(prices)):
            best = max(best, prices[j] - prices[i])
    return best


def max_profit_shortcut(prices: list[int]) -> int:
    """Wrong on purpose: ignores that the sale must come after the buy."""
    return max(prices) - min(prices) if prices else 0


def stress(candidate, trials: int = 1000, seed: int = 2) -> list[int] | None:
    """Return the first input where candidate disagrees with brute force."""
    rng = random.Random(seed)
    for _ in range(trials):
        prices = [rng.randint(1, 9) for _ in range(4)]
        if candidate(prices) != max_profit_brute(prices):
            return prices
    return None


failing = stress(max_profit_shortcut)
print("shortcut fails on", failing)
assert failing == [9, 5, 1, 1]
```

The stress test costs O(trials × n²) time, which is fine for small `n`. Small inputs are a feature: when a test fails, the failing input is short enough to trace by hand.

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

Notice that four random cases pass before the fifth exposes the bug. A handful of hand-picked examples could easily have missed it, which is exactly why random testing is worth the two minutes it takes to write.

## Worked example

Let us run the whole method on a new problem: **contains-duplicate**. Given a list of integers, return `True` if any value appears at least twice. Constraints: up to 10⁵ values, each between −10⁹ and 10⁹.

**Step 1: understand.** Return a boolean. An empty list has no duplicates. `n` up to 10⁵ means O(n²) is about 5 × 10⁹ comparisons, too slow, so we aim for O(n log n) or better.

**Step 2: examples.** `[1, 2, 3, 1]` gives `True`. `[1, 2, 3]` gives `False`. `[]` gives `False`. `[5]` gives `False`. `[-1, -1]` gives `True`. `[10**9, -10**9]` gives `False`.

**Step 3: brute force.** Compare every pair. Time O(n²), space O(1).

**Step 4: optimise.** Ask the standard questions. Is there repeated work? Yes: for each value we rescan everything after it. Are we searching for a value? Yes: "have I seen this before?" is a lookup. Two routes follow:

- **Sort first.** After sorting, equal values sit next to each other, so one pass over neighbours finds a duplicate. Time O(n log n) for the sort, space O(n) for the sorted copy in Python (`sorted` returns a new list).
- **Remember what you have seen.** Keep a set. For each value, check membership, then add it. A set lookup is O(1) on average (lesson 4 explains why), so the total is O(n) time and O(n) space.

**Step 5: code all three**, so the brute force can test the others.

```python
import random


def has_dup_brute(nums: list[int]) -> bool:
    """Time O(n^2), space O(1)."""
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] == nums[j]:
                return True
    return False


def has_dup_sort(nums: list[int]) -> bool:
    """Time O(n log n), space O(n) for the sorted copy."""
    s = sorted(nums)
    return any(s[i] == s[i - 1] for i in range(1, len(s)))


def has_dup_set(nums: list[int]) -> bool:
    """Time O(n) average, space O(n)."""
    seen = set()
    for x in nums:
        if x in seen:
            return True
        seen.add(x)
    return False


cases = {(1, 2, 3, 1): True, (1, 2, 3): False, (): False, (5,): False,
         (-1, -1): True, (10**9, -10**9): False}
for nums, want in cases.items():
    for f in (has_dup_brute, has_dup_sort, has_dup_set):
        assert f(list(nums)) == want, (f.__name__, nums)

rng = random.Random(0)
for _ in range(2000):
    nums = [rng.randint(-5, 5) for _ in range(rng.randint(0, 6))]
    want = has_dup_brute(nums)
    assert has_dup_sort(nums) == want and has_dup_set(nums) == want, nums
print("all three agree on 2,000 random lists")
```

**Step 6: test.** The fixed cases cover empty, single, negative and extreme values. The random loop uses a tiny value range, −5 to 5, on purpose: with only 11 possible values, duplicates are common, so both the `True` and `False` paths get exercised.

**Step 7: choose.** The set version is the fastest in theory and usually in practice. The sort version uses no hashing and might be preferred if you may sort the input in place with `nums.sort()`, which drops the copy (though Python's sort can still use up to about n/2 temporary space while merging). Saying this trade-off out loud is part of a strong answer.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Submit the brute force | Correct, simple, quick to write | Too slow for large `n` | `n` is small, or as a first answer under time pressure |
| Running values in one pass | O(n) time, O(1) space | Needs an invariant argument | Each step depends only on a summary of the past |
| Sort first | Simple, no hashing | O(n log n), changes or copies order | Order of the original does not matter |
| Hash set or map | O(n) average time | O(n) memory, hashing overhead | Fast lookups of "seen before?" |
| Stress test with an oracle | Finds bugs hand tests miss | Needs a correct slow version | Any non-trivial solution |

Failure modes to watch for:

- **Off-by-one errors.** `range(i, n)` instead of `range(i + 1, n)` lets a pair use the same day twice. In contains-duplicate that makes every list "contain a duplicate", because each value equals itself.
- **Mutation while iterating.** Removing items from a list inside `for x in nums:` skips the element after each removal, because the list shifts under the loop. Build a new list or iterate over a copy.
- **Wrong initial values.** Starting `lowest` at 0 instead of infinity makes every price look like pure profit, so the answer becomes the largest price.
- **Trusting the shortcut.** A rule that works on the given example can fail on the next one, like max-minus-min.
- **Testing only happy paths.** Most wrong answers on judges come from empty, single, equal or extreme inputs.

## Common mistakes

- **Coding before understanding:** you solve a different problem, such as allowing selling before buying. Restate the problem and list constraints first.
- **Skipping the brute force:** you then have nothing to test against and nothing to submit if the clever idea fails. Write it, even in pseudocode.
- **Choosing examples after coding:** you subconsciously pick inputs your code handles. Write examples and expected outputs first.
- **Optimising without a reason:** micro-tuning an O(n²) loop does not fix it. Find the repeated work and change the complexity.
- **Calling it done after one passing example:** one example tests almost nothing. Run edge cases and a stress test.
- **Silent complexity:** not stating time and space leaves the interviewer guessing. Say both for every version.

## In an interview

Most coding interviews are a compressed version of this lesson. The interviewer cares about how you get to an answer as much as the answer itself.

**Pattern cues.** "Best value over pairs where one comes before the other" suggests carrying a running best or minimum. "Have I seen this before?" suggests a hash set. "Pairs that sum to a target" suggests a hash map or, on sorted input, two pointers. "Count the ways" or "best total" with choices suggests recursion and later dynamic programming. The input size suggests the target complexity.

**How to talk through it.**

1. Restate the problem and ask about edge cases and input size. This takes one or two minutes and is never wasted.
2. Give a brute force with its complexity: "Checking every pair is O(n²) time, O(1) space."
3. Name the waste: "The inner loop rescans the prefix to find its minimum."
4. Propose the fix and its complexity: "Carry the minimum, one pass, O(n)."
5. Code it while saying what each variable means.
6. Trace one example by hand and state the edge cases you checked.

Likely follow-ups:

- **"What if you could make unlimited trades?"** Sum every positive day-to-day increase. Still O(n) time, O(1) space.
- **"What if the list is a stream you see once?"** The one-pass solution already works: it keeps only two numbers.
- **"How would you test this?"** Fixed edge cases plus a random stress test against the brute force on small inputs.

## Practice

1. Given a list of integers, find the largest sum of any contiguous slice (the maximum-subarray problem). Describe the brute force, its complexity, and one source of repeated work.

> [!TIP]
> **Answer:** Brute force: for every start `i` and end `j`, sum the slice. Summing each slice from scratch is O(n³); keeping a running sum as `j` grows makes it O(n²) time, O(1) space. The repeated work is that the best slice ending at `j` can be built from the best slice ending at `j − 1`: either extend it or start fresh at `j`. Carrying that one value gives an O(n) one-pass solution (known as Kadane's algorithm).

2. You wrote `max_profit` but used `lowest = 0`. Which of these inputs expose the bug: `[7, 1, 5, 3, 6, 4]`, `[3, 8]`, `[]`?

> [!TIP]
> **Answer:** `[7, 1, 5, 3, 6, 4]` returns 7 instead of 5 and `[3, 8]` returns 8 instead of 5, because every price minus 0 looks like a profit. `[]` returns 0, which is correct by luck. A stress test against the brute force would catch it on the first random case where the cheapest price is above 0.

3. An input can have up to 2,000 items. Is an O(n²) solution acceptable? What about n up to 200,000?

> [!TIP]
> **Answer:** For 2,000 items, n² is 4 million steps, which is fine even in Python. For 200,000 items, n² is 4 × 10¹⁰ steps, far too slow; aim for O(n log n), about 3.5 million steps, or O(n).

## Recap

- Use the same loop every time: understand, examples, brute force, optimise, code, test.
- Turn the input size into a complexity budget before choosing an approach.
- Write examples and expected outputs before code, including empty, single, equal and adversarial cases.
- Always reach a correct brute force first and state its time and space.
- Optimise by finding repeated work, then argue correctness with an invariant.
- Test in three layers: given examples, edge cases, and a random stress test against the brute force.
- In interviews, say each step out loud with its complexity.

## Further reading

- [MIT OpenCourseWare 6.006 Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): free lectures and problem sets that model the "correct first, then efficient" approach.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 2 introduces loop invariants and analysing simple algorithms.
- [Python wiki: TimeComplexity](https://wiki.python.org/moin/TimeComplexity): the cost of built-in list, set and dict operations, useful when estimating a solution.
- [Python docs: random](https://docs.python.org/3/library/random.html): seeded random generators for repeatable stress tests.
