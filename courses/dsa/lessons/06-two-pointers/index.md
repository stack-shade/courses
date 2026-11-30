---
title: "Two pointers"
slug: "06-two-pointers"
number: 6
module: "patterns"
summary: "Opposite-end and same-direction pointers on sorted arrays, strings and linked structures, with a proof of why each move is safe."
objectives:
  - "Recognise two-pointer problems"
  - "Prove why the pointers can move safely"
  - "Apply the pattern to pairs, partitions and dedupe"
prerequisites: ["02-big-o-and-complexity", "03-arrays-and-strings"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python Sorting HOWTO"
    url: "https://docs.python.org/3/howto/sorting.html"
---

## Why this matters

You have a sorted list of 1,000,000 product prices and a gift card worth exactly 13,000 cents. Is there a pair of products that uses the card exactly?

The obvious answer tries every pair. That is n(n − 1) / 2 pairs, which for n = 1,000,000 is about 500 billion additions. Assume, as an illustration, 100 million simple operations per second in compiled code: that is about 80 minutes. At an assumed 10 million per second in Python, it is about 14 hours.

The two-pointer answer looks at each price at most once. It does about 1,000,000 additions, which takes well under a second even in Python. Same input, same answer, roughly 500,000 times less work.

The trick is not clever arithmetic. It is a proof that most pairs can be thrown away without ever looking at them. Once you can write that proof, you can use the pattern on pairs, palindromes, in-place filtering, partitions and linked lists.

## Mental model

Think of two people walking along a sorted shelf: one starts at the cheap end, one at the expensive end. At every step they compare the two prices they are holding, and one of them takes a step inward. Neither ever walks backwards.

```mermaid
flowchart TD
    S["L at start, R at end"] --> C{"a[L] + a[R] vs target"}
    C -->|"equal"| F["Found the pair"]
    C -->|"too small"| A["L moves right"]
    C -->|"too big"| B["R moves left"]
    A --> T{"L < R?"}
    B --> T
    T -->|"yes"| C
    T -->|"no"| N["No pair exists"]
```

Notice that every arrow except "found" removes one element from the search for good. With n elements, that can happen at most n − 1 times, so the loop is O(n).

The general shape is this. You keep two indices into the data. Each step looks at the values under both, decides which index can move, and moves it. The pattern is correct only if you can say why the element you step past can never be part of the answer. That sentence is the **invariant**: a fact that is true before every step and stays true after it.

Two-pointer problems come in three families:

| Family | Pointers start | Move | Typical problems |
|---|---|---|---|
| Opposite ends | 0 and n − 1 | Towards each other | Pair sum in sorted data, palindromes, reversing, widest container |
| Same direction (read and write) | Both at the start | Read always moves, write sometimes | Remove duplicates, filter in place, move zeros |
| Fast and slow | Both at the head | Fast moves 2, slow moves 1 | Middle of a linked list, cycle detection |

How do you spot a two-pointer problem before you start coding? Look for these signals in the statement:

- **The input is sorted, or sorting it would not break the question.** Sorted order is what lets one comparison rule out a whole group of candidates.
- **The answer is a pair, a triple or a boundary.** "Two values that sum to", "the widest gap", "the closest pair".
- **The problem says "in place" or "O(1) extra space".** Read and write pointers are the standard way to filter an array without a second array.
- **The structure is symmetric.** Palindromes and reversals compare position i with position n − 1 − i.
- **You can only walk forwards.** On a singly linked list, two pointers at different speeds stand in for random access.

If none of these hold, two pointers is probably the wrong tool. For example, "count subarrays with sum k" on an array with negative numbers looks similar, but no pointer move can be justified, and lesson 08 solves it with prefix sums instead.

## Opposite-end pointers

### Pair sum in a sorted array

Here is the gift-card problem as code. The input is sorted in ascending order.

```python
def pair_with_sum(a: list[int], target: int) -> tuple[int, int] | None:
    """Return indices (i, j) with i < j and a[i] + a[j] == target, or None.

    Requires a to be sorted ascending. Time O(n), extra space O(1).
    """
    lo, hi = 0, len(a) - 1
    while lo < hi:
        s = a[lo] + a[hi]
        if s == target:
            return lo, hi
        if s < target:
            lo += 1          # a[lo] is too small for every remaining partner
        else:
            hi -= 1          # a[hi] is too big for every remaining partner
    return None


assert pair_with_sum([1, 2, 4, 6, 8, 9, 14, 15], 13) == (2, 5)
assert pair_with_sum([1, 2, 4], 100) is None
assert pair_with_sum([], 5) is None
assert pair_with_sum([5, 5], 10) == (0, 1)
```

Watch it run on eight sorted values with a target of 13.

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

Notice that every step greys out exactly one value, and the pair is found after five sums instead of the 28 a brute force could need.

### Why the moves are safe

The proof is short, and you should be able to say it out loud in an interview.

Suppose `a[lo] + a[hi] < target`. Every other candidate partner for `a[lo]` sits between `lo + 1` and `hi`, and because the array is sorted, each of them is at most `a[hi]`. So `a[lo]` plus any of them is at most `a[lo] + a[hi]`, which is already too small. `a[lo]` cannot be in any answer, so dropping it loses nothing.

The case `a[lo] + a[hi] > target` is the mirror image: every partner of `a[hi]` is at least `a[lo]`, so every sum involving `a[hi]` is too big.

The invariant is: **if a valid pair exists, both of its indices lie in the range from lo to hi.** It holds at the start because the range is the whole array. Each move keeps it true, by the argument above. When `lo` meets `hi` the range has fewer than two elements, so no pair exists.

> [!IMPORTANT]
> The proof uses sortedness. On unsorted input the same loop silently gives wrong answers. Either sort first, which costs O(n log n), or use a hash set instead, which costs O(n) extra memory.

### Palindromes and in-place reversal

A palindrome check is the same walk with a simpler rule: the characters under the two pointers must match. This version skips anything that is not a letter or a digit and ignores case, which is what most "is this phrase a palindrome" questions want.

```python
def is_palindrome(s: str) -> bool:
    """Letters and digits only, case-insensitive. Time O(n), extra space O(1)."""
    lo, hi = 0, len(s) - 1
    while lo < hi:
        if not s[lo].isalnum():
            lo += 1
        elif not s[hi].isalnum():
            hi -= 1
        elif s[lo].lower() != s[hi].lower():
            return False
        else:
            lo += 1
            hi -= 1
    return True


assert is_palindrome("Never odd or even.")
assert not is_palindrome("two pointers")
assert is_palindrome("")
assert is_palindrome("!!")
```

Reversing a list in place is the same walk with a swap at every step. Each swap fixes two positions, so n / 2 swaps reverse the list.

## Same-direction pointers: read and write

The second family uses two pointers that both move left to right. `read` visits every element once. `write` marks the end of the part of the array you have already decided to keep. Everything before `write` is final output; everything from `write` to `read` is free space you can overwrite.

```mermaid
flowchart LR
    K["Kept: indices 0 to write - 1"] --> W["write: next free slot"]
    W --> G["Garbage: safe to overwrite"]
    G --> R["read: next element to judge"]
    R --> U["Unseen"]
```

Notice the order of the regions. Because `write` never passes `read`, you never overwrite a value you have not looked at yet. That is the whole safety argument.

### Remove duplicates from a sorted array

Sorted input means duplicates sit next to each other. A value is new exactly when it differs from the last value you kept.

```python
def dedupe_sorted(a: list[int]) -> int:
    """Compact unique values to the front of a sorted list; return how many.

    Time O(n), extra space O(1).
    """
    if not a:
        return 0
    write = 1                       # a[0] is always kept
    for read in range(1, len(a)):
        if a[read] != a[write - 1]:
            a[write] = a[read]
            write += 1
    return write


nums = [1, 1, 2, 3, 3, 3, 4, 4]
k = dedupe_sorted(nums)
assert k == 4 and nums[:k] == [1, 2, 3, 4]
assert dedupe_sorted([]) == 0
assert dedupe_sorted([7]) == 1
```

```anim
{
  "type": "array",
  "title": "Remove duplicates in place",
  "frames": [
    {"values": [1, 1, 2, 3, 3, 3, 4, 4], "pointers": {"write": 1, "read": 1}, "highlight": [1], "caption": "Sorted input with duplicates. The first value is always kept, so write starts at 1."},
    {"values": [1, 1, 2, 3, 3, 3, 4, 4], "pointers": {"write": 1, "read": 1}, "highlight": [1], "done": [0], "caption": "1 repeats the last kept value 1. Skip it; only read moves."},
    {"values": [1, 2, 2, 3, 3, 3, 4, 4], "pointers": {"write": 2, "read": 2}, "highlight": [2], "done": [0, 1], "caption": "2 differs from the last kept value. Copy it to index 1, then advance write."},
    {"values": [1, 2, 3, 3, 3, 3, 4, 4], "pointers": {"write": 3, "read": 3}, "highlight": [3], "done": [0, 1, 2], "caption": "3 differs from the last kept value. Copy it to index 2, then advance write."},
    {"values": [1, 2, 3, 3, 3, 3, 4, 4], "pointers": {"write": 3, "read": 4}, "highlight": [4], "done": [0, 1, 2], "caption": "3 repeats the last kept value 3. Skip it; only read moves."},
    {"values": [1, 2, 3, 3, 3, 3, 4, 4], "pointers": {"write": 3, "read": 5}, "highlight": [5], "done": [0, 1, 2], "caption": "3 repeats the last kept value 3. Skip it; only read moves."},
    {"values": [1, 2, 3, 4, 3, 3, 4, 4], "pointers": {"write": 4, "read": 6}, "highlight": [6], "done": [0, 1, 2, 3], "caption": "4 differs from the last kept value. Copy it to index 3, then advance write."},
    {"values": [1, 2, 3, 4, 3, 3, 4, 4], "pointers": {"write": 4, "read": 7}, "highlight": [7], "done": [0, 1, 2, 3], "caption": "4 repeats the last kept value 4. Skip it; only read moves."},
    {"values": [1, 2, 3, 4, 3, 3, 4, 4], "muted": [4, 5, 6, 7], "done": [0, 1, 2, 3], "caption": "Done. The first 4 cells hold the unique values; the rest is leftover."}
  ]
}
```

Notice that `write` only moves when a new value appears, and that the cells after `write` still hold old values. The function returns a length rather than shrinking the list, because shrinking is a separate O(n) step that many callers do not need.

### Filter in place while keeping order

The same skeleton filters anything. To move every zero to the end while keeping the other values in their original order, swap each non-zero value back to `write`:

```python
def move_zeros(a: list[int]) -> None:
    """Non-zero values keep their order; zeros go to the end. O(n) time, O(1) space."""
    write = 0
    for read in range(len(a)):
        if a[read] != 0:
            a[write], a[read] = a[read], a[write]
            write += 1


nums = [0, 3, 0, 0, 7, 1]
move_zeros(nums)
assert nums == [3, 7, 1, 0, 0, 0]
```

The swap matters. A plain copy would leave stale non-zero values behind `write`; the swap carries the zeros forward instead.

### Fast and slow pointers on a linked list

A linked list has no index, so you cannot jump to the middle. Two pointers fix that: `fast` moves two nodes per step and `slow` moves one. When `fast` runs off the end, `slow` has covered half the distance.

```python
class Node:
    def __init__(self, val: int, next: "Node | None" = None):
        self.val = val
        self.next = next


def middle(head: Node | None) -> Node | None:
    """Middle node; for an even length, the second of the two middles. O(n) time, O(1) space."""
    slow = fast = head
    while fast and fast.next:
        slow = slow.next
        fast = fast.next.next
    return slow


def build(values: list[int]) -> Node | None:
    head = None
    for v in reversed(values):
        head = Node(v, head)
    return head


assert middle(build([1, 2, 3, 4, 5])).val == 3
assert middle(build([1, 2, 3, 4])).val == 3
assert middle(None) is None
```

The same idea detects cycles: if the list loops, `fast` eventually lands on `slow`. Lesson 11 covers that proof in full.

## Partitions with three pointers

Partitioning rearranges an array so that values sort into groups. It is the engine inside quicksort (lesson 10), and a two-pointer partition with three indices solves the classic "sort an array of 0s, 1s and 2s in one pass" problem. Edsger Dijkstra described it as the Dutch national flag problem, after the three colour bands.

Keep three regions plus one unknown region:

```mermaid
flowchart LR
    Z["0s: before lo"] --> O["1s: lo to mid - 1"]
    O --> U["Unknown: mid to hi"]
    U --> T["2s: after hi"]
```

Notice that the unknown region sits in the middle and shrinks by one cell on every step, so the loop ends after at most n steps.

```python
def three_way_partition(a: list[int], pivot: int) -> None:
    """Rearrange a into < pivot, == pivot, > pivot. One pass: O(n) time, O(1) space."""
    lo, mid, hi = 0, 0, len(a) - 1
    while mid <= hi:
        if a[mid] < pivot:
            a[lo], a[mid] = a[mid], a[lo]
            lo += 1
            mid += 1
        elif a[mid] == pivot:
            mid += 1
        else:
            a[mid], a[hi] = a[hi], a[mid]
            hi -= 1            # do not advance mid: the swapped-in value is unseen


colors = [2, 0, 1, 2, 1, 0, 0, 2]
three_way_partition(colors, 1)
assert colors == [0, 0, 0, 1, 1, 2, 2, 2]
```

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

Notice the asymmetry. After swapping a 2 to the back, `mid` stays put, because the value that came from `hi` has not been examined. After swapping a 0 to the front, `mid` can advance, because the value that came from `lo` was already examined and is a 1 (or `lo == mid`).

The partition is not stable: equal values can change their relative order. That rarely matters for plain numbers, but it matters when you partition records by a key, which is a theme lesson 10 returns to.

## Worked example

**Problem.** Given a list of integers, return every distinct triple of values that sums to zero. The same triple of values must not appear twice. This is the classic three-sum problem.

Input: `[-1, 0, 1, 2, -1, -4]`.

**Step 1: brute force.** Three nested loops try every triple: C(6, 3) = 20 triples here, and about n³ / 6 in general. For n = 3,000 that is about 4.5 billion triples. Removing duplicate triples needs a set of sorted tuples on top. Too slow.

**Step 2: reduce to a known pattern.** Fix the first value `a[i]`. Now you need two later values that sum to `-a[i]`. That is pair sum, and if the array is sorted, pair sum is two pointers in O(n). Running it once per `i` gives O(n²).

**Step 3: sort.** `[-4, -1, -1, 0, 1, 2]`. Sorting costs O(n log n), which is smaller than the O(n²) that follows, so it is free in the big-O sense.

**Step 4: walk it.**

- `i = 0`, value −4, need 4 from `[-1, -1, 0, 1, 2]`. The largest possible pair is 1 + 2 = 3, so the pointers cross with no match.
- `i = 1`, value −1, need 1 from `[-1, 0, 1, 2]`. `lo` = −1, `hi` = 2: sum 1, a match, record `[-1, -1, 2]`. Move both pointers: `lo` = 0, `hi` = 1: sum 1, a match, record `[-1, 0, 1]`. Pointers cross.
- `i = 2`, value −1 again. It equals the previous first value, so every triple it could start was already found. Skip it.
- `i = 3`, value 0, need 0 from `[1, 2]`: sum 3, too big, `hi` moves, pointers cross.

Result: `[[-1, -1, 2], [-1, 0, 1]]`.

**Step 5: handle duplicates.** Two places need care. Skip a first value equal to the previous first value. After a match, move `lo` past every copy of its value, so the same second value is not used twice.

```python
def three_sum_zero(nums: list[int]) -> list[list[int]]:
    """All distinct value triples summing to 0. Time O(n^2), extra space O(1) beyond sort and output."""
    a = sorted(nums)
    out = []
    for i in range(len(a) - 2):
        if a[i] > 0:
            break                         # all later values are positive too
        if i > 0 and a[i] == a[i - 1]:
            continue                      # same first value: same triples
        lo, hi = i + 1, len(a) - 1
        while lo < hi:
            s = a[i] + a[lo] + a[hi]
            if s < 0:
                lo += 1
            elif s > 0:
                hi -= 1
            else:
                out.append([a[i], a[lo], a[hi]])
                lo += 1
                while lo < hi and a[lo] == a[lo - 1]:
                    lo += 1               # skip copies of the second value
                hi -= 1
    return out


assert three_sum_zero([-1, 0, 1, 2, -1, -4]) == [[-1, -1, 2], [-1, 0, 1]]
assert three_sum_zero([0, 0, 0, 0]) == [[0, 0, 0]]
assert three_sum_zero([1, 2]) == []
```

**Step 6: complexity.** Sorting is O(n log n). The outer loop runs n times and each inner walk is O(n), so O(n²) time overall. Extra space is O(1) besides the output, plus whatever the sort uses: `sorted` makes an O(n) copy, and Timsort may use up to about n / 2 temporary slots. For n = 3,000, n² is 9 million steps instead of 4.5 billion triples.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Brute force over all pairs | Trivial to write, no preconditions | O(n²) time | n is tiny, or as a test oracle |
| Hash set of seen values | O(n) time on unsorted input | O(n) extra memory, no ordering | Input is unsorted and you need one pass |
| Sort, then two pointers | O(1) extra memory after sorting, easy to extend to triples | O(n log n) sort, loses original indices | Input is sorted already, or memory is tight |
| Read and write pointers | In-place, O(1) extra memory, keeps order | Mutates the input | Filtering or compacting an array you own |
| Three-way partition | One pass, O(1) memory | Not stable | Grouping by a small number of key classes |

Failure modes to watch for:

- **Unsorted input.** Opposite-end pointers on unsorted data return wrong answers, not errors. Assert or document the precondition.
- **Lost indices after sorting.** If the problem asks for original positions, sort a list of `(value, index)` pairs instead of the values.
- **Off-by-one at the meeting point.** Use `lo < hi` for pairs, because a single element cannot pair with itself. Use `mid <= hi` in the three-way partition, because the cell at `hi` is still unknown.
- **Infinite loops.** Every iteration must move at least one pointer. A branch that moves nothing (for example, forgetting `lo += 1` after a match) hangs.

## Common mistakes

- **Moving the wrong pointer:** moving `hi` when the sum is too small throws away the only values that could fix it. Tie each move to the sentence "this element cannot be in any answer".
- **Skipping the proof:** a two-pointer loop that "seems to work" on three examples can still miss answers. Write the invariant first, then the code.
- **Advancing `mid` after swapping with `hi`:** the swapped-in value has not been checked, so a 0 can end up stranded among the 1s. Only advance `mid` after looking at its value.
- **Deduplicating with a set of tuples in three-sum:** it works but hides an O(n²) memory risk and an extra sort per triple. Skip equal neighbours in the sorted array instead.
- **Shrinking the list inside the loop:** calling `pop` or `del` while scanning makes each removal O(n) and the loop O(n²). Compact with read and write pointers, then truncate once.
- **Using `while lo <= hi` for pair sum:** it lets `lo == hi` pair an element with itself. Use `lo < hi`.

## In an interview

Two pointers usually appears behind the words "sorted", "in place", "pair" or "without extra memory". Interviewers often start with an O(n²) or hash-map solution in mind and ask, "Can you do it with O(1) extra space?"

A strong answer names the pattern, states the precondition (sorted, or sort first), states the invariant in one sentence, explains why each move is safe, and gives time and space complexity. Then it tests the edge cases: empty input, one element, all equal values, no answer.

Likely follow-ups:

- **"The array is not sorted. What changes?"** Either sort first for O(n log n) time and O(1) extra space with an in-place sort, or use a hash set for O(n) time and O(n) space. Say which one you would pick given the constraints.
- **"Return all pairs, not just one."** After a match, move both pointers, and skip duplicates if the pairs must be distinct. The walk is still O(n).
- **"Why is the partition not stable, and does it matter?"** Swaps jump values over others with the same key. It matters only when equal keys carry other data whose order you must keep.

## Practice

1. Given a sorted list that may contain negative numbers, return the squares of all values in sorted order in O(n) time. For example, `[-7, -3, 2, 3, 11]` gives `[4, 9, 9, 49, 121]`.

> [!TIP]
> **Answer:** The largest square comes from one of the two ends, because the values with the largest absolute value sit there. Put `lo` at 0 and `hi` at n − 1, and fill an output list from the back: compare `abs(a[lo])` with `abs(a[hi])`, write the larger square at the current back position, and move that pointer inward. O(n) time, O(n) space for the output.

2. You have a sorted list and a target. Count the pairs `i < j` with `a[i] + a[j] < target`. For `[1, 2, 3, 4, 5]` and target 6 the answer is 4.

> [!TIP]
> **Answer:** Start with `lo = 0`, `hi = n − 1`. If `a[lo] + a[hi] < target`, then `a[lo]` pairs with every index from `lo + 1` to `hi`, so add `hi − lo` to the count and move `lo` right. Otherwise `a[hi]` is too big for every remaining partner, so move `hi` left. The pairs are (1,2), (1,3), (1,4) and (2,3): 4. O(n) time, O(1) space.

3. A list holds positive heights of vertical walls at positions 0 to n − 1. Two walls and the ground form a container; the water it holds is the distance between them times the shorter wall. Explain why moving the pointer at the shorter wall inward is safe.

> [!TIP]
> **Answer:** Say `h[lo] <= h[hi]`. Any container that uses wall `lo` with a partner inside the range is narrower than the current one, and its height is at most `h[lo]`. So none of them can beat the current area, and wall `lo` can be dropped. Moving the taller wall instead could skip the best answer. O(n) time, O(1) space.

## Recap

- Two pointers replaces "try every pair" with a walk that removes one candidate per step, turning O(n²) into O(n).
- Each move needs a reason: the element you step past cannot be part of any answer. State that as an invariant.
- Opposite-end pointers need sorted input (or a symmetric structure, as in palindromes).
- Read and write pointers filter or compact an array in place; `write` never passes `read`.
- Fast and slow pointers find the middle of a linked list and detect cycles in O(1) extra space.
- A three-way partition groups values in one pass but is not stable.
- Sorting first costs O(n log n), which is often cheaper than the O(n²) you remove.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 7 covers partitioning inside quicksort, with a loop-invariant proof.
- [MIT OCW 6.006 Introduction to Algorithms](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): lecture notes and problem sets on arrays, sorting and linked structures.
- [Python Sorting HOWTO](https://docs.python.org/3/howto/sorting.html): how to sort first, including sorting by key and keeping original indices.
- [Python built-in types: lists](https://docs.python.org/3/builtins/stdtypes.html#lists): the in-place list operations (`sort`, `reverse`, slice assignment) used in this lesson.
