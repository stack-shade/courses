---
title: "Linked lists"
slug: "11-linked-lists"
number: 11
module: "linear-structures"
summary: "Pointers, dummy heads, reversal, fast and slow pointers and cycle detection."
objectives:
  - "Manipulate linked lists without losing nodes"
  - "Reverse and merge lists"
  - "Detect cycles with fast and slow pointers"
prerequisites: ["02-big-o-and-complexity", "03-arrays-and-strings"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "The Art of Computer Programming, Volume 2 (Knuth)"
    url: "https://www-cs-faculty.stanford.edu/~knuth/taocp.html"
  - title: "Python docs: collections.deque"
    url: "https://docs.python.org/3/library/collections.html#collections.deque"
---

## Why this matters

You keep a playlist of 1,000,000 songs in a Python list, and the user drags one song to position 10. The list stores its items in one contiguous block, so inserting at index 10 shifts the 999,990 items after it one slot to the right. Removing from near the front does the same in reverse. Each of those moves is cheap, but a few thousand drags per minute adds up to billions of moves.

Now imagine each song knows only which song comes next. To insert after song 10 you change two arrows: the new song points at song 11, and song 10 points at the new song. That is a constant amount of work, whether the playlist has 10 songs or 10 million.

That is a **linked list**. It trades fast indexing for cheap splicing. You will rarely build one in production Python, because the built-in list and `collections.deque` cover most needs. But linked lists are everywhere underneath: free lists in memory allocators, the chains in some hash tables, the recency order inside an LRU cache, and the adjacency lists of graphs. And in interviews they are the standard test of whether you can change pointers without losing data.

This lesson teaches three moves that solve most linked-list problems: the dummy head, in-place reversal, and fast and slow pointers.

## Mental model

Picture a treasure hunt. Each card holds a value and the location of the next card. You are handed only the first card. To reach the fifth card you must follow four arrows; there is no shortcut.

```mermaid
flowchart LR
    H["head"] --> A["7 | next"]
    A --> B["3 | next"]
    B --> C["9 | next"]
    C --> D["4 | next"]
    D --> N["None"]
```

Notice two facts. First, the only way in is through `head`, so if you overwrite the only reference to a node before saving what it points to, the rest of the list is gone. Second, the last node points to `None`, which is how every loop knows when to stop.

Everything in this lesson follows from those two facts:

- **Order your pointer writes** so you never drop the last reference to the remaining list.
- **Know where your loop ends**: at `None` for a normal list, and possibly never if there is a cycle.

## Nodes, pointers and the dummy head

A node is a tiny object with two fields. In Python a class with `__slots__` keeps each node small.

```python
class ListNode:
    __slots__ = ("val", "next")

    def __init__(self, val, next=None):
        self.val = val
        self.next = next


def from_list(values):
    """Build a linked list from a Python list. O(n) time, O(n) space for the nodes."""
    dummy = ListNode(0)
    tail = dummy
    for v in values:
        tail.next = ListNode(v)
        tail = tail.next
    return dummy.next


def to_list(head):
    """Walk the list and collect values. O(n) time, O(n) space for the output."""
    out = []
    while head:
        out.append(head.val)
        head = head.next
    return out


assert to_list(from_list([7, 3, 9, 4])) == [7, 3, 9, 4]
assert from_list([]) is None
```

### Traversal, insertion and deletion

Traversal is a loop that moves a cursor along `next` until it reaches `None`. Finding the k-th node costs k steps, so access by position is O(n). Inserting or deleting *after a node you already hold* is O(1): you rewrite one or two `next` fields.

Deletion is the case that trips people up. To remove a node you need its **predecessor**, because the predecessor's `next` is the field that must change.

```mermaid
flowchart LR
    P["prev: 3"] -->|"before"| X["target: 9"]
    X --> Q["4"]
    P -.->|"after: prev.next = target.next"| Q
```

Notice that the target node is never touched. Once nothing points to it, Python's garbage collector reclaims it.

### The dummy head

Deleting the first node is special: it has no predecessor, and the function must return a new head. Code that handles this with an `if` at the top tends to grow bugs. A **dummy head** (also called a sentinel) is a fake node placed before the real head. Now every real node has a predecessor, and the answer is always `dummy.next`.

```python
def remove_all(head, target):
    """Delete every node whose value equals target.
    Time O(n): one pass. Space O(1): one dummy node and two references."""
    dummy = ListNode(0, head)
    prev = dummy
    while prev.next:
        if prev.next.val == target:
            prev.next = prev.next.next      # unlink, do not advance
        else:
            prev = prev.next
    return dummy.next


assert to_list(remove_all(from_list([2, 2, 5, 2, 7, 2]), 2)) == [5, 7]
assert to_list(remove_all(from_list([2, 2]), 2)) == []
assert to_list(remove_all(from_list([1, 3]), 2)) == [1, 3]
```

Notice that the loop does not advance `prev` after an unlink. The new `prev.next` has not been checked yet, and it might also be a target.

### Arrays versus linked lists

| Operation | Python list (dynamic array) | Singly linked list | Doubly linked list |
|---|---|---|---|
| Read item at index i | O(1) | O(i) | O(i) |
| Append at the end | O(1) amortised | O(1) with a tail pointer | O(1) |
| Insert or delete at the front | O(n) | O(1) | O(1) |
| Insert or delete after a held node | O(n) shift | O(1) | O(1) |
| Delete a held node (no predecessor) | O(n) | O(n) to find prev | O(1) |
| Memory per item | one reference, plus spare capacity | node object plus one link | node object plus two links |
| Cache behaviour | contiguous, fast scans | scattered, slow scans | scattered, slow scans |

The last row matters in practice. A CPU loads memory in cache lines, so scanning a contiguous array is much faster than chasing pointers to objects spread across the heap, even when both are O(n). Pick a linked structure because you need O(1) splicing at a held position, not because the Big-O table looks nicer.

## Reversal and merging

Reversing a list in place is the core pointer drill. Walk the list once with three references: `prev` (the already-reversed part), `curr` (the node being flipped) and `nxt` (a saved copy of `curr.next`).

```python
def reverse(head):
    """Reverse a singly linked list in place.
    Time O(n): each node is visited once. Space O(1): three references."""
    prev, curr = None, head
    while curr:
        nxt = curr.next      # 1. save the rest of the list
        curr.next = prev     # 2. flip this node's arrow
        prev = curr          # 3. grow the reversed part
        curr = nxt           # 4. move to the saved rest
    return prev


assert to_list(reverse(from_list([1, 2, 3, 4]))) == [4, 3, 2, 1]
assert reverse(None) is None
assert to_list(reverse(from_list([5]))) == [5]
```

The animation below was generated by running this exact loop on 1, 2, 3, 4 and recording every node's `next` field after each iteration. The bright arrows are the real `next` pointers at that moment.

```anim
{
  "type": "graph",
  "title": "Reversing 1 -> 2 -> 3 -> 4 in place",
  "interval": 2200,
  "nodes": [
    {"id": "L", "label": "None", "col": 0, "row": 1},
    {"id": "n1", "label": "1", "col": 1, "row": 1},
    {"id": "n2", "label": "2", "col": 2, "row": 1},
    {"id": "n3", "label": "3", "col": 3, "row": 1},
    {"id": "n4", "label": "4", "col": 4, "row": 1},
    {"id": "R", "label": "None", "col": 5, "row": 1}
  ],
  "edges": [
    {"from": "n1", "to": "n2"},
    {"from": "n2", "to": "n3"},
    {"from": "n3", "to": "n4"},
    {"from": "n4", "to": "R"},
    {"from": "n2", "to": "n1"},
    {"from": "n3", "to": "n2"},
    {"from": "n4", "to": "n3"},
    {"from": "n1", "to": "L"}
  ],
  "frames": [
    {"active": ["L", "n1"], "edges": [["n1", "n2"], ["n2", "n3"], ["n3", "n4"], ["n4", "R"]], "status": {"L": "prev", "n1": "curr"}, "caption": "Start: prev is None, curr is node 1. Every next pointer points right."},
    {"active": ["n1", "n2"], "edges": [["n1", "L"], ["n2", "n3"], ["n3", "n4"], ["n4", "R"]], "status": {"n1": "prev", "n2": "curr"}, "caption": "Save next, point node 1 back to None, then advance both pointers."},
    {"active": ["n2", "n3"], "edges": [["n1", "L"], ["n2", "n1"], ["n3", "n4"], ["n4", "R"]], "status": {"n2": "prev", "n3": "curr"}, "caption": "Save next, point node 2 back to node 1, then advance both pointers."},
    {"active": ["n3", "n4"], "edges": [["n1", "L"], ["n2", "n1"], ["n3", "n2"], ["n4", "R"]], "status": {"n3": "prev", "n4": "curr"}, "caption": "Save next, point node 3 back to node 2, then advance both pointers."},
    {"active": ["n4", "R"], "edges": [["n1", "L"], ["n2", "n1"], ["n3", "n2"], ["n4", "n3"]], "status": {"n4": "prev", "R": "curr"}, "caption": "curr is None. prev is the new head: 4, 3, 2, 1."}
  ]
}
```

Notice that at every frame the list is split into two valid lists: the reversed part starting at `prev`, which ends in `None` on the left, and the untouched part starting at `curr`. Step 1 of the loop is what keeps the untouched part reachable. If you swapped steps 1 and 2, `curr.next` would already point backwards and the rest of the list would be lost.

### The recursive version and its hidden cost

Reversal also has a short recursive form: reverse everything after the head, then hook the head on the end.

```python
def reverse_recursive(head):
    """Time O(n). Space O(n): one stack frame per node."""
    if head is None or head.next is None:
        return head
    new_head = reverse_recursive(head.next)
    head.next.next = head    # the old next node is now the tail; append head
    head.next = None
    return new_head


assert to_list(reverse_recursive(from_list([1, 2, 3, 4]))) == [4, 3, 2, 1]
```

It is elegant, but the call stack grows by one frame per node. CPython's default recursion limit is about 1,000 frames (see `sys.getrecursionlimit()`), so this raises `RecursionError` on a list of a few thousand nodes. Prefer the iterative version in Python.

### Merging two sorted lists

Merging is where the dummy head pays off again. Keep a `tail` pointer to the last node of the output and splice the smaller front node onto it.

```python
def merge_sorted(a, b):
    """Merge two sorted lists by relinking their nodes.
    Time O(n + m). Space O(1): no new nodes besides the dummy."""
    dummy = ListNode(0)
    tail = dummy
    while a and b:
        if a.val <= b.val:          # <= keeps the merge stable
            tail.next, a = a, a.next
        else:
            tail.next, b = b, b.next
        tail = tail.next
    tail.next = a if a else b       # attach whatever is left
    return dummy.next


assert to_list(merge_sorted(from_list([1, 4, 9]), from_list([2, 3, 10, 11]))) == [1, 2, 3, 4, 9, 10, 11]
assert to_list(merge_sorted(None, from_list([1]))) == [1]
```

```mermaid
flowchart LR
    D["dummy"] --> T["tail: last merged node"]
    A["front of a"] --> C{"a.val <= b.val?"}
    B["front of b"] --> C
    C -->|"yes"| SA["splice a, advance a"]
    C -->|"no"| SB["splice b, advance b"]
    SA --> T
    SB --> T
```

Notice that no node is copied. The merge only rewrites `next` fields, which is why linked lists make merge sort need O(1) extra space for the merge step, unlike arrays.

## Fast and slow pointers

Many questions about a list's shape can be answered with two cursors that move at different speeds. The pattern is often called the tortoise and the hare.

### Finding the middle

Move `slow` one node per step and `fast` two. When `fast` reaches the end, `slow` has covered half the distance.

```python
def middle(head):
    """Return the middle node (the second middle for even lengths).
    Time O(n). Space O(1)."""
    slow = fast = head
    while fast and fast.next:
        slow = slow.next
        fast = fast.next.next
    return slow


assert middle(from_list([10, 20, 30, 40, 50, 60, 70])).val == 40
assert middle(from_list([1, 2, 3, 4])).val == 3
```

```anim
{
  "type": "array",
  "title": "Find the middle with slow and fast pointers",
  "interval": 1600,
  "frames": [
    {"values": [10, 20, 30, 40, 50, 60, 70], "pointers": {"slow": 0, "fast": 0}, "highlight": [0], "caption": "Both pointers start at the head, index 0."},
    {"values": [10, 20, 30, 40, 50, 60, 70], "pointers": {"slow": 1, "fast": 2}, "highlight": [1], "caption": "slow moves to 20, fast jumps to 30."},
    {"values": [10, 20, 30, 40, 50, 60, 70], "pointers": {"slow": 2, "fast": 4}, "highlight": [2], "caption": "slow moves to 30, fast jumps to 50."},
    {"values": [10, 20, 30, 40, 50, 60, 70], "pointers": {"slow": 3, "fast": 6}, "highlight": [3], "caption": "fast is on the last node, so slow is on the middle: 40.", "done": [3]}
  ]
}
```

Notice the loop condition `fast and fast.next`. Both checks are needed, because `fast` jumps two nodes and either jump could land on `None`.

### Detecting a cycle

A bug or a malicious input can make the last node point back into the list. Then `while node:` never ends. You could store every visited node in a set, which costs O(n) memory. Floyd's cycle-finding algorithm uses O(1) memory: run `slow` and `fast` together. If there is no cycle, `fast` hits `None`. If there is one, both pointers end up inside the loop, and each step closes the gap between them by exactly one node, so `fast` cannot jump over `slow`. They must meet.

Knuth's *The Art of Computer Programming*, Volume 2, credits this idea to Robert W. Floyd.

```mermaid
flowchart LR
    S["head"] --> T1["tail of length mu"]
    T1 --> E["cycle entrance"]
    E --> L1["loop of length lambda"]
    L1 --> M["meeting point"]
    M --> E
```

Notice the "rho" shape: a straight tail of μ nodes leading into a loop of λ nodes. The algorithm has two phases. Phase 1 decides whether the loop exists. Phase 2 finds where it starts.

```python
def cycle_entrance(head):
    """Return the first node of the cycle, or None if the list ends.
    Time O(n): slow takes fewer than mu + lambda steps in phase 1. Space O(1)."""
    slow = fast = head
    while fast and fast.next:
        slow = slow.next
        fast = fast.next.next
        if slow is fast:             # identity, not value equality
            p = head
            while p is not slow:
                p = p.next
                slow = slow.next
            return p
    return None


nodes = [ListNode(v) for v in range(1, 9)]
for x, y in zip(nodes, nodes[1:]):
    x.next = y
nodes[-1].next = nodes[2]           # 8 -> 3 makes a loop of 6 nodes
assert cycle_entrance(nodes[0]) is nodes[2]
assert cycle_entrance(from_list([1, 2, 3])) is None
assert cycle_entrance(None) is None
```

Here is the run on a list where node 8 points back to node 3, so μ = 2 and λ = 6. The frames come from the function above with a recorder added.

```anim
{
  "type": "graph",
  "title": "Floyd's cycle detection on a list with a loop",
  "interval": 1800,
  "nodes": [
    {"id": "n1", "label": "1", "col": 0, "row": 1},
    {"id": "n2", "label": "2", "col": 1, "row": 1},
    {"id": "n3", "label": "3", "col": 2, "row": 1},
    {"id": "n4", "label": "4", "col": 3, "row": 1},
    {"id": "n5", "label": "5", "col": 4, "row": 1},
    {"id": "n6", "label": "6", "col": 4, "row": 2},
    {"id": "n7", "label": "7", "col": 3, "row": 2},
    {"id": "n8", "label": "8", "col": 2, "row": 2}
  ],
  "edges": [
    {"from": "n1", "to": "n2"},
    {"from": "n2", "to": "n3"},
    {"from": "n3", "to": "n4"},
    {"from": "n4", "to": "n5"},
    {"from": "n5", "to": "n6"},
    {"from": "n6", "to": "n7"},
    {"from": "n7", "to": "n8"},
    {"from": "n8", "to": "n3"}
  ],
  "frames": [
    {"active": ["n1"], "status": {"n1": "slow+fast"}, "caption": "Both pointers start at node 1. Nodes 3 to 8 form a loop."},
    {"active": ["n2", "n3"], "status": {"n2": "slow", "n3": "fast"}, "caption": "Step 1: slow moves 1 to node 2, fast moves 2 to node 3."},
    {"active": ["n3", "n5"], "status": {"n3": "slow", "n5": "fast"}, "caption": "Step 2: slow moves 1 to node 3, fast moves 2 to node 5."},
    {"active": ["n4", "n7"], "status": {"n4": "slow", "n7": "fast"}, "caption": "Step 3: slow moves 1 to node 4, fast moves 2 to node 7."},
    {"active": ["n5", "n3"], "status": {"n5": "slow", "n3": "fast"}, "caption": "Step 4: slow moves 1 to node 5, fast moves 2 to node 3."},
    {"active": ["n6", "n5"], "status": {"n6": "slow", "n5": "fast"}, "caption": "Step 5: slow moves 1 to node 6, fast moves 2 to node 5."},
    {"active": ["n7"], "status": {"n7": "slow+fast"}, "caption": "Step 6: slow and fast meet at node 7. A cycle exists."},
    {"active": ["n1", "n7"], "status": {"n1": "p1", "n7": "p2"}, "caption": "Phase 2: p1 restarts at the head, p2 stays at node 7."},
    {"active": ["n2", "n8"], "status": {"n2": "p1", "n8": "p2"}, "caption": "Both move one step: p1 at node 2, p2 at node 8."},
    {"active": ["n3"], "status": {"n3": "p1+p2"}, "caption": "Both move one step and meet at node 3: the cycle entrance."}
  ]
}
```

Notice that fast laps the loop and catches slow from behind after 6 steps. Then a fresh pointer from the head and the pointer at the meeting point reach node 3 together after exactly μ = 2 steps.

### Why phase 2 finds the entrance

When they meet, slow has taken k steps and fast has taken 2k. The extra k steps were whole laps of the loop, so k is a multiple of λ. Slow sits k − μ steps past the entrance. If you now walk μ more steps from there, you are k steps past the entrance in total, which is a whole number of laps, so you are back at the entrance. A pointer starting at the head also reaches the entrance after μ steps. So the two pointers meet exactly there. In our run, k = 6, λ = 6, and slow at node 7 is 4 steps past node 3; two more steps bring it to node 3.

> [!WARNING]
> Compare nodes with `is`, not `==`. Two different nodes can hold the same value, and a list `1 -> 1 -> 1` has no cycle even though every value is equal.

## Worked example

**Problem.** Given the head of a singly linked list, decide whether its values read the same forwards and backwards. Use O(1) extra space, and leave the list as you found it.

**Step 1: brute force.** Copy the values into a Python list and compare it with its reverse. That is O(n) time and O(n) space. Correct, but it breaks the space limit.

**Step 2: find the middle.** Use slow and fast pointers. For `1 -> 2 -> 3 -> 2 -> 1` (n = 5), slow stops at the node holding 3. For an even list such as `1 -> 2 -> 2 -> 1`, the version below stops at the end of the first half, so the second half starts at `slow.next`.

**Step 3: reverse the second half in place.** For n = 5, the second half after the middle is `2 -> 1`; reversed, it is `1 -> 2`.

**Step 4: compare.** Walk one pointer from the head and one from the reversed half. Compare 1 with 1, then 2 with 2. The second pointer runs out after ⌊n / 2⌋ = 2 comparisons, so the list is a palindrome.

**Step 5: restore.** Reverse the second half again and reattach it, so the caller's list is unchanged. Functions that silently mutate their input cause bugs far from where they happen.

```python
def is_palindrome(head):
    """Time O(n): about n/2 + n/2 + n/2 + n/2 = 2n pointer moves.
    Space O(1): a fixed number of references."""
    if head is None or head.next is None:
        return True
    slow, fast = head, head
    while fast.next and fast.next.next:     # slow ends at the end of the first half
        slow = slow.next
        fast = fast.next.next
    second = reverse(slow.next)
    p, q, ok = head, second, True
    while q:
        if p.val != q.val:
            ok = False
            break
        p, q = p.next, q.next
    slow.next = reverse(second)             # restore the original order
    return ok


for vals, want in [([1, 2, 3, 2, 1], True), ([1, 2, 2, 1], True), ([1, 2, 3], False),
                   ([7], True), ([], True), ([1, 2], False)]:
    h = from_list(vals)
    assert is_palindrome(h) == want, vals
    assert to_list(h) == vals                # input left unchanged
```

Count the work for n = 5: about 2 steps to find the middle, 2 node flips to reverse, 2 comparisons, and 2 flips to restore. Every phase is at most about n/2, so the total is linear, and only five references are ever alive at once.

The tests check odd length, even length, a mismatch, a single node, an empty list and a two-node mismatch. They also check that the list is unchanged afterwards, which is the requirement candidates most often forget.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Python `list` | O(1) indexing, compact memory, fast scans | O(n) insert or delete near the front | Almost always, by default |
| `collections.deque` | O(1) append and pop at both ends | O(n) access in the middle; no slicing | Queues, stacks, sliding windows |
| Hand-written singly linked list | O(1) splice after a held node; O(1)-space merge | O(n) indexing; a predecessor is needed to delete | Interview problems; building other structures |
| Hand-written doubly linked list | O(1) delete of any held node | Two links per node; more pointers to keep consistent | LRU caches, editors, ordered free lists |
| Visited set for cycle checks | Simple; finds the entrance directly | O(n) extra memory | Memory is plentiful and clarity matters |
| Floyd's two pointers | O(1) extra memory | Harder to explain; needs the phase 2 argument | Memory is tight, or the interviewer asks for O(1) space |

Failure modes to watch for:

- **Lost tail.** Writing `curr.next = prev` before saving `curr.next` cuts the list. The rest of the nodes become unreachable and are garbage collected.
- **Infinite loop.** A cycle, or a reversal that forgets to set the old head's `next` to `None`, makes traversal run forever. In the recursive reversal, `head.next = None` prevents a two-node cycle.
- **Off-by-one middles.** `while fast and fast.next` returns the second middle of an even list; `while fast.next and fast.next.next` returns the first. Pick the one your algorithm needs and test both parities.
- **Deep recursion.** Recursive list code hits Python's recursion limit near 1,000 nodes by default.
- **Shared nodes.** If two lists share a tail, mutating one changes the other. Copy before mutating when the caller still holds a reference.

## Common mistakes

- Advancing `prev` right after unlinking a node: it skips the new neighbour, which might also need deleting. Advance only when you keep the node.
- Handling "delete the head" with a special case: the branch is easy to get wrong. Use a dummy head and return `dummy.next`.
- Checking only `fast` and not `fast.next`: `fast.next.next` then raises `AttributeError` on even-length lists. Guard both.
- Comparing nodes with `==` in cycle detection: equal values are not the same node. Use `is`.
- Forgetting to restore or document a mutation: callers who reuse the list get silent corruption. Restore it, or say in the docstring that the function consumes its input.
- Using `list.pop(0)` to simulate a linked list in Python: each call shifts every remaining item, so it is O(n). Use `collections.deque.popleft()`, which is O(1).

## In an interview

Linked lists show up as short problems where the trick is pointer discipline: reverse a list or a sub-range, merge two sorted lists, remove the n-th node from the end, find the middle, detect a cycle, check a palindrome, or reorder a list. Interviewers watch how you avoid losing nodes and how you handle the empty list and the one-node list.

A strong answer draws the nodes and arrows before coding, names each pointer, states the loop invariant ("`prev` heads the reversed part, `curr` heads the rest"), uses a dummy head for anything that may change the head, and states O(n) time and O(1) space. Then it tests on an empty list, one node, two nodes, and an odd and even length.

Likely follow-ups:

- **"Can you find where the cycle starts?"** Yes: after the meeting point, move one pointer to the head and step both one node at a time. They meet at the entrance, because the meeting point is a whole number of laps minus μ from it.
- **"How long is the cycle?"** From the meeting point, keep one pointer still and walk the other until it returns. The count is λ.
- **"Why would you ever use a linked list in Python?"** Rarely directly. You use them inside structures that need O(1) removal of a known element, such as an LRU cache built from a hash map and a doubly linked list.

## Practice

1. Write a function that removes the k-th node from the end of a list in one pass. For `1 -> 2 -> 3 -> 4 -> 5` and k = 2, the result is `1 -> 2 -> 3 -> 5`. What happens when k equals the length?

> [!TIP]
> **Answer:** Put a dummy before the head and start two pointers there. Move the first pointer k + 1 steps ahead, then move both until the first is `None`. The second now sits just before the target, so set `second.next = second.next.next` and return `dummy.next`. When k equals the length, the target is the real head, and the dummy makes that case work with no special branch. O(n) time, O(1) space.

2. Two singly linked lists might merge into a shared tail, like a Y. Find the first shared node in O(n + m) time and O(1) space, or return `None`.

> [!TIP]
> **Answer:** Walk pointer `a` over list A then list B, and pointer `b` over list B then list A, comparing with `is` at each step. Both travel exactly len(A) + len(B) nodes, so they line up at the first shared node, or both reach `None` together if there is none. A second method: measure both lengths, advance the longer list by the difference, then walk both in step.

3. Reverse only positions 2 to 4 of `1 -> 2 -> 3 -> 4 -> 5`, giving `1 -> 4 -> 3 -> 2 -> 5`, in one pass and O(1) space.

> [!TIP]
> **Answer:** Use a dummy, walk to the node before position 2 (call it `before`), and run the three-pointer reversal for 3 nodes starting at `before.next`. After the loop, `prev` is the new front of the sub-range (4) and `curr` is the node after it (5). The old front (2) is now the sub-range's tail, so set `old_front.next = curr` and `before.next = prev`.

## Recap

- A singly linked list is a chain of nodes reachable only from `head`; positional access is O(n), splicing at a held node is O(1).
- Never overwrite the last reference to the remaining list: save `curr.next` before you change it.
- A dummy head gives every real node a predecessor, removes head special cases, and makes the answer `dummy.next`.
- Iterative reversal uses `prev`, `curr` and `nxt` for O(n) time and O(1) space; the recursive version uses O(n) stack.
- Merging sorted lists relinks nodes with a tail pointer and needs no new nodes.
- Slow and fast pointers find the middle and detect cycles in O(1) space; phase 2 from the head finds the cycle entrance.
- In real Python code, prefer `list` and `collections.deque`; reach for linked nodes when you need O(1) removal of a known element.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): chapter 10 covers linked lists with sentinels and pointer-based structures.
- [MIT OCW 6.006 Introduction to Algorithms, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): the sequence data structures lectures compare arrays and linked lists by operation cost.
- [The Art of Computer Programming (Knuth)](https://www-cs-faculty.stanford.edu/~knuth/taocp.html): Volume 2, section 3.1, discusses cycle detection in iterated sequences and credits the two-pointer idea to Floyd.
- [Python docs: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque): the standard library's O(1) double-ended queue, the usual replacement for a hand-written linked list.
- [Python docs: sys.getrecursionlimit](https://docs.python.org/3/library/sys.html#sys.getrecursionlimit): why deep recursion over long lists fails in CPython.
