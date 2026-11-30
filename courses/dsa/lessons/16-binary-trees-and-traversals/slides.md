---
title: "Binary trees and traversals"
subtitle: "Module 4: Trees"
---

<!-- layout: title -->
# Binary trees and traversals
Four ways to walk a tree, and one recursive shape that solves most tree problems.

???
This lesson opens the trees module. We will walk a binary tree in four orders, see why each one exists, and learn the recursive pattern behind most tree questions. Everything later in the module, from search trees to union-find, builds on this.

---

<!-- layout: numbers -->
# One pass instead of millions
- **200,000** folders on a backup disk
- **3 million** files under them
- **1 visit** per folder with a children-first walk

???
A backup tool needs every folder's total size. Computing each folder separately rereads the same files many times. Visiting each folder once, children before parent, and adding up what the children return does the whole job in a single pass.

---

<!-- layout: diagram -->
# Ask your children, then combine
```mermaid
flowchart TD
    A["A: 1 + 3 + 3 = 7"] --> B["B: 1 + 1 + 1 = 3"]
    A --> C["C: 1 + 1 + 1 = 3"]
    B --> D["D: 1"]
    B --> E["E: 1"]
    C --> F["F: 1"]
    C --> G["G: 1"]
```
Each node does a tiny amount of work. The recursion does the walking.

???
Think of a manager who can only talk to direct reports. To count the people below, each manager asks each report, adds the answers and adds one. Every tree function in this lesson has that shape: a base case for an empty tree, then combine the two children.

---

<!-- layout: bullets -->
# Words you need
- **Root**: no parent. **Leaf**: no children
- **Depth**: edges from the root down to a node
- **Height**: edges on the longest path down to a leaf
- Perfect tree of height h holds **2^(h+1) − 1** nodes
- Degenerate tree: every node has one child, height n − 1

???
We count height in edges, so a leaf has height zero and an empty tree has height minus one. A perfect tree is very short: a million nodes fit in height nineteen. A degenerate tree is a linked list in disguise, and that is the case that breaks recursion.

---

<!-- layout: section -->
# Depth-first orders
Same walk, three places to record the node.

???
Depth-first search goes as deep as it can before backing up. Pre-order, in-order and post-order all use the same walk. They differ only in when you write the node down.

---

<!-- layout: code -->
# Move one line, change the order
```python
def walk(node, out, order):
    if node is None:
        return
    if order == "pre":
        out.append(node.val)
    walk(node.left, out, order)
    if order == "in":
        out.append(node.val)
    walk(node.right, out, order)
    if order == "post":
        out.append(node.val)
```

???
Here are all three orders in one function. Record before both subtrees and you get pre-order. Record between them and you get in-order. Record after both and you get post-order. Each is O of n time and O of h stack space.

---

<!-- layout: anim -->
# In-order: left, node, right

```anim
{
  "type": "graph",
  "title": "In-order DFS: left, node, right",
  "nodes": [
    {"id": "nA", "label": "A", "col": 2, "row": 0},
    {"id": "nB", "label": "B", "col": 1, "row": 1},
    {"id": "nD", "label": "D", "col": 0, "row": 2},
    {"id": "nE", "label": "E", "col": 2, "row": 2},
    {"id": "nC", "label": "C", "col": 4, "row": 1},
    {"id": "nF", "label": "F", "col": 3, "row": 2},
    {"id": "nG", "label": "G", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "nA", "to": "nB"},
    {"from": "nB", "to": "nD"},
    {"from": "nB", "to": "nE"},
    {"from": "nA", "to": "nC"},
    {"from": "nC", "to": "nF"},
    {"from": "nC", "to": "nG"}
  ],
  "frames": [
    {"active": ["nA"], "caption": "Start at the root A. Nothing visited yet."},
    {"active": ["nD"], "status": {"nD": "#1"}, "caption": "Visit D. Output so far: D.", "edges": [["nB", "nD"]]},
    {"active": ["nB"], "status": {"nD": "#1", "nB": "#2"}, "caption": "Visit B. Output so far: D B.", "edges": [["nA", "nB"]]},
    {"active": ["nE"], "status": {"nD": "#1", "nB": "#2", "nE": "#3"}, "caption": "Visit E. Output so far: D B E.", "edges": [["nB", "nE"]]},
    {"active": ["nA"], "status": {"nD": "#1", "nB": "#2", "nE": "#3", "nA": "#4"}, "caption": "Visit A. Output so far: D B E A."},
    {"active": ["nF"], "status": {"nD": "#1", "nB": "#2", "nE": "#3", "nA": "#4", "nF": "#5"}, "caption": "Visit F. Output so far: D B E A F.", "edges": [["nC", "nF"]]},
    {"active": ["nC"], "status": {"nD": "#1", "nB": "#2", "nE": "#3", "nA": "#4", "nF": "#5", "nC": "#6"}, "caption": "Visit C. Output so far: D B E A F C.", "edges": [["nA", "nC"]]},
    {"active": ["nG"], "status": {"nD": "#1", "nB": "#2", "nE": "#3", "nA": "#4", "nF": "#5", "nC": "#6", "nG": "#7"}, "caption": "Visit G last. In-order result: D B E A F C G.", "edges": [["nC", "nG"]]}
  ]
}
```

