---
title: "Arrays and strings"
subtitle: "Module 1: Foundations"
---

<!-- layout: title -->
# Arrays and strings
Memory layout, list growth, immutable strings and in-place tricks.

???
Arrays and strings are the structures you will use most. In this lesson we look at how they sit in memory, how Python lists grow, why strings cannot change, and how to rearrange arrays without a second copy.

---

<!-- layout: numbers -->
# One innocent line, quadratic time
- **520 ms** to build 200,000 chars with `s = ch + s`
- **10 ms** with a list and one `"".join`
- Measured on one machine, **illustrative**

???
Prepending a character copies the whole string every time, so the work grows with the square of the length. Collecting pieces in a list and joining once is linear. The exact numbers depend on the machine, but the four-times-per-doubling ratio does not.

---

<!-- layout: diagram -->
# A Python list is an array of pointers
```mermaid
flowchart LR
    L["list object"] --> P["Contiguous pointer slots"]
    P --> A["int 7"]
    P --> B["str 'hi'"]
    P --> C["another list"]
```
Slot i is at start + i × 8 bytes, so indexing is O(1).

???
Every slot has the same size because it holds a pointer, not the value. That is why one list can hold mixed types and still index in constant time. The price is that slots must stay contiguous, so inserting in the middle moves everything after it.

---

<!-- layout: bullets -->
# What list operations cost
- `a[i]`, `a[i] = x`: **O(1)**
- `append`, `pop()`: **O(1)** amortised
- `insert(i, x)`, `pop(i)`: **O(n − i)** shifts
- `x in a`, slicing `a[i:j]`: **O(n)**, **O(j − i)**

???
Reading and writing by index and working at the end are cheap. Anything that changes positions in the middle shifts the tail. Membership tests and slices are hidden loops.

---

<!-- layout: anim -->
# Inserting in the middle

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

Shift from the back, or you overwrite values.

???
To insert twenty-five at index two, we move fifty, then forty, then thirty one slot to the right, starting from the back. Then we write twenty-five into the gap. Three shifts here, and n shifts for an insert at the front.

---

<!-- layout: section -->
# How lists grow
Capacity versus length.

???
A list has a length, the items it holds, and a capacity, the slots it has allocated. Appending into spare capacity is one write. When it is full, the list allocates a bigger block and copies every pointer.

---

<!-- layout: anim -->
# CPython 3.11 list capacity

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

Measured with sys.getsizeof; an implementation detail.

???
These capacities were measured on sixty-four-bit CPython three point eleven. They go four, eight, sixteen, twenty-four, and the increments grow with the size. The rule in that version is roughly size plus an eighth plus six, rounded to a multiple of four. Other versions differ, so only rely on the shape.

---

<!-- layout: statement -->
# Proportional growth makes append O(1) amortised
Any growth factor above 1 keeps total copying under a constant times n.

???
Doubling keeps copies under two n. A factor of about one point one two five keeps them under roughly eight n. Either way the rare expensive resize is spread over many cheap appends. Growing by a fixed number of slots would make append linear instead.

---

<!-- layout: compare -->
# Building a string of n pieces
## Avoid
- `s = piece + s`: **O(n²)**
- `s += piece`: fast only by a CPython detail
- PEP 8 says do not rely on it
## Prefer
- Append pieces to a list
- One `"".join(parts)`: **O(n)**
- Works on every Python

???
Strings are immutable, so every concatenation builds a new string. CPython can sometimes extend a string in place when nothing else refers to it, which makes plus-equals look fast. That is an implementation detail, and PEP 8 tells you not to depend on it. Join is linear everywhere.

---

<!-- layout: diagram -->
# Three in-place patterns
```mermaid
flowchart TD
    P{"What must change?"} --> R["Reverse or rotate"]
    P --> F["Keep some items"]
    R --> T1["Two pointers, swap"]
    F --> T2["Read and write pointers"]
```
Each uses O(1) extra space.

???
Most in-place array problems reduce to one of these. Swapping from both ends reverses a range. A read pointer scans while a write pointer marks where the next keeper goes. Rotations are built from reversals.

---

<!-- layout: anim -->
# Remove zeros with a write pointer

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

Everything before w is the answer so far.

???
The read pointer visits every item. Zeros are skipped. Each non-zero is copied to the write pointer, which then moves on. At the end the first four slots hold three, five, seven, two, in their original order, and the rest is leftover.

---

<!-- layout: code -->
# Never remove while iterating
```python
nums = [0, 0, 1]
for x in nums:          # buggy
    if x == 0:
        nums.remove(x)
print(nums)             # [0, 1]: a zero survived
```

???
Removing an item shifts the rest left, but the loop index still advances, so the item after each removal is skipped. Each remove is also a linear scan. Use a write pointer or build a new list instead.

---

<!-- layout: section -->
# Worked example: rotate right by k
From O(n · k) to O(n) time and O(1) space.

???
Rotate a list right by k steps in place. The brute force rotates by one, k times. A second array gets linear time but linear space. Three reversals get both linear time and constant space.

---

<!-- layout: anim -->
# Rotate by three reversals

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

Reverse all, then each block.

???
Reversing the whole list moves the last three items to the front, but backwards. Reversing the first three fixes their order. Reversing the last four fixes theirs. Six swaps in total, and no second array.

---

<!-- layout: bullets -->
# Bugs to check before you submit
- Inclusive or exclusive `hi`? **Off-by-one** in reverse bounds
- **k % n**, but only after checking n > 0
- `a = out` rebinds; `a[:] = out` mutates
- `[[0] * 3] * 3` shares one inner list

???
These four bugs cause most wrong answers on array problems. Decide on inclusive bounds and stick to them. Reduce k before looping. Remember that assigning to a parameter does not change the caller's list. And never multiply a list of lists.

---

<!-- layout: quiz -->
# A loop calls `pop(0)` on a 100,000-item list until empty. Cost?
- O(n), each pop is constant
- O(n²), each pop shifts the rest (correct)
- O(n log n)

???
Every pop at the front shifts all remaining items, about five billion moves in total. A deque with popleft, or an advancing index, makes it linear.

---

<!-- layout: recap -->
# Recap
- Contiguous slots give **O(1)** indexing; middle edits shift the tail
- Lists over-allocate; append is **O(1) amortised**
- Strings are immutable: list plus `"".join`
- In place: two pointers, write pointer, reversals
- Watch bounds, mutation while iterating and aliasing

???
You now know what is cheap and what is secretly linear in arrays and strings. Next lesson we look at hash maps and sets, the structures that turn many quadratic searches into linear ones.
