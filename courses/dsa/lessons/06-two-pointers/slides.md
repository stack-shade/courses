---
title: "Two pointers"
subtitle: "Module 2: Core patterns"
---

<!-- layout: title -->
# Two pointers
Throw away candidates you can prove are useless, one step at a time.

???
This lesson is about the first pattern that turns quadratic brute force into linear time. We will cover pointers that walk towards each other, pointers that walk in the same direction, and three-pointer partitions. For each one we will say exactly why a pointer is allowed to move.

---

<!-- layout: numbers -->
# One million sorted prices
- **500 billion** pairs for brute force
- **1 million** steps with two pointers
- **O(1)** extra memory either way

???
Imagine a sorted list of a million prices and you want two that add up to a gift card value. Trying every pair means about five hundred billion additions. Two pointers needs about a million. Neither needs extra memory.

---

<!-- layout: diagram -->
# The core loop
```mermaid
flowchart TD
    C{"a[L] + a[R] vs target"} -->|"equal"| F[Found]
    C -->|"too small"| A["L moves right"]
    C -->|"too big"| B["R moves left"]
    A --> C
    B --> C
```
Every non-match removes one element for good.

???
Compare the sum at the two pointers with the target. If it matches, you are done. If it is too small, the left value can never be part of an answer, so drop it. If it is too big, drop the right value. Each step removes one element, so the loop runs at most n times.

---

<!-- layout: anim -->
# Pair sum, step by step
```anim
{
  "type": "array",
  "title": "Pair with sum 13 in a sorted array",
  "frames": [
    {"values": [1, 2, 4, 6, 8, 9, 14, 15], "pointers": {"L": 0, "R": 7}, "highlight": [0, 7], "caption": "Sorted input, target 13. Start with one pointer at each end."},
    {"values": [1, 2, 4, 6, 8, 9, 14, 15], "pointers": {"L": 0, "R": 6}, "highlight": [0, 6], "muted": [7], "caption": "1 + 15 = 16 > 13. 15 is too big for every partner, so drop it."},
    {"values": [1, 2, 4, 6, 8, 9, 14, 15], "pointers": {"L": 0, "R": 5}, "highlight": [0, 5], "muted": [6, 7], "caption": "1 + 14 = 15 > 13. 14 is too big for every partner, so drop it."},
    {"values": [1, 2, 4, 6, 8, 9, 14, 15], "pointers": {"L": 1, "R": 5}, "highlight": [1, 5], "muted": [0, 6, 7], "caption": "1 + 9 = 10 < 13. 1 is too small for every partner, so drop it."},
    {"values": [1, 2, 4, 6, 8, 9, 14, 15], "pointers": {"L": 2, "R": 5}, "highlight": [2, 5], "muted": [0, 1, 6, 7], "caption": "2 + 9 = 11 < 13. 2 is too small for every partner, so drop it."},
    {"values": [1, 2, 4, 6, 8, 9, 14, 15], "pointers": {"L": 2, "R": 5}, "muted": [0, 1, 3, 4, 6, 7], "done": [2, 5], "caption": "4 + 9 = 13. Found the pair at indices 2 and 5 after 5 sums."}
  ]
}
```

???
Here the target is 13. One plus fifteen is too big, so fifteen goes. One plus fourteen is still too big, so fourteen goes. Now one plus nine is too small, so one goes, then two goes. Four plus nine is thirteen, found after five sums.

---

<!-- layout: statement -->
# A move is safe only if the dropped value cannot be in any answer.
Write that sentence before you write the loop.

???
This is the whole skill. If the sum is too small, every partner of the left value is at most the right value, so every sum with the left value is too small. That argument is the invariant: if a pair exists, it lies between L and R.

---

<!-- layout: code -->
# Pair sum in sorted data
```python
def pair_with_sum(a, target):
    lo, hi = 0, len(a) - 1
    while lo < hi:
        s = a[lo] + a[hi]
        if s == target:
            return lo, hi
        if s < target:
            lo += 1
        else:
            hi -= 1
    return None

assert pair_with_sum([1, 2, 4, 6, 8, 9, 14, 15], 13) == (2, 5)
```

???
This is O(n) time and O(1) extra space. Notice the condition lo less than hi: an element cannot pair with itself. The input must be sorted, or the answer is silently wrong.

---

<!-- layout: bullets -->
# Three families
- **Opposite ends:** pair sums, palindromes, reversal
- **Read and write:** dedupe, filter, move zeros in place
- **Fast and slow:** middle of a list, cycle detection
- **Three pointers:** partition into three groups

???
Most two-pointer problems fall into one of these families. Opposite ends need sorted or symmetric input. Read and write pointers compact an array in place. Fast and slow pointers give you positions in a linked list without indexes.

---

<!-- layout: section -->
# Same direction
Read every element once, write only what you keep.

???
Now both pointers move left to right. The read pointer visits every element. The write pointer marks where the next kept value goes.

---

<!-- layout: code -->
# Remove duplicates in place
```python
def dedupe_sorted(a):
    if not a:
        return 0
    write = 1
    for read in range(1, len(a)):
        if a[read] != a[write - 1]:
            a[write] = a[read]
            write += 1
    return write

nums = [1, 1, 2, 3, 3, 3, 4, 4]
assert dedupe_sorted(nums) == 4 and nums[:4] == [1, 2, 3, 4]
```

???
In a sorted list, a value is new exactly when it differs from the last value you kept. Write never passes read, so you never overwrite something you have not seen. This is O(n) time and O(1) extra space.

---

