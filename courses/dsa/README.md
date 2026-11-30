# Data Structures and Algorithms: Patterns for Interviews and Real Code

Learn the patterns behind coding problems, see every algorithm move, and write solutions you can explain.

This is the companion classroom for the StackShade data structures and algorithms series. It takes you from "what does O(n log n) actually mean?" to solving tree, graph and dynamic programming problems under interview conditions, and to picking the right structure in real code. Every lesson starts from a concrete problem, shows the brute force, finds the idea that makes it faster, animates the algorithm step by step, and ends with the trade-offs, the common bugs and how to explain the solution out loud.

## Who this course is for

- Students preparing for coding interviews.
- Self-taught developers filling in computer science fundamentals.
- Engineers who want to recognise the right structure for a real problem.

You should be comfortable writing small programs in Python or another language, and you need high-school algebra. All code is Python 3.10 or newer. The labs use only the standard library, so there is nothing to install.

By the end you will be able to:

- analyse the time and space complexity of code, including amortised cost;
- recognise the pattern behind a new problem, such as two pointers, a sliding window, a monotonic stack or a DP state;
- implement core data structures from scratch and test them against a reference;
- solve tree, graph and dynamic programming problems;
- explain and test a solution under interview conditions;
- pick the right structure for real code and back the choice with measurements.

## How the course is organised

The course has six modules and 30 lessons, about 38 hours in total including labs and projects. Each module ends with a checkpoint. Around the lessons sit four kinds of practice:

| Type | What it is | Where |
|---|---|---|
| Lesson | A 2,500–3,500 word article with animated walkthroughs, a slide deck and a short quiz | `lessons/NN-slug/` |
| Case study | A real kind of system built from the course's structures, in design-interview order, with a slide deck | `case-studies/NN-slug/` |
| Lab | A small Python program that makes one idea measurable, plus "break it" experiments | `labs/NN-slug/` |
| Project | A multi-day build with milestones, reference tests, benchmarks and a rubric | `projects/<slug>/` |
| Checkpoint | 10–12 questions across a module plus one design prompt with a rubric | `checkpoints/` |

The [glossary](glossary.json) defines the course's terms and names the lesson that teaches each one.

```mermaid
flowchart LR
    A["Lesson article"] --> B["Quiz"]
    B --> C["Lab"]
    C --> D["Case study"]
    D --> E["Checkpoint"]
    E --> F["Project"]
```

A typical path through one topic: read the lesson and step through its animations, take its quiz, run the lab that measures it, then see the structure used inside a complete case study. Checkpoints close each module, and projects tie several modules together.

## Modules and lessons

### Module 1: Foundations

How to think about algorithms and the structures every solution uses.

| # | Lesson | What you learn |
|---|---|---|
| 1 | [How to solve algorithm problems](lessons/01-how-to-solve-problems/index.md) | A repeatable method: understand, examples, brute force, optimise, code, test. |
| 2 | [Big-O and complexity](lessons/02-big-o-and-complexity/index.md) | Counting work, asymptotic notation, common growth rates, amortised cost and space. |
| 3 | [Arrays and strings](lessons/03-arrays-and-strings/index.md) | Memory layout, dynamic arrays, string immutability and in-place techniques. |
| 4 | [Hash maps and sets](lessons/04-hash-maps-and-sets/index.md) | Hashing, collisions, load factor, resizing and counting and lookup patterns. |
| 5 | [Recursion](lessons/05-recursion/index.md) | Base cases, the call stack, recursion trees and turning recursion into iteration. |

Checkpoint: [`checkpoint-01`](checkpoints/checkpoint-01.json)

### Module 2: Core patterns

Patterns that turn quadratic brute force into linear or logarithmic solutions.

| # | Lesson | What you learn |
|---|---|---|
| 6 | [Two pointers](lessons/06-two-pointers/index.md) | Opposite-end and same-direction pointers on sorted arrays, strings and linked structures. |
| 7 | [Sliding window](lessons/07-sliding-window/index.md) | Fixed and variable windows with counts and invariants. |
| 8 | [Prefix sums and difference arrays](lessons/08-prefix-sums/index.md) | Range sums in constant time, subarray sum counting with maps and range updates. |
| 9 | [Binary search](lessons/09-binary-search/index.md) | Classic search, boundaries, rotated arrays and binary search on the answer. |
| 10 | [Sorting](lessons/10-sorting/index.md) | Merge sort, quicksort, heap sort, counting sort, stability and sorting as a first step. |

Checkpoint: [`checkpoint-02`](checkpoints/checkpoint-02.json)

### Module 3: Linear structures

