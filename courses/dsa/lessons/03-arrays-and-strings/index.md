---
title: "Arrays and strings"
slug: "03-arrays-and-strings"
number: 3
module: "foundations"
summary: "How arrays sit in memory, how Python lists grow, why strings are immutable, and how to change arrays in place with pointers."
objectives:
  - "Explain how dynamic arrays grow"
  - "Manipulate arrays and strings in place"
  - "Avoid hidden quadratic string building"
prerequisites: ["02-big-o-and-complexity"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Python docs: Design and History FAQ, how are lists implemented in CPython?"
    url: "https://docs.python.org/3/faq/design.html#how-are-lists-implemented-in-cpython"
  - title: "Python wiki: TimeComplexity"
    url: "https://wiki.python.org/moin/TimeComplexity"
  - title: "PEP 8: Style Guide for Python Code (programming recommendations)"
    url: "https://peps.python.org/pep-0008/"
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
---

## Why this matters

A log-processing script builds one long report string, character by character. Each new character goes on the *front*: `s = ch + s`. On one shared server with CPython 3.11, building a 50,000-character string this way took about 32 ms. A 100,000-character string took about 140 ms, and 200,000 characters took about 520 ms. Collecting the pieces in a list and calling `"".join(...)` once took about 2, 5 and 10 ms for the same sizes. These timings are illustrative; the ratios are what matter.

The prepend version quadruples every time the input doubles. That is O(n²), from a line that looks like a single cheap step. The same trap appears with `my_list.insert(0, x)` and `my_list.pop(0)` inside a loop.

Arrays and strings are the most used data structures in any program. Knowing how they sit in memory tells you which operations are cheap (reading `a[i]`, appending at the end) and which are secretly linear (inserting at the front, building a string by repeated concatenation). This lesson gives you that picture, then shows the in-place techniques that most array problems rely on.

## Mental model

An array is a row of equal-sized boxes laid out next to each other in memory. Because every box has the same size, the address of box `i` is a simple calculation: start address plus `i` times the box size. That is why reading or writing `a[i]` takes the same time for `i = 0` and `i = 1,000,000`.

```mermaid
flowchart LR
    L["Python list object"] --> H["Header: length, capacity"]
    L --> P["Contiguous block of pointers"]
    P --> S0["slot 0"]
    P --> S1["slot 1"]
    P --> S2["slot 2"]
    S0 --> O1["int 7"]
    S1 --> O2["str 'hi'"]
    S2 --> O3["list"]
```

Notice that a Python list's boxes do not hold the values themselves. Each slot holds a pointer (8 bytes on a 64-bit build) to an object stored elsewhere. That is how one list can hold an int, a string and another list at once: the slots are all the same size even though the objects are not. Indexing is still O(1), because finding slot `i` is still one calculation.

The cost of the contiguous layout is that the boxes must stay contiguous. Anything that changes positions, such as inserting in the middle, has to move every later box.

## Arrays in memory

### What each operation costs

| Operation | Python | Time | Why |
|---|---|---|---|
| Read or write by index | `a[i]`, `a[i] = x` | O(1) | Address arithmetic |
| Append at the end | `a.append(x)` | O(1) amortised | Spare capacity, occasional resize |
| Remove from the end | `a.pop()` | O(1) | Nothing moves |
| Insert or remove at index `i` | `a.insert(i, x)`, `a.pop(i)` | O(n − i) | Every later item shifts |
| Search for a value | `x in a`, `a.index(x)` | O(n) | Must scan |
| Copy a slice | `a[i:j]` | O(j − i) | Copies the pointers |
| Sort | `a.sort()` | O(n log n) | Comparison sort |

The middle-insert row is the one to remember. Inserting at index 0 shifts all `n` items, so doing it `n` times costs about n²/2 moves.

```anim
{
  "type": "array",
  "title": "Insert in the middle shifts the tail",
  "frames": [
    {"values": [10, 20, 30, 40, 50, "_"], "pointers": {"at": 2}, "highlight": [2], "caption": "Insert 25 at index 2. Index 5 is spare capacity."},
    {"values": [10, 20, 30, 40, 50, 50], "pointers": {"at": 2}, "highlight": [5], "caption": "Shift 50 right from index 4 to 5."},
    {"values": [10, 20, 30, 40, 40, 50], "pointers": {"at": 2}, "highlight": [4], "caption": "Shift 40 right from index 3 to 4."},
    {"values": [10, 20, 30, 30, 40, 50], "pointers": {"at": 2}, "highlight": [3], "caption": "Shift 30 right from index 2 to 3."},
    {"values": [10, 20, 25, 30, 40, 50], "pointers": {"at": 2}, "done": [2], "caption": "Write 25 at index 2. Three shifts for one insert."}
  ]
}
```

Notice that the shifts run from the back toward the insertion point. Going front-to-back would overwrite 40 with 30 before 40 had moved, which is a classic in-place bug. Inserting at index 2 of a 5-item array needs 3 shifts; inserting at index 0 would need 5.

If you need cheap inserts and removals at both ends, Python's `collections.deque` does both in O(1). It gives up O(1) indexing in the middle in exchange. Lesson 13 covers it.

### Compact arrays

Because a list stores pointers to full Python objects, a list of a million small ints uses roughly 8 MB for the pointers plus the int objects themselves (small ints from −5 to 256 are shared in CPython, larger ones are not). When you need a dense block of numbers, `array.array("i", ...)`, `bytes` and `bytearray` store raw values in the boxes directly, which is closer to an array in C.

## How dynamic arrays grow

### Capacity versus length

A Python list has a **length** (how many items it holds) and a **capacity** (how many slots it has allocated). Appending into spare capacity is one write. When length reaches capacity, the list asks for a bigger block, copies every pointer across, and frees the old block.

```mermaid
flowchart TD
    A["append(x)"] --> Q{"Spare capacity?"}
    Q -->|yes| W["Write x into next slot: O(1)"]
    Q -->|no| G["Allocate a bigger block"]
    G --> C["Copy all n pointers: O(n)"]
    C --> W
```

Notice that the expensive branch is what makes each single append O(n) in the worst case. The growth rule decides how often that branch runs.

### What CPython actually does

You can watch the capacity change with `sys.getsizeof`, which reports the list object's size in bytes, including its slot array. Each slot is 8 bytes on a 64-bit build, so the capacity is the size beyond an empty list divided by 8.

```python
import sys


def capacity(lst: list) -> int:
    """Slots allocated, inferred from sys.getsizeof (64-bit CPython)."""
    return (sys.getsizeof(lst) - sys.getsizeof([])) // 8


lst: list[int] = []
changes = []
last = capacity(lst)
for i in range(70):
    lst.append(i)
    cap = capacity(lst)
    assert cap >= len(lst)
    if cap != last:
        changes.append((len(lst), cap))
        last = cap
print(changes)
# On CPython 3.11 (64-bit) this prints:
# [(1, 4), (5, 8), (9, 16), (17, 24), (25, 32), (33, 40), (41, 52), (53, 64), (65, 76)]
```

```anim
{
  "type": "table",
  "title": "CPython 3.11 list capacity as you append",
  "columns": ["len after append", "capacity", "added"],
  "frames": [
    {"rows": [["1", "4", "4"]], "highlightRows": [0], "caption": "The first append allocates room for 4 items."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"]], "highlightRows": [1], "caption": "Append number 5 finds the list full, so capacity becomes 8."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"], ["9", "16", "8"]], "highlightRows": [2], "caption": "Append number 9 finds the list full, so capacity becomes 16."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"], ["9", "16", "8"], ["17", "24", "8"]], "highlightRows": [3], "caption": "Append number 17 finds the list full, so capacity becomes 24."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"], ["9", "16", "8"], ["17", "24", "8"], ["25", "32", "8"]], "highlightRows": [4], "caption": "Append number 25 finds the list full, so capacity becomes 32."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"], ["9", "16", "8"], ["17", "24", "8"], ["25", "32", "8"], ["33", "40", "8"]], "highlightRows": [5], "caption": "Append number 33 finds the list full, so capacity becomes 40."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"], ["9", "16", "8"], ["17", "24", "8"], ["25", "32", "8"], ["33", "40", "8"], ["41", "52", "12"]], "highlightRows": [6], "caption": "Append number 41 finds the list full, so capacity becomes 52."},
    {"rows": [["1", "4", "4"], ["5", "8", "4"], ["9", "16", "8"], ["17", "24", "8"], ["25", "32", "8"], ["33", "40", "8"], ["41", "52", "12"], ["53", "64", "12"]], "highlightRows": [7], "caption": "Capacity grows by about an eighth plus a little each time."}
  ],
  "caption": "Measured with sys.getsizeof on 64-bit CPython 3.11; other versions differ."
}
```

Notice that the steps grow: 4 slots, then 8, then 12. In CPython 3.11's source, the new capacity is about the needed size plus an eighth of it plus 6, rounded down to a multiple of 4. This is an implementation detail and differs between Python versions, so never rely on the exact numbers. What matters is the shape: each resize adds room in proportion to the current size.

### Why proportional growth gives amortised O(1)

Lesson 2 showed that doubling keeps total copying under 2n for `n` appends. The same argument works for any growth factor above 1. If each resize multiplies capacity by about 1.125, the resizes copy sizes that form a geometric series, and the sum stays under a constant times `n` (roughly 8n for a factor of 1.125, since 1 / (1.125 − 1) = 8). So `append` is O(1) amortised, which is what the Python wiki's TimeComplexity page lists.

A smaller factor wastes less memory but resizes more often. A larger factor resizes less but can leave up to half the block empty right after a resize. CPython chooses modest over-allocation; other languages' dynamic arrays commonly grow by 1.5 or 2.

## Strings are immutable

### Every change builds a new string

A Python `str` cannot be changed after it is created. `s[0] = "x"` raises `TypeError`. Every operation that seems to change a string, such as `s + t`, `s.replace(...)` or `s.upper()`, builds a new string and copies characters into it.

That makes `s = ch + s` in a loop quadratic: step `k` copies a string of length `k`. Over `n` steps that is 1 + 2 + … + n, about n²/2 character copies.

| Way to build a string of n pieces | Time | Measured at 200,000 chars (one machine, illustrative) |
|---|---|---|
| `s = piece + s` in a loop (prepend) | O(n²) | about 520 ms |
| `s += piece` in a loop (append) | O(n²) in general; often fast in CPython | about 14 ms |
| collect in a list, then `"".join(parts)` | O(n) | about 10 ms |

The middle row needs care. CPython has an optimisation that can resize a string in place when nothing else refers to it, so `s += piece` in a simple loop often runs in linear time. That is a CPython implementation detail. PEP 8 explicitly tells you not to rely on it, because other Python implementations, and small changes to your loop such as keeping a second reference to `s`, lose it. `"".join(parts)` is linear everywhere.

```python
import time


def build_prepend(n: int) -> str:
    """Time O(n^2): each step copies the whole string."""
    s = ""
    for i in range(n):
        s = str(i % 10) + s
    return s


def build_join(n: int) -> str:
    """Time O(n), space O(n): collect pieces, reverse once, join once."""
    parts = [str(i % 10) for i in range(n)]
    parts.reverse()
    return "".join(parts)


assert build_prepend(12) == build_join(12) == "109876543210"
for n in (50_000, 100_000, 200_000):
    t0 = time.perf_counter(); build_prepend(n); t1 = time.perf_counter()
    build_join(n); t2 = time.perf_counter()
    print(f"n={n}: prepend {1000 * (t1 - t0):.1f} ms, join {1000 * (t2 - t1):.1f} ms")
```

### Working on strings in place

When a problem asks you to modify a string "in place", convert it to a list of characters, work on the list, and join at the end. That costs O(n) extra space for the list, which is unavoidable in Python because `str` is immutable. In languages with mutable strings or character arrays, the same algorithms run in O(1) extra space. If the text is bytes, `bytearray` is a mutable alternative.

## In-place techniques

Many array problems ask you to rearrange data without a second array. Three patterns cover most of them.

```mermaid
flowchart TD
    P{"What must change?"} --> R["Order reversed or rotated"]
    P --> F["Some items removed or kept"]
    P --> M["Items moved by a rule"]
    R --> T1["Two pointers from both ends, swap"]
    F --> T2["Read pointer and write pointer"]
    M --> T3["Reversal tricks or cyclic swaps"]
```

Notice that each pattern uses one or two indices and swaps or overwrites, so extra space is O(1).

### Two pointers from both ends

To reverse `a[lo..hi]`, swap `a[lo]` and `a[hi]`, move both inward, and stop when they meet. Each swap fixes two positions, so it takes about n/2 swaps: O(n) time, O(1) space.

### Read pointer and write pointer

To keep only some items, in order, scan with a read pointer `r` and copy each keeper to a write pointer `w`. Everything before `w` is the answer so far. This is how you remove all zeros, remove duplicates from a sorted array, or filter in place.

```anim
{
  "type": "array",
  "title": "Remove zeros with a write pointer",
  "frames": [
    {"values": [0, 3, 0, 5, 7, 0, 2], "pointers": {"w": 0, "r": 0}, "caption": "Keep non-zero values in order. w is where the next keeper goes."},
    {"values": [0, 3, 0, 5, 7, 0, 2], "pointers": {"w": 0, "r": 0}, "highlight": [0], "done": [], "caption": "r = 0 reads 0: skip it."},
    {"values": [3, 3, 0, 5, 7, 0, 2], "pointers": {"w": 1, "r": 1}, "highlight": [0], "done": [0], "caption": "r = 1 reads 3: keep it at index 0."},
    {"values": [3, 3, 0, 5, 7, 0, 2], "pointers": {"w": 1, "r": 2}, "highlight": [2], "done": [0], "caption": "r = 2 reads 0: skip it."},
    {"values": [3, 5, 0, 5, 7, 0, 2], "pointers": {"w": 2, "r": 3}, "highlight": [1], "done": [0, 1], "caption": "r = 3 reads 5: keep it at index 1."},
    {"values": [3, 5, 7, 5, 7, 0, 2], "pointers": {"w": 3, "r": 4}, "highlight": [2], "done": [0, 1, 2], "caption": "r = 4 reads 7: keep it at index 2."},
    {"values": [3, 5, 7, 5, 7, 0, 2], "pointers": {"w": 3, "r": 5}, "highlight": [5], "done": [0, 1, 2], "caption": "r = 5 reads 0: skip it."},
    {"values": [3, 5, 7, 2, 7, 0, 2], "pointers": {"w": 4, "r": 6}, "highlight": [3], "done": [0, 1, 2, 3], "caption": "r = 6 reads 2: keep it at index 3."},
    {"values": [3, 5, 7, 2, 7, 0, 2], "pointers": {"w": 4}, "done": [0, 1, 2, 3], "muted": [4, 5, 6], "caption": "The first 4 slots hold 3 5 7 2. The rest is leftover."}
  ]
}
```

Notice the invariant: at every step, `a[0:w]` holds exactly the kept values seen so far, in their original order. The write pointer never passes the read pointer, so no value is overwritten before it is read.

```python
def reverse_range(a: list, lo: int, hi: int) -> None:
    """Reverse a[lo..hi] inclusive in place. Time O(hi - lo), space O(1)."""
    while lo < hi:
        a[lo], a[hi] = a[hi], a[lo]
        lo += 1
        hi -= 1


def remove_zeros(a: list[int]) -> int:
    """Move non-zeros to the front in order; return their count. Time O(n), space O(1)."""
    w = 0
    for r in range(len(a)):
        if a[r] != 0:
            a[w] = a[r]
            w += 1
    return w


nums = [0, 3, 0, 5, 7, 0, 2]
k = remove_zeros(nums)
assert nums[:k] == [3, 5, 7, 2]

letters = list("stressed")
reverse_range(letters, 0, len(letters) - 1)
assert "".join(letters) == "desserts"
empty: list = []
reverse_range(empty, 0, -1)          # empty range: loop never runs
assert empty == []
print("in-place helpers pass")
```

Compare `remove_zeros` with the tempting version `for x in nums: if x == 0: nums.remove(x)`. That one mutates the list while iterating over it, so it skips the item after each removed zero, and each `remove` is O(n), making it O(n²) as well as wrong on inputs like `[0, 0, 1]`.

## Worked example

**Problem: rotate right.** Given a list `a` of `n` items and an integer `k ≥ 0`, rotate the list right by `k` steps in place. `[1, 2, 3, 4, 5, 6, 7]` with k = 3 becomes `[5, 6, 7, 1, 2, 3, 4]`. Constraints: `n` up to 10⁵, `k` up to 10⁹.

**Understand.** Rotating by `n` gives the original list, so only `k mod n` matters. With k = 10⁹, any approach that loops `k` times must reduce `k` first. An empty list stays empty, and we must not divide by zero when computing `k % n`.

**Brute force: rotate by one, k times.** Each single rotation saves the last item, shifts every other item right by one, and puts the saved item at index 0. That is O(n) per rotation, so O(n · k) total, with k reduced to below `n`: up to O(n²), about 10¹⁰ steps for n = 10⁵. Space O(1).

**Better: use a second array.** Item `i` moves to index `(i + k) mod n`. Write each item to its new place in a new list, then copy back. Time O(n), but space O(n).

**Optimal: three reversals.** Rotating right by `k` moves the last `k` items to the front, keeping each block's internal order. Reversing the whole list puts the last `k` items at the front but backwards, and the first `n − k` at the back, also backwards. Reversing each block again fixes the order inside it.

```anim
{
  "type": "array",
  "title": "Rotate by three reversals",
  "frames": [
    {"values": [1, 2, 3, 4, 5, 6, 7], "caption": "Rotate right by k = 3. Target: 5 6 7 1 2 3 4."},
    {"values": [7, 2, 3, 4, 5, 6, 1], "pointers": {"lo": 0, "hi": 6}, "highlight": [0, 6], "caption": "Reverse all: swap index 0 and 6."},
    {"values": [7, 6, 3, 4, 5, 2, 1], "pointers": {"lo": 1, "hi": 5}, "highlight": [1, 5], "caption": "Reverse all: swap index 1 and 5."},
    {"values": [7, 6, 5, 4, 3, 2, 1], "pointers": {"lo": 2, "hi": 4}, "highlight": [2, 4], "caption": "Reverse all: swap index 2 and 4."},
    {"values": [5, 6, 7, 4, 3, 2, 1], "pointers": {"lo": 0, "hi": 2}, "highlight": [0, 2], "caption": "Reverse first 3: swap index 0 and 2."},
    {"values": [5, 6, 7, 1, 3, 2, 4], "pointers": {"lo": 3, "hi": 6}, "highlight": [3, 6], "caption": "Reverse last 4: swap index 3 and 6."},
    {"values": [5, 6, 7, 1, 2, 3, 4], "pointers": {"lo": 4, "hi": 5}, "highlight": [4, 5], "caption": "Reverse last 4: swap index 4 and 5."},
    {"values": [5, 6, 7, 1, 2, 3, 4], "done": [0, 1, 2, 3, 4, 5, 6], "caption": "Done: 5 6 7 1 2 3 4 with O(1) extra space."}
  ]
}
```

Notice that every step is a swap from the two-pointer reverse, so the extra space is O(1). Reversing the whole list takes 3 swaps here, the first block 1 swap, the last block 2 swaps: 6 swaps, about n in general.

```python
import random


def reverse_range(a: list, lo: int, hi: int) -> None:
    while lo < hi:
        a[lo], a[hi] = a[hi], a[lo]
        lo, hi = lo + 1, hi - 1


def rotate_brute(a: list, k: int) -> None:
    """Rotate by one, k % n times. Time O(n * (k mod n)), space O(1)."""
    n = len(a)
    if n == 0:
        return
    for _ in range(k % n):
        last = a[-1]
        for i in range(n - 1, 0, -1):     # shift right, back to front
            a[i] = a[i - 1]
        a[0] = last


def rotate_copy(a: list, k: int) -> None:
    """Place each item directly. Time O(n), space O(n)."""
    n = len(a)
    if n == 0:
        return
    out = [None] * n
    for i, x in enumerate(a):
        out[(i + k) % n] = x
    a[:] = out


def rotate_reverse(a: list, k: int) -> None:
    """Three reversals. Time O(n), space O(1)."""
    n = len(a)
    if n == 0:
        return
    k %= n
    reverse_range(a, 0, n - 1)
    reverse_range(a, 0, k - 1)
    reverse_range(a, k, n - 1)


x = [1, 2, 3, 4, 5, 6, 7]
rotate_reverse(x, 3)
assert x == [5, 6, 7, 1, 2, 3, 4]
for f in (rotate_brute, rotate_copy, rotate_reverse):
    y = []
    f(y, 5)
    assert y == []
    z = [1, 2]
    f(z, 10**9 + 1)                         # odd k: same as rotating by 1
    assert z == [2, 1], f.__name__

rng = random.Random(3)
for _ in range(500):
    base = [rng.randint(0, 9) for _ in range(rng.randint(0, 8))]
    k = rng.randint(0, 20)
    want = base[-k % len(base):] + base[:-k % len(base)] if base else []
    for f in (rotate_brute, rotate_copy, rotate_reverse):
        trial = base[:]
        f(trial, k)
        assert trial == want, (f.__name__, base, k)
print("all rotations agree")
```

Two details in this code are easy to get wrong. First, `a[:] = out` replaces the *contents* of the caller's list; writing `a = out` would only rebind the local name and leave the caller's list unchanged. Second, the test oracle `base[-k % len(base):]` relies on Python's `%` returning a non-negative result; working it out by hand for k = 3 and n = 7 gives `-3 % 7 = 4`, so the slice starts at index 4, which is correct.

| Approach | Time | Extra space | Steps for n = 10⁵, k mod n = 5 × 10⁴ |
|---|---|---|---|
| Rotate by one, k times | O(n · k) | O(1) | about 5 × 10⁹ moves |
| Second array | O(n) | O(n) | 10⁵ writes plus 10⁵ copies |
| Three reversals | O(n) | O(1) | about 10⁵ swaps |

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Python list | O(1) index, O(1) amortised append | O(n) insert or delete at front or middle | Default sequence type |
| `collections.deque` | O(1) at both ends | O(n) index in the middle | Queues, sliding windows |
| `array.array`, `bytearray` | Compact, values stored directly | One element type only | Large numeric or byte data |
| New list or string | Simple, no aliasing bugs | O(n) extra memory | Clarity matters more than memory |
| In place with pointers | O(1) extra memory | Easy to get index bugs | Memory is tight or the problem demands it |

Failure modes and common bugs:

- **Off-by-one in reverse bounds.** `reverse_range(a, 0, n)` reads `a[n]` and raises `IndexError`; `reverse_range(a, 0, k)` when you meant the first `k` items reverses `k + 1` items. Decide whether `hi` is inclusive and keep to it.
- **Mutation while iterating.** Removing from a list inside `for x in a` skips elements because indices shift under the loop. Use a write pointer, or build a new list.
- **Shifting in the wrong direction.** Shifting right must go from the back to the front, or you copy one value over the whole tail.
- **Aliasing.** `grid = [[0] * 3] * 3` creates three references to one inner list, so `grid[0][0] = 1` changes every row. Use `[[0] * 3 for _ in range(3)]`.
- **Rebinding instead of mutating.** `a = new_list` inside a function does not change the caller's list. Use `a[:] = new_list`.
- **Unreduced `k`.** Looping `k` times with `k = 10⁹` never finishes. Reduce with `k % n`, after checking `n > 0`.

## Common mistakes

- **Building strings with `+` in a loop:** it relies on a CPython-only optimisation at best and is O(n²) at worst. Append pieces to a list and `"".join` once.
- **Using `insert(0, x)` or `pop(0)` in a loop:** each call shifts every item, making the loop O(n²). Use `collections.deque`, or append and reverse once at the end.
- **Assuming slicing is free:** `a[1:]` copies n − 1 pointers. In recursion, passing `a[1:]` each call turns O(n) work into O(n²). Pass indices instead.
- **Trying to assign to a string index:** `s[i] = c` raises `TypeError`. Convert to a list of characters, edit, and join.
- **Relying on exact list capacities:** CPython's growth pattern changes between versions. Rely only on amortised O(1) append.
- **Forgetting that `in` on a list is a scan:** checking membership inside a loop is O(n) per check. Convert to a set when you check many values.

## In an interview

Array and string questions are the most common opening problems, and they often hide a complexity trap.

**Pattern cues.** "In place" or "O(1) extra space" points to two pointers, a write pointer or reversals. "Rotate" points to three reversals or index arithmetic with `mod n`. "Remove", "filter" or "deduplicate while keeping order" points to read and write pointers. "Build a string" points to a list of parts and one `join`. Large `k` values point to `k % n`.

**How to talk through it.** State the representation costs first: "indexing is O(1), but inserting at the front is O(n), so I will avoid that inside the loop". Give the brute force with complexity. Then name the in-place pattern and its invariant, for example "everything before `w` is the filtered output so far". Trace a small example, including an empty list and `k` larger than `n`.

Likely follow-ups:

- **"Why is appending to a Python list O(1)?"** It is O(1) amortised: the list over-allocates in proportion to its size, so the rare O(n) resize is spread across many cheap appends.
- **"Can you rotate without the three reversals?"** Yes: the cyclic replacement method moves each item directly to `(i + k) mod n`, following cycles, in O(n) time and O(1) space. It is harder to get right.
- **"How would this change in a language with mutable strings?"** The same algorithms would run in O(1) extra space instead of needing a character list.

## Practice

1. Given a sorted list, remove duplicates in place so each value appears once, and return the new length. State time and space.

> [!TIP]
> **Answer:** Use a write pointer `w = 1`. For each `r` from 1 to n − 1, if `a[r] != a[w - 1]`, copy `a[r]` to `a[w]` and increment `w`. Return `w` (or 0 for an empty list). Because the list is sorted, duplicates are adjacent, so comparing with the last kept value is enough. Time O(n), space O(1).

2. Reverse the order of words in a string such as `"  the sky  is blue "`, returning `"blue is sky the"` with single spaces. What is the cost of the simplest Python solution?

> [!TIP]
> **Answer:** `" ".join(reversed(s.split()))`. `split()` with no argument drops extra whitespace and is O(n); reversing the word list is O(w) for `w` words; `join` is O(n). Total O(n) time and O(n) space. In a language with mutable character arrays, you could reverse the whole string and then each word, using the reversal trick from the worked example.

3. A loop runs 100,000 times and calls `queue.pop(0)` on a Python list that starts with 100,000 items. Estimate the work and suggest a fix.

> [!TIP]
> **Answer:** Each `pop(0)` shifts all remaining items, so the total is about 100,000 + 99,999 + … ≈ 5 × 10⁹ pointer moves: O(n²). Use `collections.deque` and `popleft()`, which is O(1), or keep an index that advances instead of removing items.

## Recap

- An array is contiguous equal-sized slots, so indexing is O(1); a Python list stores pointers to objects.
- Inserting or removing anywhere but the end shifts the tail: O(n).
- Lists over-allocate in proportion to their size; in CPython 3.11 capacities go 4, 8, 16, 24, 32, 40, 52, and so on, an implementation detail.
- Proportional growth makes `append` O(1) amortised.
- Strings are immutable: build with a list and `"".join`, not repeated `+`.
- In-place patterns: two pointers from both ends, read and write pointers, and reversals.
- Watch for off-by-one bounds, mutation while iterating, aliasing and unreduced `k`.

## Further reading

- [Python docs: How are lists implemented in CPython?](https://docs.python.org/3/faq/design.html#how-are-lists-implemented-in-cpython): the official note that lists are variable-length arrays of references with over-allocation.
- [Python wiki: TimeComplexity](https://wiki.python.org/moin/TimeComplexity): costs of list and deque operations, including amortised append.
- [PEP 8](https://peps.python.org/pep-0008/): the programming recommendation to use `"".join()` rather than relying on in-place string concatenation.
- [MIT OpenCourseWare 6.006](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lecture notes on static arrays, dynamic arrays and amortised resizing.
- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the amortised analysis chapter covers dynamic tables that expand and contract.
