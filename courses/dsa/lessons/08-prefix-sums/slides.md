---
title: "Prefix sums and difference arrays"
subtitle: "Module 2: Core patterns"
---

<!-- layout: title -->
# Prefix sums and difference arrays
Pay once up front, then answer every range question in constant time.

???
This lesson covers three tools built on running totals. Prefix sums answer range sums in constant time. A prefix sum plus a hash map counts subarrays with a target sum, even with negative values. Difference arrays apply range updates with two writes each.

---

<!-- layout: numbers -->
# A busy dashboard
- **1,000,000** days of data
- **100,000** range queries a day
- **10¹¹** additions if each query sums its range
- **1** subtraction per query with a prefix array

???
Summing every range from scratch would cost up to a million additions per query. A prefix array costs a million additions once. After that, every query is one subtraction.

---

<!-- layout: diagram -->
# The odometer rule
```mermaid
flowchart LR
    A["a: 3, -1, 4, 2, -2, 5"] --> P["P: 0, 3, 2, 6, 8, 6, 11"]
    P --> Q["sum a[l..r] = P[r+1] - P[l]"]
```
The leading zero removes every special case.

???
P of i is the sum of the first i elements. Like an odometer, you find the distance of a stretch by subtracting two readings. The array has n plus one entries, and P of zero is zero.

---

<!-- layout: anim -->
# Build, then query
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

???
Each new entry is the previous entry plus one element. After six steps the array is complete. The sum of a two through a four is P of five minus P of two, which is six minus two, four.

---

<!-- layout: code -->
# Prefix sums in Python
```python
from itertools import accumulate

a = [3, -1, 4, 2, -2, 5]
p = list(accumulate(a, initial=0))

def range_sum(p, l, r):
    return p[r + 1] - p[l]

assert p == [0, 3, 2, 6, 8, 6, 11]
assert range_sum(p, 2, 4) == 4
```

???
The standard library builds the array in one call with accumulate and initial zero. Building is O(n) time and space, and every query is O(1). In fixed-width languages, use sixty-four-bit integers for the prefix array.

---

<!-- layout: statement -->
# A subarray sums to k when P[l] = P[r+1] − k.
So count earlier prefixes equal to the current one minus k.

???
This rewrite is the whole trick. As you walk left to right, the current running total is P of r plus one. Every earlier prefix equal to that total minus k marks the start of a subarray ending here with sum k. A hash map counts them in constant time.

---

<!-- layout: anim -->
# Counting subarrays that sum to 3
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

???
We start with prefix zero seen once. At index one the prefix is three, and zero was seen once, so one subarray. At the last element the prefix is six, and three was seen twice, so two subarrays end there. The total is five.

---

<!-- layout: code -->
# One pass with a hash map
```python
def count_subarrays_with_sum(a, k):
    seen = {0: 1}
    run = count = 0
    for x in a:
        run += x
        count += seen.get(run - k, 0)
        seen[run] = seen.get(run, 0) + 1
    return count

assert count_subarrays_with_sum([1, 2, -1, 3, -2, 3], 3) == 5
```

???
Look up first, then record. That order stops a subarray of length zero from counting when k is zero. This is O(n) time and O(n) space, and it works with negative values.

---

<!-- layout: compare -->
# Sliding window or prefix map?
## Sliding window
- Needs a monotone rule
- Positive values only for sums
- **O(1)** extra space
## Prefix sum plus map
- Any integers, including negatives
- Exact sums and remainders
- **O(n)** extra space

???
If all values are positive, the sliding window is lighter. With negative values or exact-sum counting, the prefix map is the tool. The extra memory is the price of handling negatives.

---

<!-- layout: bullets -->
# Change what the map stores
- **First index** of each prefix: longest subarray with sum k
- **Remainder mod m:** subarrays divisible by m
- **Map 0 to −1:** longest balanced stretch of 0s and 1s
- **Prefix XOR:** range XOR in O(1)

???
The same pass answers many questions. For the longest subarray, keep the earliest index of each prefix. For divisibility, count remainders. For balanced binary stretches, turn zeros into minus ones and look for sum zero.

---

<!-- layout: section -->
# Difference arrays
Many range updates, one read at the end.

???
Now the problem is reversed. Instead of many queries, we have many updates that add a value to a whole range. We only read the array once all updates are in.

---

<!-- layout: anim -->
# Three range updates, two writes each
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

???
Adding three to positions one to four writes plus three at index one and minus three at index five. Each update touches exactly two cells. A final prefix sum over the difference array gives the finished values.

---

<!-- layout: bullets -->
# Worked example: bike rentals
- 6 bikes, 4 bookings over days 0 to 9
- Difference array gives usage `[4, 4, 7, 7, 5, 5, 7, 7, 2, 2]`
- Days 2, 3, 6 and 7 are overbooked
- Bike-days for days 2 to 7: `P[8] − P[2] = 38`

???
Each booking is a range add, so it costs two writes. One prefix sum gives the bikes out per day, and we can see four overbooked days. A second prefix sum answers the accountant's range question with one subtraction.

---

<!-- layout: compare -->
# Static or changing data?
## Static data
- Prefix array: **O(1)** queries
- Difference array: **O(1)** updates
- Rebuild costs **O(n)**
## Interleaved updates and queries
- Prefix array goes stale
- Fenwick or segment tree
- **O(log n)** for both

???
Prefix and difference arrays shine when the data is loaded in a batch. If updates and queries alternate, every update would force an O(n) rebuild. Lesson 19 covers Fenwick and segment trees for that case.

---

<!-- layout: quiz -->
# Why is seen initialised to {0: 1}?
- To avoid a KeyError on the first lookup
- So subarrays starting at index 0 are counted (correct)
- So the answer is never zero
- To make the map ordered

???
The empty prefix, zero, is the start of every subarray that begins at index zero. Without it, a subarray like the first two elements summing to k would be missed. The get call already avoids KeyError.

---

<!-- layout: recap -->
# Recap
- `P[r + 1] − P[l]` gives any range sum in O(1)
- Prefix sum plus hash map counts sum-k subarrays in O(n)
- It works with negative values
- Difference arrays apply range updates with two writes
- Interleaved updates need a Fenwick or segment tree

???
Prefix sums trade a little memory for constant-time answers. Remember the leading zero, look up before you record, and use sixty-four-bit integers outside Python. Next we look at binary search, the other way to cut work from linear to logarithmic.
