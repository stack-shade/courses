---
title: "Prefix sums and difference arrays"
slug: "08-prefix-sums"
number: 8
module: "patterns"
summary: "Answer range sums in O(1) after O(n) setup, count subarrays with a target sum using a hash map, and apply range updates with difference arrays."
objectives:
  - "Build and query prefix sums"
  - "Count subarrays with a target sum"
  - "Apply range updates with difference arrays"
prerequisites: ["04-hash-maps-and-sets", "07-sliding-window"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python docs: itertools.accumulate"
    url: "https://docs.python.org/3/library/itertools.html#itertools.accumulate"
---

## Why this matters

An analytics dashboard stores daily revenue for 1,000,000 days of shop data across many stores. Users drag a date range and the dashboard shows total revenue for that range. On a busy day the dashboard answers 100,000 such queries.

Summing each range from scratch costs up to 1,000,000 additions per query. In the worst case that is 100,000 × 1,000,000 = 10¹¹ additions per day of traffic.

A prefix sum array costs 1,000,000 additions once, up front. After that, every range total is one subtraction. The day's traffic costs 100,000 subtractions. That is a million times less work for the queries, paid for with one extra array.

The same idea, plus a hash map, answers "how many stretches of days had revenue exactly k" in one pass, even when some days have refunds and negative revenue. That is the case the sliding window from lesson 07 could not handle. And its mirror image, the difference array, applies thousands of "add v to every day from l to r" updates in O(1) each.

## Mental model

Think of a car's odometer. It shows the total distance since the car was new. You never add up every trip to find how far you drove last week: you read the odometer at the end of the week and subtract the reading at the start.

A prefix sum array is an odometer for an array. `P[i]` is the sum of the first `i` elements, so `P[0] = 0` and `P[n]` is the total.

```mermaid
flowchart LR
    A["a: 3, -1, 4, 2, -2, 5"] --> P["P: 0, 3, 2, 6, 8, 6, 11"]
    P --> Q["sum of a[l..r] = P[r+1] - P[l]"]
    Q --> E["a[2..4]: P[5] - P[2] = 6 - 2 = 4"]
```

Notice the shift by one. `P` has n + 1 entries, and `P[i]` covers `a[0]` to `a[i - 1]`. That extra leading zero removes every special case for ranges that start at index 0.

Everything in this lesson is one of three moves:

| Move | Precompute | Query or update | Use it for |
|---|---|---|---|
| Prefix sum | O(n) once | Range sum in O(1) | Many range-sum queries on fixed data |
| Prefix sum plus hash map | One pass, O(n) | Counts as you go | Subarrays with sum k, divisible by k, balanced |
| Difference array | O(1) per range update | O(n) once to rebuild | Many range updates, then read everything |

Signals that point to this lesson's tools:

- **Many questions about ranges of the same data.** Precompute once, answer each in O(1).
- **"Subarray sum equals", "divisible by", "as many as".** A condition on the sum of a contiguous range, especially when values can be negative, is a prefix difference in disguise.
- **Many "add to a range" operations followed by reads.** That is a difference array.
- **A brute force with `sum(a[l:r])` inside a loop.** The inner sum is exactly what a prefix array removes.

If the data changes between every query, none of these tools fit on their own; see the trade-offs table below.

## Building and querying prefix sums

The build is one loop. Each entry is the previous entry plus one element.

```python
from itertools import accumulate


def prefix_sums(a: list[int]) -> list[int]:
    """P[i] = a[0] + ... + a[i-1]. Time O(n), space O(n)."""
    p = [0] * (len(a) + 1)
    for i, x in enumerate(a):
        p[i + 1] = p[i] + x
    return p


def range_sum(p: list[int], l: int, r: int) -> int:
    """Sum of a[l..r], inclusive, using the prefix array. Time O(1)."""
    return p[r + 1] - p[l]


a = [3, -1, 4, 2, -2, 5]
p = prefix_sums(a)
assert p == [0, 3, 2, 6, 8, 6, 11]
assert range_sum(p, 2, 4) == 4
assert range_sum(p, 0, 5) == sum(a)
assert list(accumulate(a, initial=0)) == p      # the standard-library version
```

```anim
{
  "type": "array",
  "title": "Build a prefix sum array, then answer a range query",
  "frames": [
    {"values": [0, "?", "?", "?", "?", "?", "?"], "pointers": {"i": 0}, "highlight": [0], "caption": "Input a = [3, -1, 4, 2, -2, 5]. P has n + 1 cells. P[0] = 0."},
    {"values": [0, 3, "?", "?", "?", "?", "?"], "pointers": {"i": 1}, "highlight": [1], "done": [0], "caption": "P[1] = P[0] + a[0] = 0 + 3 = 3."},
    {"values": [0, 3, 2, "?", "?", "?", "?"], "pointers": {"i": 2}, "highlight": [2], "done": [0, 1], "caption": "P[2] = P[1] + a[1] = 3 + -1 = 2."},
    {"values": [0, 3, 2, 6, "?", "?", "?"], "pointers": {"i": 3}, "highlight": [3], "done": [0, 1, 2], "caption": "P[3] = P[2] + a[2] = 2 + 4 = 6."},
    {"values": [0, 3, 2, 6, 8, "?", "?"], "pointers": {"i": 4}, "highlight": [4], "done": [0, 1, 2, 3], "caption": "P[4] = P[3] + a[3] = 6 + 2 = 8."},
    {"values": [0, 3, 2, 6, 8, 6, "?"], "pointers": {"i": 5}, "highlight": [5], "done": [0, 1, 2, 3, 4], "caption": "P[5] = P[4] + a[4] = 8 + -2 = 6."},
    {"values": [0, 3, 2, 6, 8, 6, 11], "pointers": {"i": 6}, "highlight": [6], "done": [0, 1, 2, 3, 4, 5], "caption": "P[6] = P[5] + a[5] = 6 + 5 = 11."},
    {"values": [0, 3, 2, 6, 8, 6, 11], "pointers": {"l": 2, "r+1": 5}, "highlight": [2, 5], "muted": [0, 1, 3, 4, 6], "caption": "Sum of a[2..4] = P[5] - P[2] = 6 - 2 = 4. One subtraction."}
  ]
}
```

Notice that the query in the last frame reads only two cells, wherever the range sits and however long it is.

Python's `itertools.accumulate(a, initial=0)` builds the same array in one call; the `initial` argument was added in Python 3.8. Use whichever reads better.

> [!NOTE]
> Python integers never overflow, so `P[n]` can grow as large as it likes. In Java, C++ or Go, a prefix sum of 1,000,000 values up to 10⁹ reaches 10¹⁵, which overflows a 32-bit integer. Use 64-bit integers for prefix arrays in those languages.

### Two dimensions

The same idea works on a grid. `P[i][j]` holds the sum of the rectangle from the top-left corner to row `i − 1`, column `j − 1`. A rectangle sum then needs four lookups, by inclusion and exclusion.

```mermaid
flowchart LR
    BIG["P[r2+1][c2+1]: whole corner rectangle"] --> MINUS1["minus P[r1][c2+1]: rows above"]
    MINUS1 --> MINUS2["minus P[r2+1][c1]: columns to the left"]
    MINUS2 --> PLUS["plus P[r1][c1]: corner removed twice"]
```

Notice the last step. The top-left corner block is inside both strips you subtracted, so you add it back once.

```python
def prefix_2d(grid: list[list[int]]) -> list[list[int]]:
    """(R+1) x (C+1) prefix table. Time and space O(R*C)."""
    rows, cols = len(grid), len(grid[0]) if grid else 0
    p = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows):
        for j in range(cols):
            p[i + 1][j + 1] = grid[i][j] + p[i][j + 1] + p[i + 1][j] - p[i][j]
    return p


def rect_sum(p: list[list[int]], r1: int, c1: int, r2: int, c2: int) -> int:
    """Sum of grid[r1..r2][c1..c2], inclusive. Time O(1)."""
    return p[r2 + 1][c2 + 1] - p[r1][c2 + 1] - p[r2 + 1][c1] + p[r1][c1]


g = [[1, 2, 3],
     [4, 5, 6],
     [7, 8, 9]]
p2 = prefix_2d(g)
assert rect_sum(p2, 1, 1, 2, 2) == 5 + 6 + 8 + 9
assert rect_sum(p2, 0, 0, 2, 2) == 45
```

Image processing uses this table under the name **summed-area table** or integral image, for fast box blurs and feature detection.

## Counting subarrays with a target sum

Here is the question the sliding window could not answer: how many contiguous subarrays sum to exactly `k`, when values may be negative?

Rewrite the condition with prefix sums. The subarray `a[l..r]` sums to `k` exactly when `P[r + 1] − P[l] = k`, which is the same as `P[l] = P[r + 1] − k`.

So walk left to right with a running prefix sum. At each position, ask: **how many earlier prefixes equal the current prefix minus k?** Each one is the start of a subarray that ends here and sums to `k`. A hash map from prefix value to how many times you have seen it answers that in O(1).

```python
def count_subarrays_with_sum(a: list[int], k: int) -> int:
    """Number of contiguous subarrays summing to k. Works with negatives.

    Time O(n), space O(n) for the map.
    """
    seen = {0: 1}          # the empty prefix, so subarrays starting at 0 count
    run = 0
    count = 0
    for x in a:
        run += x
        count += seen.get(run - k, 0)
        seen[run] = seen.get(run, 0) + 1
    return count


assert count_subarrays_with_sum([1, 2, -1, 3, -2, 3], 3) == 5
assert count_subarrays_with_sum([0, 0, 0], 0) == 6
assert count_subarrays_with_sum([], 1) == 0
```

```anim
{
  "type": "array",
  "title": "Count subarrays that sum to 3",
  "frames": [
    {"values": [1, 2, -1, 3, -2, 3], "caption": "Count subarrays summing to 3. Start with prefix 0 seen once."},
    {"values": [1, 2, -1, 3, -2, 3], "pointers": {"i": 0}, "highlight": [0], "muted": [1, 2, 3, 4, 5], "caption": "Prefix 1. Need earlier prefix -2: seen 0 times. Count 0."},
    {"values": [1, 2, -1, 3, -2, 3], "pointers": {"i": 1}, "highlight": [1], "muted": [2, 3, 4, 5], "caption": "Prefix 3. Need earlier prefix 0: seen 1 time. Count 1."},
    {"values": [1, 2, -1, 3, -2, 3], "pointers": {"i": 2}, "highlight": [2], "muted": [3, 4, 5], "caption": "Prefix 2. Need earlier prefix -1: seen 0 times. Count 1."},
    {"values": [1, 2, -1, 3, -2, 3], "pointers": {"i": 3}, "highlight": [3], "muted": [4, 5], "caption": "Prefix 5. Need earlier prefix 2: seen 1 time. Count 2."},
    {"values": [1, 2, -1, 3, -2, 3], "pointers": {"i": 4}, "highlight": [4], "muted": [5], "caption": "Prefix 3. Need earlier prefix 0: seen 1 time. Count 3."},
    {"values": [1, 2, -1, 3, -2, 3], "pointers": {"i": 5}, "highlight": [5], "caption": "Prefix 6. Need earlier prefix 3: seen 2 times. Count 5."},
    {"values": [1, 2, -1, 3, -2, 3], "done": [0, 1, 2, 3, 4, 5], "caption": "5 subarrays sum to 3. One pass, one dictionary lookup per element."}
  ]
}
```

Notice the last element: the prefix is 6, and the prefix 3 was seen twice earlier, so two subarrays end there at once (`[3]` and `[-1, 3, -2, 3]`). The order of the two map lines matters too: look up first, then record the current prefix, so a subarray never has zero length.

```mermaid
flowchart TD
    X["Read a[i], run += a[i]"] --> L["Look up seen[run - k]"]
    L --> C["count += that many"]
    C --> S["seen[run] += 1"]
    S --> X
```

Notice that the map is updated after the lookup. Swapping those two steps would count the empty subarray whenever k = 0.

### Why the counting pass is correct

State the invariant: **before processing `a[i]`, `seen[v]` is the number of indices `j` from 0 to `i` with `P[j] = v`.** It holds at the start, because only the empty prefix `P[0] = 0` exists. At step `i`, the current running total is `P[i + 1]`. Every subarray that ends at `i` starts at some `l` from 0 to `i`, and it sums to `k` exactly when `P[l] = P[i + 1] − k`. The map counts precisely those `l`, so the lookup adds exactly the subarrays ending at `i`. Then recording `P[i + 1]` restores the invariant for the next step.

Every subarray has exactly one end index, so summing over all `i` counts each subarray once. Nothing in this argument needs the values to be positive, which is why the method works where the sliding window does not.

The cost is memory. The map can hold up to n + 1 distinct prefix values, so space is O(n). Each step does one lookup and one insert, both O(1) on average for a hash map, so time is O(n) expected.

### Variations on the same idea

Change what the map stores, and the same pass answers other questions.

**Longest subarray with sum k.** Store the *first* index where each prefix value appears. At position `i`, if the prefix `run − k` was first reached at index `j`, then `a[j + 1..i]` sums to `k` and has length `i − j`. Seed the map with `first[0] = −1`, the empty prefix before index 0.

```python
def longest_subarray_with_sum(a: list[int], k: int) -> int:
    """Length of the longest subarray summing to k, 0 if none. O(n) time and space."""
    first = {0: -1}
    run = 0
    best = 0
    for i, x in enumerate(a):
        run += x
        if run - k in first:
            best = max(best, i - first[run - k])
        first.setdefault(run, i)       # keep the earliest index only
    return best


assert longest_subarray_with_sum([1, -1, 5, -2, 3], 3) == 4
assert longest_subarray_with_sum([2, 2], 1) == 0
```

**Subarrays with sum divisible by m.** Two prefixes with the same remainder mod m bound a subarray whose sum is a multiple of m. Count remainders instead of values. Python's `%` returns a non-negative result for positive m even when the prefix is negative, which saves a common bug in other languages.

```python
def count_divisible(a: list[int], m: int) -> int:
    """Subarrays whose sum is divisible by m (m > 0). O(n) time, O(m) space."""
    seen = {0: 1}
    run = 0
    count = 0
    for x in a:
        run = (run + x) % m
        count += seen.get(run, 0)
        seen[run] = seen.get(run, 0) + 1
    return count


assert count_divisible([4, 5, 0, -2, -3, 1], 5) == 7
```

**Balanced subarrays.** "Longest stretch with as many 0s as 1s" becomes "longest subarray with sum 0" once you map each 0 to −1.

### Beyond sums

The prefix idea works for any operation you can undo. XOR is its own inverse, so a prefix XOR array answers "XOR of `a[l..r]`" as `X[r + 1] ^ X[l]`. Counts work too: a prefix count of vowels in a string answers "how many vowels between positions l and r" in O(1).

Products are trickier. Division undoes multiplication, but a single zero in the array makes division impossible. The classic "product of every element except this one" problem avoids division altogether: it multiplies a prefix product from the left by a suffix product from the right. Both passes are O(n), and the trick generalises to any operation with no inverse, such as max: a prefix max and a suffix max together answer "largest value outside position i" in O(1).

## Difference arrays: range updates in O(1)

Now flip the problem. Instead of many range *queries* on fixed data, you have many range *updates* ("add v to every element from l to r") and you read the array only at the end.

A difference array `d` stores how much each element differs from the one before it. Adding `v` to `a[l..r]` changes only two differences: the step up at `l` and the step down after `r`.

```python
def apply_range_adds(n: int, updates: list[tuple[int, int, int]]) -> list[int]:
    """Apply (l, r, v) = 'add v to a[l..r]' to an all-zero array of length n.

    Time O(n + u) for u updates, space O(n).
    """
    d = [0] * (n + 1)          # one extra cell so r + 1 is always valid
    for l, r, v in updates:
        d[l] += v
        d[r + 1] -= v
    out = []
    run = 0
    for i in range(n):
        run += d[i]
        out.append(run)
    return out


assert apply_range_adds(8, [(1, 4, 3), (3, 6, 2), (0, 2, -1)]) == [-1, 2, 2, 5, 5, 2, 2, 0]
assert apply_range_adds(3, []) == [0, 0, 0]
```

```anim
{
  "type": "array",
  "title": "Range updates with a difference array",
  "frames": [
    {"values": [0, 0, 0, 0, 0, 0, 0, 0, 0], "caption": "Difference array of size n + 1 = 9, all zeros. Apply three range updates."},
    {"values": [0, 3, 0, 0, 0, -3, 0, 0, 0], "pointers": {"l": 1, "r+1": 5}, "highlight": [1, 5], "caption": "Add 3 to a[1..4]: d[1] += 3, d[5] -= 3. Two writes, not 4."},
    {"values": [0, 3, 0, 2, 0, -3, 0, -2, 0], "pointers": {"l": 3, "r+1": 7}, "highlight": [3, 7], "caption": "Add 2 to a[3..6]: d[3] += 2, d[7] -= 2. Two writes, not 4."},
    {"values": [-1, 3, 0, 3, 0, -3, 0, -2, 0], "pointers": {"l": 0, "r+1": 3}, "highlight": [0, 3], "caption": "Add -1 to a[0..2]: d[0] += -1, d[3] -= -1. Two writes, not 3."},
    {"values": [-1, 2, 2, 5, 5, 2, 2, 0], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "A prefix sum over d gives the final array: [-1, 2, 2, 5, 5, 2, 2, 0]."}
  ]
}
```

Notice that each update writes exactly two cells, whatever the range length. The final prefix sum turns the steps back into values. Prefix sum and difference are inverse operations, like integration and differentiation.

To start from a non-zero array `a`, build `d[0] = a[0]` and `d[i] = a[i] − a[i − 1]`, apply the updates, then take the prefix sum.

## Worked example

**Problem.** A bike-rental shop has 6 bikes. It has a list of bookings for days 0 to 9, each as (first day, last day, bikes). Find every day that is overbooked. Then answer the accountant's question: how many bike-days were rented from day 2 to day 7?

Bookings: `(0, 3, 4)`, `(2, 5, 3)`, `(4, 9, 2)`, `(6, 7, 5)`.

**Step 1: brute force.** For each booking, add its bikes to every day it covers. That is O(n) per booking in the worst case: with 10,000 bookings over a 3,650-day horizon, up to 36.5 million additions. Each accountant query then sums a range: O(n) again.

**Step 2: difference array for the bookings.** Each booking is a range add. Write two cells per booking into `d` of length 11:

- `(0, 3, 4)`: `d[0] += 4`, `d[4] −= 4`.
- `(2, 5, 3)`: `d[2] += 3`, `d[6] −= 3`.
- `(4, 9, 2)`: `d[4] += 2`, `d[10] −= 2`.
- `(6, 7, 5)`: `d[6] += 5`, `d[8] −= 5`.

Result: `d = [4, 0, 3, 0, -2, 0, 2, 0, -5, 0, -2]`.

**Step 3: prefix sum to get bikes out per day.** `usage = [4, 4, 7, 7, 5, 5, 7, 7, 2, 2]`. Days 2, 3, 6 and 7 need 7 bikes but the shop has 6, so they are overbooked.

**Step 4: prefix sum of usage for range queries.** `P = [0, 4, 8, 15, 22, 27, 32, 39, 46, 48, 50]`. Bike-days from day 2 to day 7 is `P[8] − P[2] = 46 − 8 = 38`. Check: 7 + 7 + 5 + 5 + 7 + 7 = 38.

```python
from itertools import accumulate


def rental_report(days: int, bikes: int, bookings: list[tuple[int, int, int]]):
    """Return (overbooked days, prefix array of usage). O(days + bookings) time and space."""
    usage = apply_range_adds(days, bookings)
    over = [day for day, used in enumerate(usage) if used > bikes]
    return over, list(accumulate(usage, initial=0))


over, P = rental_report(10, 6, [(0, 3, 4), (2, 5, 3), (4, 9, 2), (6, 7, 5)])
assert over == [2, 3, 6, 7]
assert P[8] - P[2] == 38
```

**Step 5: complexity.** For `u` bookings over `n` days, building usage is O(n + u), and each accountant query is O(1). With 10,000 bookings and 3,650 days, that is about 13,650 steps of setup instead of up to 36.5 million, and every query after that is a single subtraction.

**Step 6: what if the data changes?** Suppose bookings keep arriving while the accountant runs queries. Each new booking changes usage for a range of days, so the prefix array `P` would need an O(n) rebuild after every booking. If bookings and queries interleave thousands of times a day, that rebuild dominates. A Fenwick tree (lesson 19) supports both "add to a range" and "sum a range" in O(log n), at the cost of more code. The prefix-and-difference approach is the right choice when the data is loaded in a batch and then queried.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Recompute each range | No setup, no extra memory | O(n) per query | Few queries, or data changes on every query |
| Prefix sum array | O(1) range query | O(n) memory; any point update costs O(n) to rebuild | Data is fixed and queries are many |
| Prefix sum plus hash map | Exact-sum counting with negatives, one pass | O(n) memory for the map | Count or find subarrays by sum or remainder |
| Difference array | O(1) per range update | Must rebuild with O(n) before reading | Many updates, read once at the end |
| Fenwick or segment tree (lesson 19) | O(log n) updates and queries, mixed freely | More code, larger constants | Updates and queries interleave |

Failure modes:

- **Off-by-one in the shift.** `P[r + 1] − P[l]`, not `P[r] − P[l]`. Test a range that starts at index 0 and one that ends at the last index.
- **Forgetting the empty prefix.** Without `seen = {0: 1}`, subarrays that start at index 0 are never counted.
- **Updating the map before the lookup.** With `k = 0`, every position would count itself as a zero-length subarray.
- **Mixing updates and queries.** A prefix array goes stale after one point update. If updates and queries interleave, use a Fenwick tree.
- **Overflow outside Python.** Prefix sums of large values need 64-bit integers in fixed-width languages.

## Common mistakes

- **Using a sliding window for exact sums with negatives:** the shrink rule is not monotone and you miss subarrays. Use a prefix sum and a hash map.
- **Storing the last index instead of the first for "longest":** a later index gives a shorter subarray. Use `setdefault` so the earliest index wins.
- **Writing `d[r] -= v` instead of `d[r + 1] -= v`:** the last element of the range loses the update. Size `d` as n + 1 and subtract after the range.
- **Rebuilding the prefix array inside a query loop:** it turns O(1) queries into O(n). Build once, outside the loop.
- **Negative remainders in other languages:** in C++ and Java, `-7 % 5` is `-2`. Normalise with `((x % m) + m) % m`. Python already returns 3.
- **Assuming the 2D formula has three terms:** without adding back `P[r1][c1]`, the corner is subtracted twice.

## In an interview

Prefix sums show up whenever the question says "sum of a range", "subarray sum equals k", "divisible by k", "equal number of" or "many queries". The trigger is often a brute force with an inner `sum(a[l:r])` that the interviewer wants removed.

A strong answer defines `P` with the leading zero, writes the range formula, and for counting questions explains the rewrite `P[l] = P[r + 1] − k` before coding. It states O(n) time and O(n) space, and says why a sliding window does not work when values can be negative.

Likely follow-ups:

- **"What if the array changes between queries?"** A point update invalidates up to n prefix entries. Use a Fenwick tree or segment tree for O(log n) updates and queries.
- **"Can you do it in O(1) extra space?"** For counting subarrays with sum k on arbitrary integers, not in general; the map is the memory cost of handling negatives. With only positive values, a sliding window uses O(1).
- **"How would you handle a 2D grid?"** Build a summed-area table and use inclusion and exclusion with four lookups.

## Practice

1. Given `a = [2, 4, -2, 1, 6]`, build the prefix array and use it to find the sum of `a[1..3]`.

> [!TIP]
> **Answer:** `P = [0, 2, 6, 4, 5, 11]`. The sum of `a[1..3]` is `P[4] − P[1] = 5 − 2 = 3`. Check: 4 − 2 + 1 = 3. Building is O(n) time and space; the query is O(1).

2. A binary list contains only 0s and 1s. Find the length of the longest stretch with as many 0s as 1s. For `[0, 1, 1, 0, 1, 1, 1, 0]` the answer is 4.

> [!TIP]
> **Answer:** Replace each 0 with −1. A balanced stretch now has sum 0. Run the longest-subarray-with-sum-k pass with `k = 0`, storing the first index of each prefix value. The stretch `[0, 1, 1, 0]` at the start gives 4. O(n) time, O(n) space.

3. You receive 200,000 commands of the form "add v to positions l to r" on an array of 100,000 zeros, followed by one request to print the array. Compare a direct approach with a difference array.

> [!TIP]
> **Answer:** Direct updates cost up to 100,000 additions each, so up to 2 × 10¹⁰ operations. A difference array costs 2 writes per command, 400,000 in total, plus one 100,000-step prefix sum at the end. O(n + u) time, O(n) space.

## Recap

- A prefix array `P` with a leading zero answers any range sum as `P[r + 1] − P[l]` in O(1), after O(n) setup.
- Counting subarrays with sum k becomes "how many earlier prefixes equal `run − k`", answered with a hash map in one O(n) pass.
- This works with negative values, where sliding windows fail.
- Change what the map stores to answer related questions: first index for longest, remainder for divisibility.
- A difference array applies a range update with two writes; a final prefix sum recovers the values.
- 2D prefix sums answer rectangle sums with four lookups.
- If updates and queries interleave, move to a Fenwick or segment tree.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 2 introduces loop invariants, the tool for proving that a running-total loop like the prefix build is correct.
- [MIT OCW 6.006 Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lectures on hashing, which the counting pass relies on for O(1) expected lookups.
- [Python docs: itertools.accumulate](https://docs.python.org/3/library/itertools.html#itertools.accumulate): the built-in running total, including the `initial` argument.
- [Python docs: numeric types](https://docs.python.org/3/builtins/stdtypes.html#numeric-types-int-float-complex): arbitrary-precision integers and the sign rules of `%` and `//`.