Lists, stacks, queues, heaps and greedy choices.

| # | Lesson | What you learn |
|---|---|---|
| 11 | [Linked lists](lessons/11-linked-lists/index.md) | Pointers, dummy heads, reversal, fast and slow pointers and cycle detection. |
| 12 | [Stacks and monotonic stacks](lessons/12-stacks-and-monotonic-stacks/index.md) | Stack basics, matching brackets, expression evaluation and next-greater-element problems. |
| 13 | [Queues, deques and monotonic queues](lessons/13-queues-and-deques/index.md) | FIFO queues, circular buffers, deques and sliding-window maximum. |
| 14 | [Heaps and priority queues](lessons/14-heaps-and-priority-queues/index.md) | Binary heaps, heapify, top-k problems and merging sorted streams. |
| 15 | [Intervals and greedy algorithms](lessons/15-intervals-and-greedy/index.md) | Sorting intervals, merging, scheduling and proving a greedy choice. |

Checkpoint: [`checkpoint-03`](checkpoints/checkpoint-03.json)

### Module 4: Trees

Binary trees, search trees, tries and range-query structures.

| # | Lesson | What you learn |
|---|---|---|
| 16 | [Binary trees and traversals](lessons/16-binary-trees-and-traversals/index.md) | Depth-first orders, level order, recursion on trees and tree properties. |
| 17 | [Binary search trees](lessons/17-binary-search-trees/index.md) | Search, insert, delete, validation and why balance matters. |
| 18 | [Tries](lessons/18-tries/index.md) | Prefix trees for autocomplete, word search and prefix counting. |
| 19 | [Segment trees and Fenwick trees](lessons/19-segment-trees-and-fenwick-trees/index.md) | Range queries with point updates in logarithmic time. |
| 20 | [Union-find](lessons/20-union-find/index.md) | Disjoint sets with path compression and union by rank for connectivity problems. |

Checkpoint: [`checkpoint-04`](checkpoints/checkpoint-04.json)

### Module 5: Graphs

Representations, traversals, ordering, shortest paths and search.

| # | Lesson | What you learn |
|---|---|---|
| 21 | [Graphs, BFS and DFS](lessons/21-graphs-bfs-and-dfs/index.md) | Adjacency lists and matrices, breadth-first and depth-first search, grids as graphs. |
| 22 | [Topological sort](lessons/22-topological-sort/index.md) | Directed acyclic graphs, Kahn's algorithm, DFS ordering and cycle detection. |
| 23 | [Shortest paths](lessons/23-shortest-paths/index.md) | BFS for unweighted graphs, Dijkstra, Bellman-Ford and when each applies. |
| 24 | [Minimum spanning trees](lessons/24-minimum-spanning-trees/index.md) | Kruskal and Prim, the cut property and network design problems. |
| 25 | [Backtracking](lessons/25-backtracking/index.md) | Choose, explore, undo: subsets, permutations, combinations and pruning. |

Checkpoint: [`checkpoint-05`](checkpoints/checkpoint-05.json)

### Module 6: Dynamic programming and beyond

Turn exponential recursion into polynomial tables, plus bits, maths and interview strategy.

| # | Lesson | What you learn |
|---|---|---|
| 26 | [Dynamic programming fundamentals](lessons/26-dynamic-programming-fundamentals/index.md) | Overlapping subproblems, memoization, tabulation and defining states. |
| 27 | [DP on sequences and strings](lessons/27-dp-on-sequences-and-strings/index.md) | Longest increasing subsequence, longest common subsequence and edit distance. |
| 28 | [DP on grids, knapsack and intervals](lessons/28-dp-on-grids-knapsack-and-intervals/index.md) | Grid paths, 0/1 and unbounded knapsack, interval DP and space optimisation. |
| 29 | [Bit manipulation and maths](lessons/29-bit-manipulation-and-math/index.md) | Bitwise tricks, masks, modular arithmetic, primes and fast exponentiation. |
| 30 | [Interview strategy](lessons/30-interview-strategy/index.md) | Communicating, choosing patterns under time pressure, testing and handling being stuck. |

Checkpoint: [`checkpoint-06`](checkpoints/checkpoint-06.json)

## Case studies

Each case study takes a real kind of system and builds it from the structures in the course. They are shorter than system design case studies and go deeper into the data structure: its invariants, its cost per operation and how it fails under load.

