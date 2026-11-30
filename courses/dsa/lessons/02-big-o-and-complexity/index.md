---
title: "Big-O and complexity"
slug: "02-big-o-and-complexity"
number: 2
module: "foundations"
summary: "Count the work code does, describe its growth with Big-O, compare growth rates with real numbers, and reason about amortised cost and space."
objectives:
  - "Derive the time and space complexity of code"
  - "Compare growth rates with real numbers"
  - "Explain amortised analysis"
prerequisites: ["01-how-to-solve-problems"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python wiki: TimeComplexity"
    url: "https://wiki.python.org/moin/TimeComplexity"
  - title: "Python docs: timeit"
    url: "https://docs.python.org/3/library/timeit.html"
---

## Why this matters

Here are two functions that answer the same question: does a list contain a repeated value? One compares every pair. The other remembers what it has seen in a set. On 1,000 numbers, both finish before you can blink. So why care?

Because inputs grow. These are timings for the pair-comparing version on lists with no duplicates (the worst case), measured on one shared server with CPython 3.11. They are illustrative; your machine will differ.

| List size | Pair comparisons | Measured time |
|---|---|---|
| 1,000 | about 500,000 | about 20 ms |
| 2,000 | about 2,000,000 | about 85 ms |
| 4,000 | about 8,000,000 | about 340 ms |
| 8,000 | about 32,000,000 | about 1,440 ms |

Every time the input doubles, the time roughly quadruples. At 100,000 items the same pattern predicts about 150 times the 8,000 time, close to four minutes. The set version handled 8,000 items in about 0.5 ms on the same machine, and 1,000,000 items in well under a second.

You cannot time every input size before you ship. You need a way to predict how running time and memory *grow* with the input, by reading the code. That is what complexity analysis and Big-O notation give you.

## Mental model

Think of an algorithm as a machine that does some amount of work for an input of size `n`. Complexity analysis writes that work as a function of `n`, then keeps only the part that matters when `n` is large.

```mermaid
flowchart LR
    C[Code] --> S["Count basic steps as f(n)"]
    S --> D["Keep the fastest-growing term"]
    D --> K["Drop constant factors"]
    K --> B["Big-O class"]
```

Notice the two simplifications. Keeping the fastest-growing term says that for large `n`, 3n² + 50n + 7 behaves like 3n²: at n = 10,000, the 3n² part is 300 million and the rest is about half a million. Dropping the constant says that 3n² and n² grow the same way: both quadruple when `n` doubles. The constant still matters for real speed, but it does not change the *shape* of the curve, and the shape is what decides whether a solution survives large inputs.

A **basic step** is anything that takes a fixed amount of time regardless of `n`: an arithmetic operation, a comparison, reading `a[i]`, assigning a variable. Some things look like one step but are not, which is where most analysis mistakes come from.

## Counting work in code

### Loops, in sequence and nested

Three rules cover most code:

1. **Sequential blocks add.** A loop of `n` steps followed by another loop of `n` steps is 2n, which is O(n).
2. **Nested loops multiply.** A loop of `n` iterations, each running a loop of `n` steps, is n × n = O(n²).
3. **Halving loops are logarithmic.** A loop that halves `n` each time runs about log₂ n times, because you can halve 1,000,000 only about 20 times before reaching 1.

```mermaid
flowchart TD
    A["Loop A: n steps"] --> B["Loop B: n steps"]
    B --> R1["A then B: n + n = O(n)"]
    O["Outer loop: n times"] --> I["Inner loop: n steps each"]
    I --> R2["Nested: n × n = O(n²)"]
    H["Halve n until 1"] --> R3["About log₂ n rounds"]
```

Notice that the difference between sequence and nesting is the difference between adding and multiplying. Two loops one after the other are cheap. The same two loops, one inside the other, are expensive.

Here is a step counter you can run. Each function returns how many times its innermost line ran.

```python
def linear(n: int) -> int:
    steps = 0
    for _ in range(n):
        steps += 1
    return steps


def nested_pairs(n: int) -> int:
    """Every pair i < j, as in the brute force duplicate check."""
    steps = 0
    for i in range(n):
        for j in range(i + 1, n):
            steps += 1
    return steps


def halving(n: int) -> int:
    steps = 0
    while n > 1:
        n //= 2
        steps += 1
    return steps


for n in (8, 1_000, 1_000_000):
    print(n, linear(n), halving(n), n * (n - 1) // 2)

assert linear(1000) == 1000
assert nested_pairs(1000) == 1000 * 999 // 2      # 499,500: still O(n^2)
assert halving(1_000_000) == 19                    # floor(log2(10^6))
```

The pair loop runs n(n − 1)/2 times, which is about n²/2. The half does not change the class: it is still O(n²).

### Hidden loops inside one line

Some single lines hide a loop over the data. The Python wiki's TimeComplexity page lists the costs; these are the ones that catch people most often:

| Operation | Looks like | Actually costs |
|---|---|---|
| `x in some_list` | one check | O(n): scans the list |
| `x in some_set` or `some_dict` | one check | O(1) on average |
| `some_list.insert(0, x)`, `some_list.pop(0)` | one step | O(n): shifts every item |
| `some_list.append(x)`, `some_list.pop()` | one step | O(1) amortised |
| `a + b` for lists, `a[i:j]` slicing | one step | O(len of result): copies |
| `sorted(xs)`, `xs.sort()` | one call | O(n log n) |
| `min(xs)`, `sum(xs)`, `list(gen)` | one call | O(n) |

A loop of `n` iterations that does `x in some_list` each time is O(n²), even though only one `for` appears in the code.

## Big-O, Big-Omega and Big-Theta

### The definitions, in plain words

Let `f(n)` be the work your code does.

- **f(n) = O(g(n))** means f grows *no faster* than g: there are constants c > 0 and n₀ such that f(n) ≤ c · g(n) for every n ≥ n₀. It is an upper bound.
- **f(n) = Ω(g(n))** means f grows *at least as fast* as g: f(n) ≥ c · g(n) for all large n. It is a lower bound.
- **f(n) = Θ(g(n))** means both: f and g grow at the same rate, up to constant factors.

Take f(n) = 3n² + 50n + 7. With c = 4 and n₀ = 51, 3n² + 50n + 7 ≤ 4n² holds for every n ≥ 51, so f(n) = O(n²). It is also Ω(n²) (take c = 3), so it is Θ(n²). It is *also* technically O(n³), because an upper bound can be loose, but that statement is true and useless.

In interviews and most engineering talk, people say "O(n²)" when they mean the tight bound, Θ(n²). That is fine, as long as you give the tightest bound you can justify.

### Growth rates with real numbers

The classes you will meet most, ordered from slow-growing to fast-growing:

| Class | Name | Example | Steps at n = 1,000 | Steps at n = 1,000,000 |
|---|---|---|---|---|
| O(1) | constant | index into a list | 1 | 1 |
| O(log n) | logarithmic | binary search | about 10 | about 20 |
| O(n) | linear | one pass | 1,000 | 1,000,000 |
| O(n log n) | linearithmic | good comparison sorts | about 10,000 | about 20,000,000 |
| O(n²) | quadratic | all pairs | 1,000,000 | 10¹² |
| O(2ⁿ) | exponential | all subsets | about 10³⁰¹ | not computable |

Assume, for illustration, 10⁸ simple steps per second. Then n log n at a million items is a fraction of a second, while n² at a million items is 10⁴ seconds, nearly three hours. The gap between classes is not a percentage; it is the difference between instant and impossible.

```anim
{
  "type": "bars",
  "title": "Steps for four growth rates",
  "unit": "steps",
  "max": 1024,
  "frames": [
    {"bars": [{"label": "log2 n", "value": 2}, {"label": "n", "value": 4}, {"label": "n log2 n", "value": 8}, {"label": "n^2", "value": 16}], "caption": "n = 4: log n is 2, n log n is 8, n squared is 16."},
    {"bars": [{"label": "log2 n", "value": 3}, {"label": "n", "value": 8}, {"label": "n log2 n", "value": 24}, {"label": "n^2", "value": 64}], "caption": "n = 8: log n is 3, n log n is 24, n squared is 64."},
    {"bars": [{"label": "log2 n", "value": 4}, {"label": "n", "value": 16}, {"label": "n log2 n", "value": 64}, {"label": "n^2", "value": 256}], "caption": "n = 16: log n is 4, n log n is 64, n squared is 256."},
    {"bars": [{"label": "log2 n", "value": 5}, {"label": "n", "value": 32}, {"label": "n log2 n", "value": 160}, {"label": "n^2", "value": 1024}], "caption": "n = 32: log n is 5, n log n is 160, n squared is 1024.", "highlight": ["n^2"]}
  ]
}
```

Notice how the n² bar runs away. At n = 4 it is only four times n; at n = 32 it is 32 times n. The log bar barely moves at all.

### Best, worst and average case

The same code can do very different amounts of work on different inputs of the same size. The duplicate check returns early if the first two items match, and scans every pair if there are no duplicates. So be explicit:

- **Worst case:** the most work for any input of size `n`. This is the default when people say "the complexity".
- **Average case:** expected work over a stated distribution of inputs, such as random order. Hash table lookups are O(1) on average but O(n) in the worst case.
- **Best case:** rarely useful on its own, since almost any algorithm is fast on some lucky input.

## Measuring real code

Big-O predicts growth, not seconds. To learn the constant factors you must measure. Two rules keep measurements honest: time the same function at several sizes, and repeat each timing and keep the minimum, because the minimum is the run with the least interference from other programs.

```python
import random
import time


def has_dup_pairs(nums: list[int]) -> bool:
    """Time O(n^2), space O(1)."""
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            if nums[i] == nums[j]:
                return True
    return False


def has_dup_set(nums: list[int]) -> bool:
    """Time O(n) average, space O(n)."""
    seen = set()
    for x in nums:
        if x in seen:
            return True
        seen.add(x)
    return False


def best_time(func, arg, repeats: int = 3) -> float:
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        func(arg)
        best = min(best, time.perf_counter() - start)
    return best


rng = random.Random(1)
for n in (250, 500, 1000):
    nums = rng.sample(range(10 * n), n)      # distinct values: worst case
    assert has_dup_pairs(nums) is False and has_dup_set(nums) is False
    print(f"n={n:>5}  pairs {best_time(has_dup_pairs, nums) * 1000:7.2f} ms"
          f"  set {best_time(has_dup_set, nums) * 1000:6.3f} ms")
```

For more careful work, the standard library's `timeit` module handles repetition and timer choice for you. Here are the larger measurements from the opening table as an animation.

```anim
{
  "type": "bars",
  "title": "Measured: nested-loop duplicate check",
  "unit": "ms",
  "frames": [
    {"bars": [{"label": "n = 1000", "value": 20}], "caption": "n = 1000 takes about 20 ms."},
    {"bars": [{"label": "n = 1000", "value": 20}, {"label": "n = 2000", "value": 85}], "caption": "Double n to 2,000: about 85 ms, roughly 4 times longer."},
    {"bars": [{"label": "n = 1000", "value": 20}, {"label": "n = 2000", "value": 85}, {"label": "n = 4000", "value": 340}], "caption": "n = 4,000: about 340 ms. Four times again."},
    {"bars": [{"label": "n = 1000", "value": 20}, {"label": "n = 2000", "value": 85}, {"label": "n = 4000", "value": 340}, {"label": "n = 8000", "value": 1440}], "caption": "n = 8,000: about 1,440 ms. Doubling n quadruples the time.", "highlight": ["n = 8000"]}
  ],
  "caption": "Measured on one machine with CPython 3.11; illustrative only."
}
```

Notice the ratio between neighbouring bars, not the bars themselves: about 4 each time `n` doubles. That ratio is the fingerprint of O(n²). A linear algorithm would show a ratio near 2, and an O(n log n) algorithm a little over 2.

> [!NOTE]
> Measured times depend on the machine, the Python version and whatever else is running. Treat every number in this lesson as illustrative, and compare ratios rather than absolute values.

## Amortised cost and space

### Amortised analysis: averaging over a sequence

A Python list keeps its items in one block of memory with some spare room at the end. Appending usually writes into the spare room: O(1). When the room runs out, the list allocates a bigger block and copies every item across: O(n) for that one append.

So is append O(1) or O(n)? **Amortised analysis** answers by averaging the cost over a whole sequence of operations, in the worst case. It is not an average over random inputs; it is a guarantee about any sequence.

Take a simplified array that starts with capacity 1 and doubles when full. Count the item copies over 8 appends:

```anim
{
  "type": "table",
  "title": "Doubling array: copies per append",
  "columns": ["append", "capacity", "copies", "total copies", "per append"],
  "frames": [
    {"rows": [["1", "1", "0", "0", "0.00"]], "caption": "Append 1: room left, no copies."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"]], "highlight": [[1, 2]], "caption": "Append 2: full, so grow to 2 and copy 1 item."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"], ["3", "4", "2", "3", "1.00"]], "highlight": [[2, 2]], "caption": "Append 3: full, so grow to 4 and copy 2 items."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"], ["3", "4", "2", "3", "1.00"], ["4", "4", "0", "3", "0.75"]], "caption": "Append 4: room left, no copies."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"], ["3", "4", "2", "3", "1.00"], ["4", "4", "0", "3", "0.75"], ["5", "8", "4", "7", "1.40"]], "highlight": [[4, 2]], "caption": "Append 5: full, so grow to 8 and copy 4 items."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"], ["3", "4", "2", "3", "1.00"], ["4", "4", "0", "3", "0.75"], ["5", "8", "4", "7", "1.40"], ["6", "8", "0", "7", "1.17"]], "caption": "Append 6: room left, no copies."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"], ["3", "4", "2", "3", "1.00"], ["4", "4", "0", "3", "0.75"], ["5", "8", "4", "7", "1.40"], ["6", "8", "0", "7", "1.17"], ["7", "8", "0", "7", "1.00"]], "caption": "Append 7: room left, no copies."},
    {"rows": [["1", "1", "0", "0", "0.00"], ["2", "2", "1", "1", "0.50"], ["3", "4", "2", "3", "1.00"], ["4", "4", "0", "3", "0.75"], ["5", "8", "4", "7", "1.40"], ["6", "8", "0", "7", "1.17"], ["7", "8", "0", "7", "1.00"], ["8", "8", "0", "7", "0.88"]], "caption": "After 8 appends: 7 copies in total, under 1 copy per append.", "highlightRows": [7]}
  ]
}
```

Notice that the expensive appends (2, 3 and 5) get rarer as the array grows, because each doubling buys as much free room as the array already holds. After `n` appends the copies total 1 + 2 + 4 + … up to below n, which is less than 2n. Spread over `n` appends, that is fewer than 2 copies per append: O(1) amortised.

```python
class DoublingArray:
    """Toy dynamic array that counts item copies. Append is O(1) amortised."""

    def __init__(self) -> None:
        self.capacity, self.size, self.copies = 1, 0, 0
        self.slots = [None]

    def append(self, value) -> None:
        if self.size == self.capacity:
            self.capacity *= 2
            new = [None] * self.capacity
            for i in range(self.size):          # the O(n) copy
                new[i] = self.slots[i]
                self.copies += 1
            self.slots = new
        self.slots[self.size] = value
        self.size += 1


for n in (8, 1_000, 1_000_000):
    arr = DoublingArray()
    for v in range(n):
        arr.append(v)
    assert arr.copies < 2 * n
    print(n, "appends,", arr.copies, "copies,", round(arr.copies / n, 2), "per append")
```

The growth factor does not have to be 2. Any constant factor above 1 gives O(1) amortised append. CPython's list grows by a smaller factor, roughly an eighth plus a few slots each time (lesson 3 shows measured numbers). What does *not* work is growing by a fixed amount, say 10 slots each time. Then you copy about n/10 times, each copy costs up to n, and the total is O(n²), or O(n) per append.

### Space complexity

Space complexity counts memory the same way time complexity counts steps. Usually you report **auxiliary space**: the extra memory beyond the input.

- A few variables: O(1).
- A set or dict that may hold every item: O(n).
- A 2D table of `n` by `m`: O(n · m).
- Recursion: each active call holds a stack frame, so a recursion `d` levels deep uses O(d) space even with no data structures. Lesson 5 covers this.

```mermaid
flowchart TD
    Q{"Which bound are you stating?"} --> W["Worst case: any input of size n"]
    Q --> A["Average case: over random inputs"]
    Q --> M["Amortised: total over a sequence, divided by its length"]
    W --> E1["Pair duplicate check: O(n²)"]
    A --> E2["Set lookup: O(1) average"]
    M --> E3["List append: O(1) amortised"]
```

Notice that the three kinds of bound answer different questions. Saying "append is O(1)" without "amortised" hides the occasional O(n) append, which can matter for latency-sensitive code even though the total is linear.

## Worked example

**Problem: common values.** Given two lists of integers `a` (length `n`) and `b` (length `m`), return the sorted list of distinct values that appear in both. Sizes up to 10⁵ each.

**Brute force.** For each value in `a`, check whether it is in `b`, and whether we already recorded it.

```python
import random


def common_brute(a: list[int], b: list[int]) -> list[int]:
    """Time O(n * (m + k)) where k <= min(n, m) is the output size; space O(k)."""
    out = []
    for x in a:                         # n iterations
        if x in b and x not in out:     # O(m) scan, then O(k) scan
            out.append(x)
    return sorted(out)


def common_sorted(a: list[int], b: list[int]) -> list[int]:
    """Sort both, then walk them together. Time O(n log n + m log m), space O(n + m)."""
    a, b = sorted(a), sorted(b)
    i = j = 0
    out = []
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            if not out or out[-1] != a[i]:
                out.append(a[i])
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    return out


def common_set(a: list[int], b: list[int]) -> list[int]:
    """Hash both. Time O(n + m + k log k) average, space O(n + m)."""
    return sorted(set(a) & set(b))


assert common_brute([3, 1, 3, 2], [2, 3, 3, 9]) == [2, 3]
assert common_sorted([], [1]) == [] and common_set([5], [5, 5]) == [5]
rng = random.Random(4)
for _ in range(2000):
    a = [rng.randint(0, 6) for _ in range(rng.randint(0, 7))]
    b = [rng.randint(0, 6) for _ in range(rng.randint(0, 7))]
    want = common_brute(a, b)
    assert common_sorted(a, b) == want and common_set(a, b) == want, (a, b)
print("three versions agree")
```

**Analyse the brute force.** The loop runs `n` times. Inside, `x in b` scans up to `m` items, and `x not in out` scans up to `k` items, where `k` is the number of common values. Then the final sort costs O(k log k). The total is O(n · m) when `m` dominates `k`, which it always can. For n = m = 10⁵ that is 10¹⁰ steps: too slow.

**Find the waste.** The inner `x in b` is a search, repeated `n` times over the same list. Two standard fixes:

- **Sort, then merge.** Sorting costs O(n log n + m log m). The merge walk moves `i` or `j` forward on every step, so it takes at most n + m steps. Total: O(n log n + m log m).
- **Hash.** Building each set is O(n) and O(m) on average, the intersection is O(min(n, m)) on average, and sorting the output is O(k log k). Total: O(n + m + k log k) on average.

**Measure.** Two random lists of distinct-ish values in the range 0 to 10⁹, with 100 values planted in both. Timings from one machine, best of 3, CPython 3.11, illustrative:

| n = m | Brute force | Sort and merge | Sets |
|---|---|---|---|
| 10,000 | about 500 ms | about 6 ms | about 1 ms |
| 20,000 | about 2,100 ms | about 13 ms | about 2.3 ms |

**Check the ratios.** Doubling `n` and `m` multiplied the brute force by about 4.2, as O(n · m) predicts. Sort-and-merge roughly doubled, slightly more than 2, as O(n log n) predicts. Sets roughly doubled too. At 10⁵ each, the brute force extrapolates to about 50 seconds; the other two stay well under a second.

**Space.** The brute force uses O(k). The other two use O(n + m) for the sorted copies or the sets. If memory were tight and the lists could be sorted in place, the merge approach could drop to O(k) extra beyond the sort's own temporary space. Stating that trade-off is part of the answer.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Big-O analysis | Predicts growth from code alone | Hides constants and small-n behaviour | Choosing between approaches for large inputs |
| Measuring with timers | Real constants on real hardware | Noisy; tells you nothing about unseen sizes | Choosing between approaches of the same class |
| Worst-case bound | A guarantee for every input | Can be pessimistic | Latency limits, adversarial input |
| Average or amortised bound | Reflects typical total cost | Individual operations can spike | Throughput matters more than single-operation latency |
| Trading space for time | Often turns O(n²) into O(n) | Extra memory | Memory is cheaper than time, the usual case |

Failure modes:

- **Hidden linear operations.** `in` on a list, `pop(0)`, `insert(0, x)`, slicing and `+` on lists inside a loop silently add a factor of `n`.
- **Off-by-one in counting.** Treating `range(i + 1, n)` as "less than n" and therefore O(n) misses that it sits inside another loop. Count the nesting, not the brackets.
- **Mutation while iterating.** Calling `nums.remove(x)` inside `for x in nums` both skips items and costs O(n) per call, turning a clean pass into an incorrect O(n²).
- **Ignoring two input sizes.** Writing O(n²) for code that is really O(n · m) hides that one list may be tiny. Name each size.
- **Small-n surprises.** An O(n log n) algorithm with large constants can lose to an O(n²) one for small inputs. That is why real sort routines often switch to insertion sort for short runs.

## Common mistakes

- **Dropping a nested loop because it is short:** an inner loop over the remaining items is still O(n), so the whole thing is O(n²). Count iterations as a function of `n`.
- **Treating `x in list` as O(1):** a membership test on a list scans it. Convert to a set first if you test many values.
- **Saying "append is O(1)" without "amortised":** single appends can take O(n) when the list resizes. Say "amortised O(1)".
- **Forgetting the recursion stack in space:** a recursive function with no data structures still uses O(depth) memory. Include it.
- **Comparing absolute timings across machines:** numbers from a laptop and a server are not comparable. Compare ratios on one machine.
- **Quoting O(n³) when Θ(n²) is true:** a loose upper bound is technically correct and gives no information. Give the tightest bound you can justify.

## In an interview

Complexity is part of every coding answer. You will be asked "what is the time and space complexity?" for each solution, and often "can you do better?"

**Pattern cues.** One loop over the data is O(n). A loop inside a loop over the same data is O(n²). A halving loop or binary search is O(log n). Sorting is O(n log n). A hash set or map trades O(n) memory for O(1) average lookups. Recursion that branches twice per level, like naive Fibonacci, is exponential.

**How to talk through it.** Name the input sizes ("let n be the length of `a` and m the length of `b`"). Walk the code from the outside in: "the outer loop runs n times; inside, `x in b` is a linear scan of m; so O(n · m)". State time and auxiliary space separately. For hash-based code, say "average" and mention the worst case if asked. For dynamic arrays, say "amortised".

Likely follow-ups:

- **"Why is appending to a list O(1) if it sometimes copies everything?"** Because the capacity grows geometrically, the total copying over `n` appends is under a constant times `n`, so each append is O(1) amortised.
- **"Is O(2n) different from O(n)?"** No. Constant factors are dropped. The 2 may still matter in practice, and you can say so.
- **"Your solution is O(n log n). Can it be O(n)?"** Ask whether the log comes from sorting or searching, and whether a hash map or a counting approach over a small value range can replace it.

## Practice

1. What is the time complexity of this code, in terms of `n`?

```python
def mystery(n: int) -> int:
    total = 0
    i = 1
    while i < n:            # i doubles each round
        for _ in range(n):  # n steps each round
            total += 1
        i *= 2
    return total


assert mystery(16) == 64   # 4 rounds of 16
```

> [!TIP]
> **Answer:** The outer loop doubles `i`, so it runs about log₂ n times. Each round runs `n` inner steps. Total O(n log n) time and O(1) space. For n = 16: 4 rounds × 16 = 64 steps.

2. A dynamic array grows by adding 1,000 slots whenever it is full, instead of doubling. What is the total cost of `n` appends, and the amortised cost per append?

> [!TIP]
> **Answer:** It resizes about n / 1,000 times. The resizes copy 1,000, 2,000, 3,000 and so on items, which sums to about n² / 2,000. That is O(n²) in total and O(n) amortised per append. Only geometric growth gives O(1) amortised.

3. A function builds a set of all `n` items, then for each item checks `x + 1 in the_set`. State its time and space complexity.

> [!TIP]
> **Answer:** Building the set is O(n) average time. The second loop does `n` lookups at O(1) average each, so O(n). Total O(n) average time and O(n) auxiliary space. The worst case for hash lookups is O(n) each, giving O(n²), but that needs adversarial collisions.

## Recap

- Complexity describes how work grows with input size; Big-O keeps the fastest-growing term and drops constants.
- Sequential blocks add, nested loops multiply, halving loops are logarithmic.
- Watch for hidden linear operations: `in` on a list, `pop(0)`, slicing, list `+`.
- O is an upper bound, Ω a lower bound, Θ both; give the tightest bound you can justify.
- Measure to learn constants, compare ratios not absolute times, and label timings as machine-specific.
- Amortised cost averages a worst-case sequence: geometric growth makes list append O(1) amortised.
- Report auxiliary space, including recursion depth.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 3 defines asymptotic notation precisely; chapter 16 covers amortised analysis.
- [MIT OpenCourseWare 6.006](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): early lectures on asymptotic analysis and dynamic arrays.
- [Python wiki: TimeComplexity](https://wiki.python.org/moin/TimeComplexity): the cost of every common list, set, dict and deque operation in CPython.
- [Python docs: timeit](https://docs.python.org/3/library/timeit.html): the standard tool for timing small pieces of code.