On a search tree, this order is sorted order.

???
The walk starts at A but records nothing yet, because the left subtree comes first. It slides down to D, records it, then B, then E. Only then is A recorded, in the middle. The right side follows the same rule: F, C, G.

---

<!-- layout: compare -->
# Which order for which job
## Pre-order and in-order
- Pre: parent before children
- Copy or serialise a tree
- In: sorted output of a search tree
## Post-order
- Children before parent
- Sizes, heights, balance checks
- Free or delete a tree safely

???
Pick the order from what the question needs. If a parent must be handled before its children, use pre-order. If the parent needs its children's answers, which is most of the time, use post-order.

---

<!-- layout: bullets -->
# Recursion depth is a real limit
- Python's default recursion limit is about **1,000** frames
- A degenerate tree of 5,000 nodes raises `RecursionError`
- Fix: an explicit stack on the heap
- Same O(n) time, same O(h) space

???
A sorted list inserted into a plain search tree builds a chain. Recursing down a long chain in Python fails at the default limit. An explicit stack does the same walk without that limit, so use it when the input may be deep.

---

<!-- layout: section -->
# Level order
A queue visits the tree one level at a time.

???
Some questions are about levels instead of paths. For those we use breadth-first search with a first-in, first-out queue.

---

<!-- layout: anim -->
# BFS with a queue

```anim
{
  "type": "graph",
  "title": "Level order with a queue",
  "nodes": [
    {"id": "nA", "label": "A", "col": 2, "row": 0},
    {"id": "nB", "label": "B", "col": 1, "row": 1},
    {"id": "nD", "label": "D", "col": 0, "row": 2},
    {"id": "nE", "label": "E", "col": 2, "row": 2},
    {"id": "nC", "label": "C", "col": 4, "row": 1},
    {"id": "nF", "label": "F", "col": 3, "row": 2},
    {"id": "nG", "label": "G", "col": 5, "row": 2}
  ],
  "edges": [
    {"from": "nA", "to": "nB"},
    {"from": "nB", "to": "nD"},
    {"from": "nB", "to": "nE"},
    {"from": "nA", "to": "nC"},
    {"from": "nC", "to": "nF"},
    {"from": "nC", "to": "nG"}
  ],
  "frames": [
    {"active": ["nA"], "status": {"nA": "queued"}, "caption": "Put the root A in the queue. Queue: A."},
    {"active": ["nA"], "status": {"nA": "#1 L0", "nB": "queued", "nC": "queued"}, "caption": "Pop A, enqueue B and C. Queue: B C.", "edges": [["nA", "nB"], ["nA", "nC"]]},
    {"active": ["nB"], "status": {"nA": "#1 L0", "nB": "#2 L1", "nC": "queued", "nD": "queued", "nE": "queued"}, "caption": "Pop B, enqueue D and E. Queue: C D E.", "edges": [["nB", "nD"], ["nB", "nE"]]},
    {"active": ["nC"], "status": {"nA": "#1 L0", "nB": "#2 L1", "nC": "#3 L1", "nD": "queued", "nE": "queued", "nF": "queued", "nG": "queued"}, "caption": "Pop C, enqueue F and G. Queue: D E F G.", "edges": [["nC", "nF"], ["nC", "nG"]]},
    {"active": ["nD"], "status": {"nA": "#1 L0", "nB": "#2 L1", "nC": "#3 L1", "nD": "#4 L2", "nE": "queued", "nF": "queued", "nG": "queued"}, "caption": "Pop D, a leaf. Queue: E F G."},
    {"active": ["nE"], "status": {"nA": "#1 L0", "nB": "#2 L1", "nC": "#3 L1", "nD": "#4 L2", "nE": "#5 L2", "nF": "queued", "nG": "queued"}, "caption": "Pop E, a leaf. Queue: F G."},
    {"active": ["nF"], "status": {"nA": "#1 L0", "nB": "#2 L1", "nC": "#3 L1", "nD": "#4 L2", "nE": "#5 L2", "nF": "#6 L2", "nG": "queued"}, "caption": "Pop F, a leaf. Queue: G."},
    {"active": ["nG"], "status": {"nA": "#1 L0", "nB": "#2 L1", "nC": "#3 L1", "nD": "#4 L2", "nE": "#5 L2", "nF": "#6 L2", "nG": "#7 L2"}, "caption": "Pop G. Queue empty. Level order: A | B C | D E F G."}
  ]
}
```