| # | Case study | Level | Take it after |
|---|---|---|---|
| 01 | [Design an LRU cache](case-studies/01-lru-cache/index.md) | Beginner | Lesson 11: Linked lists |
| 02 | [Design an autocomplete engine](case-studies/02-autocomplete-engine/index.md) | Intermediate | Lesson 18: Tries |
| 03 | [Design a real-time leaderboard](case-studies/03-real-time-leaderboard/index.md) | Intermediate | Lesson 19: Segment trees and Fenwick trees |
| 04 | [Design a build dependency resolver](case-studies/04-build-dependency-resolver/index.md) | Intermediate | Lesson 22: Topological sort |
| 05 | [Design a route planner](case-studies/05-route-planner/index.md) | Advanced | Lesson 23: Shortest paths |
| 06 | [Design a text diff tool](case-studies/06-text-diff-tool/index.md) | Advanced | Lesson 27: DP on sequences and strings |

## Labs

| # | Lab | Take it after |
|---|---|---|
| 01 | [Measuring complexity](labs/01-measuring-complexity/README.md) | Lesson 2: Big-O and complexity |
| 02 | [Two pointers and sliding windows](labs/02-two-pointers-and-windows/README.md) | Lesson 7: Sliding window |
| 03 | [Binary search variants](labs/03-binary-search-variants/README.md) | Lesson 9: Binary search |
| 04 | [Sorting race](labs/04-sorting-race/README.md) | Lesson 10: Sorting |
| 05 | [A heap from scratch](labs/05-heap-from-scratch/README.md) | Lesson 14: Heaps and priority queues |
| 06 | [Binary search trees and balance](labs/06-bst-and-balance/README.md) | Lesson 17: Binary search trees |
| 07 | [Union-find](labs/07-union-find/README.md) | Lesson 20: Union-find |
| 08 | [Graph search on a grid](labs/08-graph-search/README.md) | Lesson 21: Graphs, BFS and DFS |
| 09 | [Dijkstra and A*](labs/09-dijkstra-and-a-star/README.md) | Lesson 23: Shortest paths |
| 10 | [Dynamic programming tables](labs/10-dp-table-builder/README.md) | Lesson 27: DP on sequences and strings |

## Projects

| Project | Level | Take it after |
|---|---|---|
| [Build a collections library](projects/collections-library/README.md) | Foundation | Lesson 14: Heaps and priority queues |
| [Build a text search engine](projects/text-search-engine/README.md) | Intermediate | Lesson 19: Segment trees and Fenwick trees |
| [Build a route planning service](projects/route-planning-service/README.md) | Advanced | Lesson 24: Minimum spanning trees |
| [Build an algorithm visualizer](projects/algorithm-visualizer/README.md) | Capstone | Lesson 30: Interview strategy |

## How to use each part

### Lessons

Each lesson follows the same order: why it matters, a mental model, two to five topic sections, a worked example, a trade-offs table, common mistakes, an interview section, practice problems with hidden answers, a recap and further reading. Read the mental model first even if you know the topic; later sections build on it. Try each practice problem for 15 to 20 minutes before you open its answer, and say your approach out loud as you would in an interview. Then take the quiz in `quiz.json`; every answer has an explanation, so a wrong answer is still useful.

### Animated walkthroughs

Most lessons contain animated figures that step through an algorithm: pointers moving across an array, a queue growing during BFS, a DP table filling in cell by cell. On the course website a figure plays once when you scroll to it, then stops on the final step.

- **Predict, then step.** Pause on the first step, predict the next state, then press step forward. If your prediction was wrong, step back and read the caption again.
- **Track the invariant.** Each figure is followed by a sentence that says what to notice. That is usually the invariant that makes the algorithm correct, such as "everything left of `lo` is too small".
- **Redo it on paper.** After the figure, trace the same algorithm on a small input of your own. An interviewer will ask you to do exactly this.
- **Nothing is hidden in the animation.** Every step is also explained in the text, so you can skip the figures or read them with a screen reader. With reduced motion turned on in your system settings, the figures do not autoplay.

In the source files these figures are fenced `anim` blocks; [the animations standard](../../shared/standards/animations.md) defines the format.

### Case studies

Case studies follow the order of a design interview: problem, requirements, estimates, API, data model, high-level design, deep dives, bottlenecks, trade-offs, evolution at 10× and 100×, and a timed 45-minute walkthrough. Before reading one, spend 30 minutes sketching your own design from the problem statement alone. Then compare: the differences teach more than the reading.

### Labs

Labs are short Python programs that use only the standard library and run in seconds. Each README lists exact commands with the real output they produce, then "break it" experiments that show a failure mode, then questions with solution notes.

```bash
cd courses/dsa/labs/04-sorting-race
ls
```

The lab README names the script and its flags. Predict the result before you run each command, change one flag at a time, and write down what moved.

