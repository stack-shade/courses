---
title: "Linked lists"
subtitle: "Module 3: Linear structures"
---

<!-- layout: title -->
# Linked lists
Change pointers without losing a single node.

???
This lesson is about linked lists: chains of nodes joined by next pointers. We will learn three moves that solve most list problems: the dummy head, in-place reversal, and fast and slow pointers.

---

<!-- layout: numbers -->
# Why not just use an array?
- **999,990 shifts** to insert at index 10 of 1,000,000 items
- **2 pointer writes** to splice after a node you hold
- **O(i)** to reach position i in a linked list

???
Inserting near the front of a big array shifts almost every item. A linked list splices in constant time if you already hold the node before the gap. The price is that reaching position i means walking i arrows.

---

<!-- layout: diagram -->
# A list is a chain you enter at the head
```mermaid
flowchart LR
    H["head"] --> A["7"]
    A --> B["3"]
    B --> C["9"]
    C --> N["None"]
```
Lose the only reference to a node and everything after it is gone.

???
Each node holds a value and a reference to the next node. The only way in is the head reference. Every loop ends when it reaches None, and every bug in this lesson comes from losing a reference or missing that end.

---

<!-- layout: compare -->
# Array or linked list?
## Python list
- O(1) read by index
- O(n) insert near the front
- Contiguous, fast to scan
## Linked list
- O(n) read by position
- O(1) splice at a held node
- Scattered nodes, slower scans

???
The list wins on indexing and on cache behaviour, which matters a lot in practice. The linked list wins only when you splice at a node you already hold. In real Python code, the built-in list or a deque is usually the right answer.

---

<!-- layout: bullets -->
# The dummy head
- A fake node placed **before** the real head
- Every real node now has a predecessor
- Deleting the first node needs no special case
- The answer is always `dummy.next`

???
Deleting a node means rewriting its predecessor's next field. The first node has no predecessor, which forces a special case. A dummy node removes that case, so the loop body is the same for every node.

---

<!-- layout: code -->
# Delete every matching node
```python
def remove_all(head, target):
    dummy = ListNode(0, head)
    prev = dummy
    while prev.next:
        if prev.next.val == target:
            prev.next = prev.next.next   # unlink
        else:
            prev = prev.next             # keep, advance
    return dummy.next
```

???
This runs in linear time and constant space. Notice that we do not advance prev after unlinking, because the new neighbour has not been checked yet. If we advanced, two matches in a row would leave one behind.

---

<!-- layout: section -->
# Reversal
Three pointers, four steps, no lost nodes.

???
Reversing a list in place is the classic pointer drill. If you can do it without looking, most other list problems become variations.

---

<!-- layout: code -->
# Reverse in place
```python
def reverse(head):
    prev, curr = None, head
    while curr:
        nxt = curr.next     # 1. save the rest
        curr.next = prev    # 2. flip the arrow
        prev = curr         # 3. grow reversed part
        curr = nxt          # 4. move on
    return prev
```

???
Prev heads the reversed part, curr heads the rest. The order of the four lines matters: we save the rest before flipping the arrow. Time is O(n) and space is O(1).

---

<!-- layout: anim -->
# Watch the arrows flip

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

Bright arrows are the real next pointers after each iteration.

???
We start with every arrow pointing right. Each iteration flips one arrow to point left, then moves prev and curr one node forward. At every moment we hold two valid lists, the reversed part and the rest. When curr reaches None, prev is the new head.

---

<!-- layout: bullets -->
# Merge two sorted lists
- Dummy node plus a `tail` pointer
- Splice the smaller front node onto `tail`
- Attach the leftover list in one step
- **O(n + m)** time, **O(1)** extra space

???
Merging uses the dummy head again. We never copy nodes; we only relink them. Using less-than-or-equal keeps the merge stable, which matters for merge sort.

---

<!-- layout: section -->
# Fast and slow pointers
Two speeds answer questions about shape.

???
Many list questions are about shape: where is the middle, is there a loop, where does the loop start. Two pointers moving at different speeds answer all three in constant space.

---

<!-- layout: diagram -->
# The rho shape of a cycle
```mermaid
flowchart LR
    S["head"] --> T["tail: mu nodes"]
    T --> E["entrance"]
    E --> L["loop: lambda nodes"]
    L --> E
```
A tail leads into a loop.

???
A list with a cycle looks like the Greek letter rho. A straight tail of mu nodes leads to the entrance, and then a loop of lambda nodes. Floyd's algorithm first proves the loop exists, then finds the entrance.

---

<!-- layout: anim -->
# Floyd's algorithm on a real loop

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

Node 8 points back to node 3: mu is 2, lambda is 6.

???
Slow moves one node per step and fast moves two. Inside the loop, fast gains one node per step, so it cannot jump over slow, and they meet after six steps at node 7. Then one pointer restarts at the head, both move one step at a time, and they meet at node 3, the entrance.

---

<!-- layout: statement -->
# Meeting point plus mu steps lands on the entrance
Slow walked k steps, a whole number of laps; mu more steps completes a lap.

???
At the meeting point, the extra k steps that fast took are whole laps, so k is a multiple of lambda. Slow is k minus mu steps past the entrance. Walking mu more steps brings it back to the entrance, exactly when a pointer from the head arrives there too.

---

<!-- layout: bullets -->
# Worked example: palindrome in O(1) space
- Find the middle with slow and fast
- Reverse the second half in place
- Compare the halves node by node
- Reverse again to **restore** the input

???
We cannot copy the values, so we reverse the second half and compare it against the first. Each phase costs about half the list, so the total is linear. The step people forget is restoring the list for the caller.

---

<!-- layout: quiz -->
# In cycle detection, why compare nodes with `is`?
- `is` is faster than `==` for integers
- Equal values can live in different nodes (correct)
- `==` raises an error on node objects
- Python forbids `==` on objects with `__slots__`

???
A list like one, one, one has equal values everywhere but no cycle. We need to know whether two pointers refer to the same node object, which is exactly what is checks. Speed is not the reason.

---

<!-- layout: recap -->
# Recap
- Save `curr.next` before you overwrite it
- A dummy head removes head special cases
- Iterative reversal: O(n) time, O(1) space
- Slow and fast find middles and cycles in O(1) space
- In real Python, prefer `list` and `deque`

???
Pointer discipline is the whole game: save before you overwrite, and use a dummy head when the head might change. Two pointers at different speeds answer shape questions in constant space. And in production Python, reach for the built-ins first.