<!-- layout: compare -->
# Fast and slow pointers
## Linked list
- No index, so no jump to the middle
- Fast moves 2, slow moves 1
- Slow ends at the middle
## Cost
- **O(n)** time, one pass
- **O(1)** extra space
- Same idea detects cycles (lesson 11)

???
A linked list has no random access. If one pointer moves twice as fast as the other, the slow one is halfway when the fast one reaches the end. The same trick finds cycles, which we prove in lesson 11.

---

<!-- layout: section -->
# Partitions
Group values in one pass with three pointers.

???
Partitioning rearranges an array into groups. It is the core of quicksort, and with three pointers it solves the zeros, ones and twos problem in one pass.

---

<!-- layout: anim -->
# Three-way partition
```anim
{
  "type": "array",
  "title": "Three-way partition with lo, mid and hi",
  "frames": [
    {"values": [2, 0, 1, 2, 1, 0, 0, 2], "pointers": {"lo": 0, "mid": 0, "hi": 7}, "highlight": [0], "caption": "Group 0s, 1s and 2s. Left of lo is 0, right of hi is 2."},
    {"values": [2, 0, 1, 2, 1, 0, 0, 2], "pointers": {"lo": 0, "hi": 6, "mid": 0}, "highlight": [0], "done": [7], "caption": "mid sees 2: swap it to hi and shrink hi. Do not advance mid yet."},
    {"values": [0, 0, 1, 2, 1, 0, 2, 2], "pointers": {"lo": 0, "hi": 5, "mid": 0}, "highlight": [0], "done": [6, 7], "caption": "mid sees 2: swap it to hi and shrink hi. Do not advance mid yet."},
    {"values": [0, 0, 1, 2, 1, 0, 2, 2], "pointers": {"lo": 1, "hi": 5, "mid": 1}, "highlight": [1], "done": [0, 6, 7], "caption": "mid sees 0: swap it to lo, then advance lo and mid."},
    {"values": [0, 0, 1, 2, 1, 0, 2, 2], "pointers": {"lo": 2, "hi": 5, "mid": 2}, "highlight": [2], "done": [0, 1, 6, 7], "caption": "mid sees 0: swap it to lo, then advance lo and mid."},
    {"values": [0, 0, 1, 2, 1, 0, 2, 2], "pointers": {"lo": 2, "hi": 5, "mid": 3}, "highlight": [3], "done": [0, 1, 6, 7], "caption": "mid sees 1: it already belongs in the middle. Advance mid."},
    {"values": [0, 0, 1, 0, 1, 2, 2, 2], "pointers": {"lo": 2, "hi": 4, "mid": 3}, "highlight": [3], "done": [0, 1, 5, 6, 7], "caption": "mid sees 2: swap it to hi and shrink hi. Do not advance mid yet."},
    {"values": [0, 0, 0, 1, 1, 2, 2, 2], "pointers": {"lo": 3, "hi": 4, "mid": 4}, "highlight": [4], "done": [0, 1, 2, 5, 6, 7], "caption": "mid sees 0: swap it to lo, then advance lo and mid."},
    {"values": [0, 0, 0, 1, 1, 2, 2, 2], "pointers": {"lo": 3, "hi": 4, "mid": 5}, "done": [0, 1, 2, 5, 6, 7], "caption": "mid sees 1: it already belongs in the middle. Advance mid."},
    {"values": [0, 0, 0, 1, 1, 2, 2, 2], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "mid passed hi. Every value sits in its group after 8 steps, one pass."}
  ]
}
```

???
Everything before lo is a zero and everything after hi is a two. Mid scans the unknown middle. When mid sees a zero, swap it to lo and advance both. When it sees a two, swap it to hi but do not advance mid, because the swapped-in value is unseen.

---

<!-- layout: bullets -->
# Three-sum by reduction
- Sort: **O(n log n)**
- Fix the first value `a[i]`
- Two pointers find pairs summing to `-a[i]`
- Skip equal neighbours to avoid repeated triples
- Total **O(n²)** instead of O(n³)

???
Three-sum is pair sum run once per first value. Sorting costs less than the quadratic loop, so it is free in big-O terms. Duplicates are handled by skipping equal neighbours, not by a set of tuples.

---

<!-- layout: compare -->
# Hash set or two pointers?
## Hash set
- Works on unsorted input
- **O(n)** time
- **O(n)** extra memory
## Sort plus two pointers
- Needs sorted order
- **O(n log n)** with the sort
- **O(1)** extra memory after sorting

???
Both solve pair sum. A hash set is faster on unsorted data but costs memory. Sorting first costs time but leaves you with constant extra memory and extends naturally to triples.

---

<!-- layout: bullets -->
# Common mistakes
- Moving the pointer that could still fix the sum
- Forgetting the input must be sorted
- Advancing `mid` after a swap with `hi`
- Using `lo <= hi` so an element pairs with itself
- Deleting from a list inside the scan

???
Each of these produces wrong answers, not crashes, which makes them dangerous. The fix in every case is to state the invariant and check each move against it. Deleting inside the scan also turns the loop quadratic.

---

<!-- layout: quiz -->
# The sum is too small. Which pointer moves?
- R moves left
- L moves right (correct)
- Both move inward
- Neither; restart

???
L moves right. Every partner of the left value is at most the right value, so every sum using the left value is too small. Moving R would make the sum even smaller.

---

<!-- layout: recap -->
# Recap
- Each move drops a value that cannot be in any answer
- Opposite ends need sorted or symmetric input
- Read and write pointers filter in place
- Fast and slow pointers find positions in linked lists
- Three-way partition is one pass but not stable

???
Two pointers is a proof technique as much as a coding trick. Say why each move is safe, state the time and space, and test the empty and all-equal cases. Next we extend the idea to windows that grow and shrink.