Children join the back of the queue, so a whole level leaves before the next.

???
Start with the root in the queue. Pop A and enqueue B and C. Pop B and enqueue D and E, then C with F and G. The leaves come out last. The levels appear in order because children always wait behind everyone already queued.

---

<!-- layout: code -->
# Group nodes by level
```python
from collections import deque

def level_order(root):
    levels, q = [], deque([root] if root else [])
    while q:
        level = []
        for _ in range(len(q)):      # size of this level
            node = q.popleft()
            level.append(node.val)
            q.extend(c for c in (node.left, node.right) if c)
        levels.append(level)
    return levels
```

???
Read the queue length once at the start of each round. Exactly that many nodes belong to the current level. Use a deque, because popping from the front of a Python list is linear and makes BFS quadratic.

---

<!-- layout: compare -->
# DFS or BFS: count the memory
## DFS
- Holds one root-to-node path
- O(h): about 20 frames for a million balanced nodes
- Up to n on a degenerate tree
## BFS
- Holds up to one full level
- O(w): about n/2 on a perfect tree's last level
- Can stop at the first match by depth

???
Both are linear time, so memory decides. Depth-first holds a path, breadth-first holds a level. A wide, balanced tree favours depth-first. A question about the nearest leaf favours breadth-first, because it can stop early.

---

<!-- layout: diagram -->
# Diameter: two outputs per node
```mermaid
flowchart TD
    N["node"] --> L["left height hL"]
    N --> R["right height hR"]
    L --> C["combine"]
    R --> C
    C --> UP["return 1 + max(hL, hR)"]
    C --> BEST["best = max(best, hL + hR + 2)"]
```
The parent gets one branch; the global answer can use both.

???
The longest path in a tree may bend at any node, not just the root. So each call returns a height to its parent and, on the side, updates a global best with the path that bends right here. One pass, O of n time.

---

<!-- layout: code -->
# Diameter in one pass
```python
def diameter(root):
    best = 0

    def h(node):
        nonlocal best
        if node is None:
            return -1
        lh, rh = h(node.left), h(node.right)
        best = max(best, lh + rh + 2)
        return 1 + max(lh, rh)

    h(root)
    return best
```

???
This is post-order. Each call gets both child heights, updates the best bend path, and returns its own height. In the lesson's example the longest path has six edges and never touches the root, which is why tracking a global best matters.

---

<!-- layout: quiz -->
# A tree is a chain of 100,000 nodes. Which traversal is safest in Python?
- Recursive in-order, it is O(n)
- Iterative DFS with an explicit stack (correct)
- Recursive post-order with a higher base case
- Any recursion, since Python has no depth limit

???
Every option is linear time, but the recursive ones need one frame per level. A chain of a hundred thousand nodes is far beyond Python's default limit of about a thousand frames. An explicit stack does the same walk without that limit.

---

<!-- layout: recap -->
# Recap
- Base case for `None`, then combine both children
- Pre, in and post differ only in when you record
- Post-order computes sizes, heights, balance and diameter
- BFS uses a deque and a per-round level size
- DFS space O(h), BFS space O(w)
- Track a global best when the answer can bend anywhere

???
Every tree function is a base case plus a combine step. Choose the traversal from the question, count the memory with height or width, and switch to an explicit stack when the tree may be deep. Next lesson adds an ordering rule to the tree and gets binary search trees.