### Projects

Projects are larger: 12 to 20 hours each. Each has a brief, requirements, milestones with time estimates, deliverables and a rubric table you can use to grade yourself or a peer. Every project asks for the same three kinds of evidence: correctness tests against a reference implementation, benchmarks that check each complexity claim with measurements, and code a reviewer can read. The four projects grow in scope: build the core structures, build a search engine, build a route planning service, then build a visualizer that animates algorithms from their real execution.

### Checkpoints

Take the checkpoint at the end of each module. Score the multiple-choice part, then spend 30–45 minutes on the design prompt and grade it against its rubric. If you miss several questions on one lesson, reread its mental model and worked example, and step through its animations again.

## Suggested interview-prep plan

The full course fits into eight weeks at about 6 to 8 hours a week. Each week, finish the lessons and quizzes first, then solve extra problems of the same pattern from any practice site you like. Aim for 15 to 25 problems a week, and write down the pattern you used for each one.

| Week | Lessons | Practice | Milestone |
|---|---|---|---|
| 1 | 1–5: method, Big-O, arrays, hashing, recursion | Lab 01; easy array and hash map problems | Checkpoint 1 |
| 2 | 6–10: two pointers, windows, prefix sums, binary search, sorting | Labs 02–04; one timed problem a day | Checkpoint 2 |
| 3 | 11–15: linked lists, stacks, queues, heaps, greedy | Lab 05; LRU cache case study | Checkpoint 3; start the collections library |
| 4 | 16–20: trees, BSTs, tries, range queries, union-find | Labs 06–07; autocomplete and leaderboard case studies | Checkpoint 4 |
| 5 | 21–25: graphs, topological sort, shortest paths, MST, backtracking | Labs 08–09; dependency resolver and route planner case studies | Checkpoint 5 |
| 6 | 26–28: dynamic programming | Lab 10; text diff case study; two DP problems a day | — |
| 7 | 29–30: bits, maths and interview strategy | Mixed problems from every module, timed at 30–45 minutes each | Checkpoint 6 |
| 8 | Review | Two mock interviews with a friend; redo every problem you missed | One project of your choice |

If you have only two or three weeks, keep lessons 1, 2, 4, 6, 7, 9, 11, 12, 14, 16, 21, 23, 26, 27 and 30. Do every quiz, skip the projects, and spend the saved time on timed problems and mock interviews.

In every practice session, use the method from [Lesson 1](lessons/01-how-to-solve-problems/index.md): restate the problem, work two examples by hand, state the brute force and its cost, find the pattern, code it, then test it with an edge case before you say you are done. [Lesson 30](lessons/30-interview-strategy/index.md) covers what to do when you get stuck.

## Presenting the slides

Every lesson and case study has a `slides.md` deck written for recording or teaching live. Slides are separated by `---` lines. Each slide begins with a layout directive such as `<!-- layout: diagram -->`, and its speaker notes follow a `???` line at the end of the slide. Lesson decks have 15–19 slides and case-study decks 12–16, which fits a 10–20 minute video.

- **In the browser:** the course website renders each deck in a presenter view with the layouts applied and the notes shown to the presenter only. Open any lesson on https://stack-shade.github.io/courses/dsa/ and choose **Slides**; press `?` for the keyboard shortcuts.
- **Animated slides:** slides with `<!-- layout: anim -->` hold one animated figure. In the presenter, the right arrow key steps through the animation one step at a time before it moves to the next slide, so you can talk through each step. The notes describe every step.
- **As PowerPoint:** the site build generates a `.pptx` from each `slides.md`. Animated slides show their final frame as an image, and every step caption goes into the speaker notes. Generated files are build artifacts and are not committed.
- **Without tooling:** `slides.md` is plain Markdown. You can present from any Markdown viewer and read the notes from the `???` sections.

Tips for presenting: the notes are written as what you say, so read them aloud once before recording. On animated slides, pause on each step long enough for the audience to predict the next one. Quiz slides mark the right option with `(correct)`; pause before revealing it.

## Contributing and checking content

The file format is defined in [the content format](../../shared/standards/content-format.md), and the animated figures in [the animations standard](../../shared/standards/animations.md). `course.json` is the single source of truth for slugs, titles and order. Before submitting a change, run the validator from the repository root:

```bash
python3 scripts/validate-content.py --course dsa
```

It reports missing files as warnings and structural problems in existing files as errors, including `anim` blocks that break the format's rules.

Every Python snippet in a lesson should run as written on Python 3.10 or newer. When you change one, run it, and if you show its output, paste the real output.
