# Blind 75: Coding Interview Patterns

**75 problems · 10 topics · individual progress tracking**

A focused course for learning the patterns behind coding interview questions instead of memorising isolated solutions. Every problem has its own lesson, a visual mental model, a worked approach, complexity analysis, common failure modes, an interview walkthrough and a six-question knowledge check.

## How to use the course

1. Start with the [course overview](https://stack-shade.github.io/courses/blind-75/).
2. Attempt each linked problem for 20–30 minutes before opening an editorial.
3. Write a brute-force baseline, then identify the repeated work.
4. State the invariant and explain why each update is safe.
5. Complete the knowledge check and mark the lesson done.
6. Revisit missed problems after a few days.

The course has 75 separately trackable lessons. Completion is saved by the course site in the browser you use.

## Curriculum

| Topic | Problems | Focus |
|---|---:|---|
| Array | 10 | Hashing, running state, prefix/suffix products, binary search and two pointers. |
| Binary | 5 | Bitwise operations and fixed-width integer representation. |
| Dynamic Programming | 11 | State definition, recurrence, base cases, memoisation and tabulation. |
| Graph | 8 | BFS, DFS, topological ordering, reverse reachability and connected components. |
| Interval | 5 | Sorting endpoints, merging overlap and greedy scheduling. |
| Linked List | 6 | Pointer rewiring, sentinels, fast/slow pointers and merging. |
| Matrix | 4 | Boundary simulation, in-place transforms and grid backtracking. |
| String | 10 | Frequency maps, stack validation, sliding windows and palindrome expansion. |
| Tree | 14 | Recursive tree properties, traversal, BST invariants, serialisation and prefix trees. |
| Heap / Priority Queue | 2 | Top-k selection and maintaining two ordered halves of a live data stream. |

## Suggested six-week rhythm

| Week | Topics | Problems |
|---|---|---:|
| 1 | Array + Binary | 15 |
| 2 | Dynamic Programming | 11 |
| 3 | Graph + Interval | 13 |
| 4 | Linked List + Matrix | 10 |
| 5 | String | 10 |
| 6 | Tree + Heap, then review misses | 16 |

Adjust the pace to your schedule. Re-solving a missed problem without hints is more valuable than rushing through the list once.

## Interview loop

```mermaid
flowchart LR
 A["Clarify"] --> B["Brute force"]
 B --> C["Find the pattern"]
 C --> D["State the invariant"]
 D --> E["Code and test"]
 E --> F["Explain complexity"]
```

## Attribution

Blind 75 is a community-known set of interview exercises. Problem names and links point to their original LeetCode statements. This course provides original explanations and study guidance; it is not affiliated with LeetCode or the original list author.

- [Open the Blind 75 course](https://stack-shade.github.io/courses/blind-75/)
- [NeetCode roadmap](https://neetcode.io/roadmap)
- [Tech Interview Handbook](https://www.techinterviewhandbook.org/)
