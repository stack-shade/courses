---
title: "Big-O and complexity"
subtitle: "Module 1: Foundations"
---

<!-- layout: title -->
# Big-O and complexity
Predict how work grows before the input gets big.

???
In this lesson we learn to read code and predict how its running time and memory grow. We will count steps, use Big-O notation, look at real timings, and explain why appending to a list is cheap on average.

---

<!-- layout: numbers -->
# Same answer, very different growth
- **20 ms** pair check on 1,000 items
- **1,440 ms** pair check on 8,000 items
- **0.5 ms** set version on 8,000 items
- Measured on one machine, **illustrative**

???
These timings come from one shared server running Python 3.11. Eight times the input made the pair check about seventy times slower. The set version barely noticed. Big-O lets you predict this from the code, without timing every size.

---

<!-- layout: diagram -->
# From code to a Big-O class
```mermaid
flowchart LR
    C[Code] --> S["Count steps f(n)"]
    S --> D["Keep biggest term"]
    D --> K["Drop constants"]
    K --> B["Big-O class"]
```
3n² + 50n + 7 becomes O(n²).

???
Count the basic steps as a function of n. For large n, the fastest-growing term dominates, so keep it. Then drop constant factors, because they do not change the shape of the curve. The shape decides whether code survives large inputs.

---

<!-- layout: bullets -->
# Three counting rules
- Sequential blocks **add**: n + n is O(n)
- Nested loops **multiply**: n × n is O(n²)
- Halving loops are **logarithmic**: about log₂ n rounds
- All pairs i < j: n(n − 1)/2, still **O(n²)**

???
These three rules cover most code you will analyse. The difference between two loops in sequence and two loops nested is the difference between adding and multiplying. Halving a million only takes about twenty rounds.

---

<!-- layout: bullets -->
# Hidden loops in one line
- `x in some_list`: **O(n)** scan
- `x in some_set`: **O(1)** average
- `pop(0)`, `insert(0, x)`: **O(n)** shift
- Slicing and list `+`: **O(k)** copy

???
Some single lines hide a loop. A loop that checks membership in a list each time is quadratic even though only one for appears. The Python wiki's TimeComplexity page lists these costs for every built-in type.

---

<!-- layout: compare -->
# O, Omega and Theta
## Upper and lower
- **O(g)**: grows no faster than g
- **Ω(g)**: grows at least as fast as g
- O(n³) is true but useless for n²
## Tight
- **Θ(g)**: both at once
- What interviews mean by "O"
- Give the tightest bound you can justify

???
Big-O is an upper bound, Big-Omega a lower bound, and Big-Theta both. Saying a quadratic function is O of n cubed is technically correct and tells nobody anything. In practice people say O when they mean the tight bound.

---

<!-- layout: anim -->
# Growth rates side by side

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

Quadratic runs away; logarithmic barely moves.

???
At n equals four, the four curves are close together. Each time n doubles, n log n a little more than doubles and n squared quadruples. By n equals thirty-two, n squared is over a thousand while log n is five.

---

<!-- layout: numbers -->
# At one million items
- **20** steps for O(log n)
- **20 million** steps for O(n log n)
- **10¹²** steps for O(n²), about 3 hours at 10⁸ steps/s

???
The step rate is an illustrative assumption. The point is the gap. Linearithmic finishes in a fraction of a second, quadratic takes hours. The difference between classes is not a percentage, it is instant versus impossible.

---

<!-- layout: section -->
# Measuring real code
Big-O gives the shape; timers give the constants.

???
Big-O predicts growth, not seconds. To compare two algorithms of the same class, or to learn real constants, you measure. The key is to read ratios, not absolute numbers.

---

<!-- layout: anim -->
# Measured: the pair check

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

Doubling n multiplies the time by about 4.

???
These numbers are from one machine and are illustrative. Read the ratio between bars: about four each time n doubles. That factor of four is the fingerprint of quadratic growth. Linear code would show a factor near two.

---

<!-- layout: code -->
# Time it honestly
```python
import time

def best_time(func, arg, repeats=3):
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        func(arg)
        best = min(best, time.perf_counter() - start)
    return best
```

???
Repeat each measurement and keep the minimum, because the fastest run had the least interference. Time several sizes and compare ratios. For careful work, the standard timeit module handles this for you.

---

<!-- layout: anim -->
# Amortised append in a doubling array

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

Copies stay under 2 per append on average.

???
The array starts with room for one item and doubles when full. Appends two, three and five trigger copies of one, two and four items. After eight appends there were seven copies in total. In general the copies stay below two n, so append is O of one amortised.

---

<!-- layout: bullets -->
# Worst, average, amortised
- **Worst case**: most work for any input of size n
- **Average case**: expected work over random inputs
- **Amortised**: total over a sequence, divided by its length
- Say which one you mean

???
Worst case is the default. Hash lookups are O of one on average but O of n in the worst case. Amortised is different from average: it is a guarantee about any sequence of operations, not an expectation over random inputs.

---

<!-- layout: diagram -->
# Common values in two lists
```mermaid
flowchart TD
    B["Brute force O(n·m)"] --> W{"Waste?"}
    W -->|"repeated search"| S["Sort and merge O(n log n + m log m)"]
    W -->|"repeated search"| H["Sets O(n + m) average"]
```
Measured at 20,000 each: about 2,100 ms, 13 ms and 2.3 ms.

???
In the worked example the brute force scans list b for every item of a. The repeated search is the waste. Sorting both and walking them together, or hashing both, removes it. The illustrative timings show the brute force growing four times per doubling while the others roughly double.

---

<!-- layout: bullets -->
# Space complexity
- Report **auxiliary** space beyond the input
- A set of all items: **O(n)**
- An n by m table: **O(n · m)**
- Recursion depth d: **O(d)** stack frames

???
Space is counted the same way as time. The most commonly forgotten cost is the recursion stack, which uses memory for every active call even when the function builds no data structures.

---

<!-- layout: quiz -->
# A list grows by 1,000 slots when full. Amortised append cost?
- O(1)
- O(log n)
- O(n) (correct)

???
Growing by a fixed amount means about n over a thousand resizes, each copying up to n items. The total is quadratic, so each append is linear amortised. Only geometric growth gives constant amortised cost.

---

<!-- layout: recap -->
# Recap
- Big-O keeps the biggest term and drops constants
- Add for sequence, multiply for nesting, log for halving
- Watch hidden O(n) operations in single lines
- Measure ratios on one machine; label timings illustrative
- Geometric growth makes append O(1) amortised

???
You can now read code and state its time and space. Next lesson we look inside arrays and strings: how lists grow in CPython, and how to avoid hidden quadratic string building.
