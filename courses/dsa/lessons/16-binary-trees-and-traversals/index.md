---
title: "Binary trees and traversals"
slug: "16-binary-trees-and-traversals"
number: 16
module: "trees"
summary: "Depth-first orders, level order, recursion on trees and the properties you compute with them."
objectives:
  - "Traverse a binary tree in pre-order, in-order, post-order and level order"
  - "Solve tree problems with a recursive function that combines answers from both children"
  - "Use level-order traversal for per-level questions"
prerequisites: ["05-recursion", "13-queues-and-deques"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OCW 6.006 Introduction to Algorithms, Spring 2020"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python documentation: collections.deque"
    url: "https://docs.python.org/3/library/collections.html#collections.deque"
  - title: "Python documentation: sys.setrecursionlimit"
    url: "https://docs.python.org/3/library/sys.html#sys.setrecursionlimit"
---

## Why this matters

A backup tool needs the total size of every folder on a disk with 200,000 folders and 3 million files. A folder's size is its own files plus the sizes of all its subfolders. If you compute each folder separately by walking everything under it, the root walks 3 million files, each of its children walks most of them again, and a disk with deep nesting does tens of millions of file reads.

There is a better way. Visit each folder once, children before parent, and let each folder add up the totals its children already returned. That is one pass: 200,000 folder visits and 3 million file reads, no repeats.

That "children first, then combine" pass is a **post-order traversal**, and it is the core move of this whole module. File systems, HTML documents, compiler syntax trees, org charts and JSON documents are all trees. The questions people ask about them (how deep, how big, is it balanced, what is the longest path, what does each level look like) are answered by one of four traversal orders plus a small recursive function.

This lesson uses **binary trees**, where each node has at most two children, called left and right. Everything carries over to trees with more children.

## Mental model

Think of a tree as a company where every manager can only talk to their direct reports. To answer "how many people work under you?", a manager asks each report the same question, waits for the answers, adds them up, and adds one for themselves. Nobody needs to see the whole company.

```mermaid
flowchart TD
    A["A: asks B and C, returns 1 + 3 + 3 = 7"] --> B["B: returns 1 + 1 + 1 = 3"]
    A --> C["C: returns 1 + 1 + 1 = 3"]
    B --> D["D: leaf, returns 1"]
    B --> E["E: leaf, returns 1"]
    C --> F["F: leaf, returns 1"]
    C --> G["G: leaf, returns 1"]
```

Notice that each node does a tiny amount of work: ask both children, combine two numbers, add its own part. The recursion does the walking. Every tree function in this lesson has that shape:

1. **Base case:** an empty tree (`None`) returns a neutral value, such as 0 for a count or -1 for a height.
2. **Recursive case:** call the function on `left` and `right`, then combine the two results with the current node.

Each node is visited once, so the time is O(n) for n nodes. The extra space is the recursion stack, which is as deep as the tree is tall: O(h), where h is the height.

## Tree vocabulary and representation

A few words come up in every tree problem. Here they are, defined on the tree above.

| Term | Meaning | Example in the tree above |
|---|---|---|
| Root | The one node with no parent | A |
| Leaf | A node with no children | D, E, F, G |
| Depth of a node | Edges from the root down to it | depth(A) = 0, depth(E) = 2 |
| Height of a node | Edges on the longest path down to a leaf | height(B) = 1, height(A) = 2 |
| Subtree | A node plus everything below it | B, D, E |
| Full binary tree | Every node has 0 or 2 children | yes |
| Complete binary tree | Every level full except maybe the last, filled left to right | yes |
| Perfect binary tree | All leaves at the same depth, all internal nodes have 2 children | yes, 2³ − 1 = 7 nodes |

Two numbers matter for cost. A perfect tree of height h has 2^(h+1) − 1 nodes, so n nodes need a height of only about log₂ n: a million nodes fit in height 19. A **degenerate** tree, where every node has one child, is a linked list in disguise: n nodes, height n − 1.

> [!NOTE]
> Some books count height in nodes instead of edges, so a single node has height 1. This course counts edges: a leaf has height 0 and an empty tree has height -1. Check which convention a problem uses before you answer.

In Python, a node is a small object with a value and two child references:

```python
from collections import deque
from typing import Optional


class TreeNode:
    def __init__(self, val, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right


def sample_tree() -> TreeNode:
    """The tree from the mental-model diagram: A at the root, leaves D, E, F, G."""
    return TreeNode("A",
                    TreeNode("B", TreeNode("D"), TreeNode("E")),
                    TreeNode("C", TreeNode("F"), TreeNode("G")))
```

Complete trees can also live in an array with no pointers at all: the children of index i are at 2i + 1 and 2i + 2. You met that layout with heaps in lesson 14, and you will see it again with segment trees in lesson 19.

## Depth-first orders

A **depth-first search (DFS)** goes as deep as it can down one branch before backing up. Every DFS on a binary tree visits the nodes in the same physical walk. The only thing that changes is *when* you record the current node relative to its two subtrees:

| Order | Rule | Result on the sample tree | Typical use |
|---|---|---|---|
| Pre-order | node, left, right | A B D E C F G | Copy or serialise a tree; print a folder outline |
| In-order | left, node, right | D B E A F C G | Read a binary search tree in sorted order |
| Post-order | left, right, node | D E B F G C A | Compute sizes and heights; delete a tree safely |

```mermaid
flowchart LR
    V["Arrive at node"] --> P["Pre: record here"]
    P --> L["Recurse left"]
    L --> I["In: record here"]
    I --> R["Recurse right"]
    R --> Q["Post: record here"]
    Q --> U["Return to parent"]
```

Notice that the three orders are three slots in one routine. Move the `append` line and you change the order.

```python
def preorder(root: Optional[TreeNode]) -> list:
    out = []

    def go(node):
        if node is None:
            return
        out.append(node.val)   # pre: before both subtrees
        go(node.left)
        go(node.right)

    go(root)
    return out


def inorder(root: Optional[TreeNode]) -> list:
    out = []

    def go(node):
        if node is None:
            return
        go(node.left)
        out.append(node.val)   # in: between the subtrees
        go(node.right)

    go(root)
    return out


def postorder(root: Optional[TreeNode]) -> list:
    out = []

    def go(node):
        if node is None:
            return
        go(node.left)
        go(node.right)
        out.append(node.val)   # post: after both subtrees

    go(root)
    return out


t = sample_tree()
assert preorder(t) == list("ABDECFG")
assert inorder(t) == list("DBEAFCG")
assert postorder(t) == list("DEBFGCA")
```

Each function visits every node once and does O(1) work there, so all three run in **O(n) time**. The recursion stack holds one frame per level of the current path, so the extra space is **O(h)**: O(log n) for a balanced tree and O(n) for a degenerate one. The output list adds O(n) if you keep it.

Here is pre-order on the sample tree. The badge on each node is the position at which it was recorded.

```anim
{
  "type": "graph",
  "title": "Pre-order DFS: node, left, right",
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
    {"active": ["nA"], "status": {"nA": "#1"}, "caption": "Visit A. Output so far: A."},
    {"active": ["nB"], "status": {"nA": "#1", "nB": "#2"}, "caption": "Visit B. Output so far: A B.", "edges": [["nA", "nB"]]},
    {"active": ["nD"], "status": {"nA": "#1", "nB": "#2", "nD": "#3"}, "caption": "Visit D. Output so far: A B D.", "edges": [["nB", "nD"]]},
    {"active": ["nE"], "status": {"nA": "#1", "nB": "#2", "nD": "#3", "nE": "#4"}, "caption": "Visit E. Output so far: A B D E.", "edges": [["nB", "nE"]]},
    {"active": ["nC"], "status": {"nA": "#1", "nB": "#2", "nD": "#3", "nE": "#4", "nC": "#5"}, "caption": "Visit C. Output so far: A B D E C.", "edges": [["nA", "nC"]]},
    {"active": ["nF"], "status": {"nA": "#1", "nB": "#2", "nD": "#3", "nE": "#4", "nC": "#5", "nF": "#6"}, "caption": "Visit F. Output so far: A B D E C F.", "edges": [["nC", "nF"]]},
    {"active": ["nG"], "status": {"nA": "#1", "nB": "#2", "nD": "#3", "nE": "#4", "nC": "#5", "nF": "#6", "nG": "#7"}, "caption": "Visit G last. Pre-order result: A B D E C F G.", "edges": [["nC", "nG"]]}
  ]
}
```

Notice that A is recorded the moment the walk arrives, before anything below it. Pre-order always lists a parent before its children.

Now post-order on the same tree:

```anim
{
  "type": "graph",
  "title": "Post-order DFS: left, right, node",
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
    {"active": ["nE"], "status": {"nD": "#1", "nE": "#2"}, "caption": "Visit E. Output so far: D E.", "edges": [["nB", "nE"]]},
    {"active": ["nB"], "status": {"nD": "#1", "nE": "#2", "nB": "#3"}, "caption": "Visit B. Output so far: D E B.", "edges": [["nA", "nB"]]},
    {"active": ["nF"], "status": {"nD": "#1", "nE": "#2", "nB": "#3", "nF": "#4"}, "caption": "Visit F. Output so far: D E B F.", "edges": [["nC", "nF"]]},
    {"active": ["nG"], "status": {"nD": "#1", "nE": "#2", "nB": "#3", "nF": "#4", "nG": "#5"}, "caption": "Visit G. Output so far: D E B F G.", "edges": [["nC", "nG"]]},
    {"active": ["nC"], "status": {"nD": "#1", "nE": "#2", "nB": "#3", "nF": "#4", "nG": "#5", "nC": "#6"}, "caption": "Visit C. Output so far: D E B F G C.", "edges": [["nA", "nC"]]},
    {"active": ["nA"], "status": {"nD": "#1", "nE": "#2", "nB": "#3", "nF": "#4", "nG": "#5", "nC": "#6", "nA": "#7"}, "caption": "Visit A last. Post-order result: D E B F G C A."}
  ]
}
```

Notice that A comes last. A node is recorded only after both of its subtrees are finished, which is exactly what the folder-size problem needs: a parent can only add up its children once they have reported.

### Iterative DFS with an explicit stack

Recursion uses Python's call stack. CPython stops a recursion at a default limit of 1,000 frames, so a degenerate tree with 5,000 nodes raises `RecursionError`. You can raise the limit with `sys.setrecursionlimit`, but very deep recursion can still crash the interpreter. The safer fix is to manage the stack yourself.

Pre-order is the easy one: pop a node, record it, push the right child, then the left child, so the left one comes off first.

```python
def preorder_iter(root: Optional[TreeNode]) -> list:
    out, stack = [], [root] if root else []
    while stack:
        node = stack.pop()
        out.append(node.val)
        if node.right:
            stack.append(node.right)
        if node.left:
            stack.append(node.left)   # pushed last, so popped first
    return out


def inorder_iter(root: Optional[TreeNode]) -> list:
    out, stack, node = [], [], root
    while stack or node:
        while node:                   # slide as far left as possible
            stack.append(node)
            node = node.left
        node = stack.pop()
        out.append(node.val)          # left subtree is done
        node = node.right             # now handle the right subtree
    return out


assert preorder_iter(sample_tree()) == preorder(sample_tree())
assert inorder_iter(sample_tree()) == inorder(sample_tree())

# A degenerate tree of 5,000 nodes: fine iteratively, too deep for default recursion.
deep = None
for v in range(5000):
    deep = TreeNode(v, left=deep)
assert inorder_iter(deep) == list(range(5000))
```

Both are O(n) time and O(h) extra space, the same as the recursive versions, but the stack now lives on the heap where it can grow to millions of entries. Iterative post-order is fiddlier; a common trick is to run pre-order with the children swapped (node, right, left) and reverse the output.

## Level order with a queue

Some questions are about levels, not paths: "what does each level look like?", "what is the rightmost node on each level?", "how far is the nearest leaf?". For these you want **breadth-first search (BFS)**, also called **level-order traversal**: visit the root, then every node at depth 1, then every node at depth 2, and so on.

The tool is a first-in, first-out queue. Take a node from the front, record it, and add its children to the back. Because children always join behind everyone already waiting, a whole level leaves the queue before the next level starts.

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

Notice that the queue never holds nodes from more than two adjacent levels. The badges show the visit number and the level, and the levels come out in order: A, then B C, then D E F G.

To group nodes by level, record the queue length at the start of each round. Exactly that many nodes belong to the current level.

```python
def level_order(root: Optional[TreeNode]) -> list[list]:
    if root is None:
        return []
    levels, q = [], deque([root])
    while q:
        size = len(q)                 # nodes on this level
        level = []
        for _ in range(size):
            node = q.popleft()        # O(1) on a deque; list.pop(0) is O(n)
            level.append(node.val)
            if node.left:
                q.append(node.left)
            if node.right:
                q.append(node.right)
        levels.append(level)
    return levels


assert level_order(sample_tree()) == [["A"], ["B", "C"], ["D", "E", "F", "G"]]
assert level_order(None) == []
```

Time is **O(n)**: each node enters and leaves the queue once. Space is **O(w)**, where w is the widest level. That is the trade-off against DFS. A perfect tree with a million nodes has about 500,000 leaves on its last level, so BFS may hold half the tree at once, while DFS holds only about 20 frames. On a degenerate tree it flips: BFS holds one node, DFS holds all of them.

```mermaid
flowchart TD
    Q{"What does the question need?"} -->|"per-level answer or nearest node"| B["BFS with a queue"]
    Q -->|"sorted order of a BST"| I["In-order DFS"]
    Q -->|"parent before children"| P["Pre-order DFS"]
    Q -->|"children's answers before parent"| O["Post-order DFS"]
```

Notice that the choice follows from the question, not from habit. Minimum depth is a good example: BFS can stop at the first leaf it meets, while DFS must explore every branch to be sure.

## Recursive tree functions

Most tree problems are post-order in disguise. You write a function that returns something about a subtree, trust it for the children, and combine.

### Height

The height of a node is 1 plus the larger child height. With an empty tree at -1, a leaf comes out as 1 + max(-1, -1) = 0.

```python
def height(node: Optional[TreeNode]) -> int:
    if node is None:
        return -1
    return 1 + max(height(node.left), height(node.right))


assert height(sample_tree()) == 2
assert height(None) == -1
```

The table below fills in as the recursion returns, on a lopsided tree where F is removed and E has a left child H.

```anim
{
  "type": "table",
  "title": "Height by post-order recursion",
  "columns": ["node", "left h", "right h", "height"],
  "caption": "Empty child counts as height -1, so a leaf has height 0.",
  "frames": [
    {"rows": [["D", "-1", "-1", "0"]], "highlightRows": [0], "caption": "D: 1 + max(-1, -1) = 0."},
    {"rows": [["D", "-1", "-1", "0"], ["H", "-1", "-1", "0"]], "highlightRows": [1], "caption": "H: 1 + max(-1, -1) = 0."},
    {"rows": [["D", "-1", "-1", "0"], ["H", "-1", "-1", "0"], ["E", "0", "-1", "1"]], "highlightRows": [2], "caption": "E: 1 + max(0, -1) = 1."},
    {"rows": [["D", "-1", "-1", "0"], ["H", "-1", "-1", "0"], ["E", "0", "-1", "1"], ["B", "0", "1", "2"]], "highlightRows": [3], "caption": "B: 1 + max(0, 1) = 2."},
    {"rows": [["D", "-1", "-1", "0"], ["H", "-1", "-1", "0"], ["E", "0", "-1", "1"], ["B", "0", "1", "2"], ["G", "-1", "-1", "0"]], "highlightRows": [4], "caption": "G: 1 + max(-1, -1) = 0."},
    {"rows": [["D", "-1", "-1", "0"], ["H", "-1", "-1", "0"], ["E", "0", "-1", "1"], ["B", "0", "1", "2"], ["G", "-1", "-1", "0"], ["C", "-1", "0", "1"]], "highlightRows": [5], "caption": "C: 1 + max(-1, 0) = 1."},
    {"rows": [["D", "-1", "-1", "0"], ["H", "-1", "-1", "0"], ["E", "0", "-1", "1"], ["B", "0", "1", "2"], ["G", "-1", "-1", "0"], ["C", "-1", "0", "1"], ["A", "2", "1", "3"]], "highlightRows": [6], "caption": "Root A returns 1 + max(2, 1) = 3, the tree height in edges."}
  ]
}
```

Notice that rows appear in post-order: D, H, E, B, G, C, A. No row can be filled before both of its children's rows exist.

### Returning two things at once

Some properties need more than one number from each child. A tree is **height-balanced** if, at every node, the two child heights differ by at most 1. The naive version calls `height` at every node, which is O(n²) on a degenerate tree because each call rewalks the whole subtree. The fix is to return the height and the verdict together, and to stop early with a sentinel.

```python
def is_balanced(root: Optional[TreeNode]) -> bool:
    def check(node) -> int:
        """Height of the subtree, or -2 if it is unbalanced somewhere."""
        if node is None:
            return -1
        lh = check(node.left)
        if lh == -2:
            return -2
        rh = check(node.right)
        if rh == -2 or abs(lh - rh) > 1:
            return -2
        return 1 + max(lh, rh)

    return check(root) != -2


assert is_balanced(sample_tree())
lopsided = TreeNode(1, TreeNode(2, TreeNode(3)))
assert not is_balanced(lopsided)
```

That is **O(n) time and O(h) space**. The same pattern, "return what the parent needs, track the global answer on the side", solves the diameter problem in the worked example below.

```mermaid
flowchart TD
    N["node"] --> L["left call returns height hL"]
    N --> R["right call returns height hR"]
    L --> C["combine at node"]
    R --> C
    C --> UP["return 1 + max(hL, hR) to parent"]
    C --> BEST["update best with hL + hR + 2"]
```

Notice the two outputs. The parent only wants a height, because a path that reaches the parent can only use one branch of this node. The best path that bends *through* this node uses both branches, so it goes into a separate global answer.

## Worked example

**Problem.** The **diameter** of a binary tree is the number of edges on the longest path between any two nodes. The path does not have to pass through the root. Find it in one pass.

Take this tree of 9 nodes:

```text
            1
          /   \
         2     3
        / \
       4   5
      /     \
     6       7
    /         \
   8           9
```

The longest path is 8, 6, 4, 2, 5, 7, 9: six edges, and it never touches the root 1. Any "go through the root" shortcut gives the wrong answer here, which is why the problem is a good test.

**Step 1: decide what each call returns.** Each call returns the height of its subtree, so the parent can extend a path downwards through one child.

**Step 2: decide the side answer.** At each node, the longest path that bends at that node has length (hL + 1) + (hR + 1), where an empty child has height -1 and so contributes 0 edges. Keep the maximum in a variable.

**Step 3: run it by hand, in post-order.**

| Node | hL | hR | Bend path (hL + hR + 2) | Returns height | Best so far |
|---|---|---|---|---|---|
| 8 | -1 | -1 | 0 | 0 | 0 |
| 6 | 0 | -1 | 1 | 1 | 1 |
| 4 | 1 | -1 | 2 | 2 | 2 |
| 9 | -1 | -1 | 0 | 0 | 2 |
| 7 | -1 | 0 | 1 | 1 | 2 |
| 5 | -1 | 1 | 2 | 2 | 2 |
| 2 | 2 | 2 | 6 | 3 | 6 |
| 3 | -1 | -1 | 0 | 0 | 6 |
| 1 | 3 | 0 | 5 | 4 | 6 |

At node 2 the left side reaches down 3 edges to 8 and the right side 3 edges to 9, so the bend path is 6. At the root, the best path is only 4 + 1 = 5, so 6 stands.

**Step 4: code it.**

```python
def diameter(root: Optional[TreeNode]) -> int:
    best = 0

    def h(node) -> int:
        nonlocal best
        if node is None:
            return -1
        lh, rh = h(node.left), h(node.right)
        best = max(best, lh + rh + 2)   # path that bends at this node
        return 1 + max(lh, rh)          # what the parent can extend

    h(root)
    return best


n = {i: TreeNode(i) for i in range(1, 10)}
n[1].left, n[1].right = n[2], n[3]
n[2].left, n[2].right = n[4], n[5]
n[4].left, n[6].left = n[6], n[8]
n[5].right, n[7].right = n[7], n[9]
assert diameter(n[1]) == 6
assert diameter(TreeNode(0)) == 0
assert diameter(sample_tree()) == 4
```

**Step 5: state the cost.** Each node is visited once with O(1) work: **O(n) time**. The recursion stack is **O(h)**: 5 frames here, about log₂ n for a balanced tree, up to n for a degenerate one. For trees deeper than about 1,000 levels in Python, convert to an explicit stack.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Recursive DFS | Shortest code; matches the problem's structure | O(h) call stack; Python limit of about 1,000 frames by default | Height is known to be small, such as a balanced tree |
| Iterative DFS with a stack | No recursion limit; same O(h) space | More code; post-order is awkward | Input may be deep or adversarial |
| BFS with a queue | Natural for levels; can stop at the first match by depth | O(w) space, up to about n/2 on the last level of a perfect tree | Per-level output, nearest leaf, shortest distance |
| Array layout (index 2i + 1, 2i + 2) | No pointers; cache-friendly | Only works well for complete trees | Heaps and segment trees |

Failure modes to watch for:

- **Stack overflow on skewed input.** A sorted list inserted into a plain binary search tree builds a degenerate tree. A recursive traversal of 100,000 such nodes fails in Python.
- **Quadratic recomputation.** Calling `height` inside a function that is itself called on every node turns O(n) into O(n²) on a skewed tree.
- **Wrong base value.** Returning 0 for an empty tree in a height function shifts every answer by one. Decide whether you count edges or nodes and keep it consistent.

## Common mistakes

- **Forgetting the `None` case:** the recursion crashes with an attribute error on the first leaf's child. Put `if node is None` as the first line of every tree function.
- **Using `list.pop(0)` as a queue:** each pop shifts the whole list, so BFS becomes O(n²). Use `collections.deque` and `popleft()`.
- **Mixing levels in BFS:** reading `len(q)` inside the loop instead of once per round lets children leak into the current level. Store the level size before you start popping.
- **Assuming the answer goes through the root:** diameter and maximum path sum can live entirely inside one subtree. Track a global best at every node.
- **Recomputing child results:** calling `height(node.left)` twice, once to check and once to return, can make the function exponential on some shapes. Store each result in a local variable.

## In an interview

Tree questions are among the most common in coding interviews: maximum depth, same tree, invert a tree, level-order output, right side view, diameter, lowest common ancestor and path sums. The interviewer wants to see that you can pick a traversal from the question and write the recursion cleanly.

A strong answer names the traversal and why ("I need children's heights before the parent, so post-order"), states the base case out loud, gives O(n) time and O(h) space with h explained for balanced and skewed trees, and tests on an empty tree, a single node and a skewed tree.

Likely follow-ups:

- **"Can you do it without recursion?"** Yes: use an explicit stack for DFS or a deque for BFS. The asymptotic cost is the same; the stack moves off the call stack.
- **"What is the space complexity, really?"** O(h) for DFS, where h is log n balanced and n skewed. For BFS it is O(w), the widest level, which can be about n/2.
- **"Can you do in-order with O(1) extra space?"** Morris traversal temporarily rewires right pointers to walk back up, then restores them. It runs in O(n) time with no stack, at the cost of modifying the tree during the walk.

## Practice

1. Write a function that returns the value of the last node on each level, as seen from the right side of the tree. For the sample tree the answer is A, C, G. Give the time and space.

> [!TIP]
> **Answer:** Run the level-order loop and append the value of the last node popped in each round (index `size - 1`). Time O(n), space O(w) for the queue. A DFS alternative visits right before left and records the first node seen at each new depth, with O(h) space.

2. The **minimum depth** of a tree is the number of nodes on the shortest path from the root to a leaf. Why is BFS a better fit than DFS here, and what is the trap in the recursive version?

> [!TIP]
> **Answer:** BFS can return at the first leaf it dequeues, so on a tree with a shallow leaf it may visit only a few nodes; DFS must explore everything. The trap in recursion: a node with one child is not a leaf, so `1 + min(left, right)` is wrong when one side is empty. Use the non-empty side in that case. Both versions are O(n) time in the worst case.

3. Two trees are the same if they have the same shape and the same values. Write the check and state its cost.

> [!TIP]
> **Answer:** `same(a, b)` returns True if both are `None`, False if only one is `None` or the values differ, otherwise `same(a.left, b.left) and same(a.right, b.right)`. It is O(min(n, m)) time because it stops at the first difference, and O(h) stack space.

## Recap

- A tree function has a base case for `None` and a recursive case that combines the two children's answers.
- Pre-order, in-order and post-order are one walk with the record step in a different place.
- Post-order is the workhorse: sizes, heights, balance and diameter all need the children's answers first.
- Level order uses a deque; read the queue length once per round to separate levels.
- DFS costs O(h) space and BFS costs O(w); a degenerate tree makes h = n, a perfect tree makes w about n/2.
- Return what the parent needs and track the global best on the side when the answer may bend through any node.
- Python's default recursion limit is about 1,000 frames, so use an explicit stack for deep trees.

## Further reading

- [Introduction to Algorithms (CLRS), MIT Press](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the chapters on binary search trees and elementary data structures define tree walks and their costs.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): the binary trees lectures and notes cover traversal order, subtree augmentation and height.
- [Python docs: collections.deque](https://docs.python.org/3/library/collections.html#collections.deque): the O(1) append and pop at both ends that makes BFS linear.
- [Python docs: sys.setrecursionlimit](https://docs.python.org/3/library/sys.html#sys.setrecursionlimit): the recursion limit and why raising it is risky.
