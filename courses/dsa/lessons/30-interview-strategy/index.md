---
title: "Interview strategy"
slug: "30-interview-strategy"
number: 30
module: "dynamic-programming"
summary: "Run a coding interview from clarification to testing, map a problem to a pattern from its constraints, and recover when stuck, with a full mock interview and a course-wide cheat sheet."
objectives:
  - "Run a coding interview from clarification to testing"
  - "Map a problem to a pattern quickly using constraints and signal words"
  - "Recover when stuck without going silent"
prerequisites: ["01-how-to-solve-problems", "26-dynamic-programming-fundamentals"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Introduction to Algorithms, 4th edition (Cormen, Leiserson, Rivest, Stein), MIT Press"
    url: "https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/"
  - title: "MIT OpenCourseWare 6.006 Introduction to Algorithms (Spring 2020)"
    url: "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/"
  - title: "Python wiki: TimeComplexity"
    url: "https://wiki.python.org/moin/TimeComplexity"
  - title: "Python docs: collections (Counter, defaultdict, deque)"
    url: "https://docs.python.org/3/library/collections.html"
---

## Why this matters

A typical coding interview gives you about 45 minutes. Take away 5 minutes of introductions and 5 for your questions at the end, and you have about 35 minutes for one problem, sometimes two.

Here is how those 35 minutes often go wrong. The candidate hears the problem, recognises something familiar, and starts typing within a minute. At minute 20 they discover the input can contain negative numbers, which breaks their sliding window. At minute 30 they have a half-rewritten function, no tests and a silent interviewer. They knew the material. They lost because they skipped steps that take two minutes each.

This lesson is about the process around the algorithm. It is the method from lesson 1 (understand, examples, brute force, optimise, code, test), compressed for a clock and an audience. You will see a complete mock interview, minute by minute, and a cheat sheet that maps problem signals to every pattern in this course.

The budget below is a suggestion, not a rule from any company. Adjust it to the problem, but have one, so you notice when you are behind.

| Phase | Minutes (of about 35) | Output |
|---|---|---|
| Clarify | 3 to 5 | Inputs, outputs, constraints, edge cases written down |
| Examples | 2 to 3 | One normal and one tricky example, solved by hand |
| Approach | 5 to 8 | Brute force with cost, then the better idea with cost, agreed with the interviewer |
| Code | 12 to 15 | Working code, narrated |
| Test | 5 | A trace of the example, edge cases, fixes |
| Follow-ups | the rest | Variants, trade-offs, scaling |

## Mental model

Treat the interview as a short pairing session where the interviewer is your teammate and the whiteboard (or shared editor) is the design doc. They cannot read your mind. Whatever you do not say did not happen.

```mermaid
flowchart LR
    C["Clarify"] --> E["Examples"]
    E --> B["Brute force + cost"]
    B --> O["Optimise + cost"]
    O --> G{"Interviewer agrees?"}
    G -->|no| O
    G -->|yes| K["Code, narrated"]
    K --> T["Trace and test"]
    T --> F["Follow-ups"]
```

Notice the checkpoint before coding. Getting agreement on the approach costs 30 seconds and protects the 15 minutes of coding that follow. Notice also that brute force comes before optimisation, every time. A correct slow answer is worth something; a fast wrong one is not, and the brute force becomes your test oracle later.

## Communicating while you think

Thinking aloud is a skill, not a personality trait. You can practise it with a few habits.

### Say the plan before the detail

Start each phase with one sentence: "Let me ask a few questions about the input first." "I'll start with a brute force so we have something correct." "I'm going to code the helper first, then the main loop." The interviewer can then follow, or redirect you early.

### Narrate decisions, not keystrokes

"I'm using a dictionary here because I need to look up earlier prefix sums in O(1)" is useful. "Now I type `for i in range`" is noise. Explain *why* each structure is there, and state invariants: "At the top of the loop, `seen` holds the counts of every prefix before index `i`."

### Treat hints as data

If the interviewer asks "What if the array were sorted?", they are not making small talk. Stop and think about it out loud. Hints are worth taking quickly; refusing a hint to look independent usually costs more than it gains.

### Write down what you learn

Keep a small comment block at the top of the editor: constraints, the examples, the chosen approach and its complexity. It keeps you honest when you are deep in code, and it shows the interviewer your reasoning even if they look away.

## Choosing a pattern under time pressure

Two clues identify most patterns within a minute: the **input size** and the **wording**.

### Let the constraints pick the complexity

A rough rule for Python: plan for about 10⁷ simple operations per second (illustrative; it varies with the operation and the machine). If a problem says n ≤ 10⁵, an O(n²) solution is 10¹⁰ steps, far too slow, so the interviewer expects O(n log n) or O(n).

| Input size n | Feasible complexity | Typical patterns |
|---|---|---|
| up to about 12 | O(n!) | Permutations, backtracking |
| up to about 20 | O(2ⁿ) or O(2ⁿ·n) | Subsets, bitmask DP |
| up to about 500 | O(n³) | Interval DP, Floyd–Warshall |
| up to about 5,000 | O(n²) | 2D DP, all pairs |
| up to about 10⁶ | O(n log n) or O(n) | Sorting, heaps, binary search, two pointers, hashing |
| beyond 10⁶, or values up to 10¹⁸ | O(log n) or O(1) | Binary search on the answer, maths, fast power |

### Let the wording pick the pattern

```mermaid
flowchart TD
    S["Read the ask"] --> Q1{"Count, min or max over choices?"}
    Q1 -->|yes| DP["DP, or greedy if provable"]
    Q1 -->|no| Q2{"Contiguous subarray or substring?"}
    Q2 -->|yes| W["Window, prefix sums, two pointers"]
    Q2 -->|no| Q3{"All combinations or arrangements?"}
    Q3 -->|yes| BT["Backtracking"]
    Q3 -->|no| Q4{"Connections or dependencies?"}
    Q4 -->|yes| GR["Graph: BFS, DFS, topo, union-find"]
    Q4 -->|no| H["Hash map, sort, heap or binary search"]
```

Notice the order of the questions: from the most specific signal to the most general. Use this as a first guess, then check it against the constraints and a small example.

### Pattern cheat sheet for the whole course

| Signal in the problem | Pattern | Lesson | Typical cost |
|---|---|---|---|
| "Find a pair or triple" in a sorted array | Two pointers | 6 | O(n) after sorting |
| "Longest or shortest contiguous run with a property" | Sliding window | 7 | O(n) |
| "Sum of a range", "subarrays summing to k" | Prefix sums plus hash map | 8 | O(n) |
| "Have I seen this before?", counting, grouping | Hash map or set | 4 | O(n) expected |
| Sorted input, or "minimum value that works" | Binary search, on the array or the answer | 9 | O(log n) per search |
| Order helps, or intervals | Sort first | 10, 15 | O(n log n) |
| "Next greater", "previous smaller" | Monotonic stack | 12 | O(n) |
| "Maximum of each window" | Monotonic deque | 13 | O(n) |
| "Top k", "k-th largest", "merge k sorted" | Heap | 14 | O(n log k) |
| "Merge overlapping", scheduling | Sort plus greedy sweep | 15 | O(n log n) |
| Linked list cycle, middle node | Fast and slow pointers | 11 | O(n), O(1) space |
| Tree depth, path, subtree property | DFS recursion returning values | 16 | O(n) |
| "Level by level" in a tree | BFS with a queue | 16 | O(n) |
| Sorted order, range in a tree | BST in-order traversal | 17 | O(h) per operation |
| Prefix lookup, autocomplete | Trie | 18 | O(length) per word |
| Range query with point updates | Fenwick or segment tree | 19 | O(log n) per operation |
| "Are these connected?", merging groups | Union-find | 20 | Near O(1) amortised |
| Grid or graph, "fewest steps", unweighted | BFS | 21 | O(V + E) |
| "Order tasks with dependencies", cycle in directed graph | Topological sort | 22 | O(V + E) |
| Weighted shortest path, no negative edges | Dijkstra with a heap | 23 | O((V + E) log V) |
| "Connect everything at minimum cost" | Kruskal or Prim | 24 | O(E log E) |
| "All subsets, permutations, placements" | Backtracking with pruning | 25 | Exponential, pruned |
| "Number of ways", "minimum cost", overlapping choices | Dynamic programming | 26 | States × work per state |
| Two strings, "longest common", "edit" | 2D prefix DP | 27 | O(m·n) |
| Grid paths, knapsack, "best split of a range" | Grid, knapsack or interval DP | 28 | O(R·C), O(n·W), O(n³) |
| "Appears once", flags, n ≤ 20 subsets | Bits and masks | 29 | O(n) or O(2ⁿ) |
| "Modulo 10⁹ + 7", primes, gcd | Modular arithmetic, sieve, Euclid | 29 | O(log b), O(n log log n) |

When two rows match, the constraints decide. "Subarrays summing to k" with only positive numbers allows a sliding window in O(1) extra space; with negatives it needs prefix sums and a hash map.

## Testing and getting unstuck

### Test like a reviewer

When the code is written, do not say "I think it works". Run it, in your head or for real:

1. **Trace the given example**, line by line, with the variable values written down.
2. **Run edge cases:** empty input, one element, all equal, negatives, zeros, the largest size.
3. **Compare with the brute force** on small inputs if you can execute code. A mismatch finds bugs that reasoning misses.
4. **Restate the complexity** of the code you actually wrote, which may differ from the plan.

### When you are stuck

Silence is the most expensive state in an interview. Have a routine for it.

```mermaid
flowchart TD
    S["Stuck"] --> A["Say so, and restate the problem"]
    A --> B["Solve a tiny example by hand"]
    B --> C{"See a repeated step?"}
    C -->|yes| D["Name the waste: rescans, recomputation"]
    C -->|no| E["Change one constraint: sorted, small n, positives only"]
    D --> F["Pick the structure that removes it"]
    E --> F
    F --> G["Fall back to brute force if time is short"]
```

Notice the last box. If you are 25 minutes in without a better idea, code the brute force well and test it. A clean, correct O(n²) solution with good tests and a clear explanation of what you would try next is a far better outcome than nothing.

## Worked example

Here is a full mock interview. The problem, in the interviewer's words:

> A shop records its net cash change for each day as a list of integers, which may be negative. Given the list and a target `k`, count how many runs of consecutive days have a total change of exactly `k`.

**Minutes 0 to 4: clarify.** The candidate asks and writes down:

- Can values be negative or zero? *Yes, both.*
- Does a single day count as a run? *Yes.*
- How long can the list be? *Up to 100,000 days.*
- Empty list? *Return 0.*
- Is the answer guaranteed to fit in an int? *Yes, and Python ints do not overflow anyway.*

The negatives matter: a sliding window relies on sums growing when the window grows, which fails with negative values. The size matters: n = 100,000 rules out O(n²), about 5 × 10⁹ pair sums.

**Minutes 4 to 7: examples.** The interviewer gives `[-2, 2, 2, 3, -2, 2]` with `k = 3`. The candidate finds the runs by hand: days 3 to 3 (`3`), days 2 to 4 (`2, 3, -2`), days 3 to 5 (`3, -2, 2`) and days 0 to 4 (`-2, 2, 2, 3, -2`). Answer: 4. The last one is easy to miss, and finding it shows why every start must be considered.

**Minutes 7 to 14: approach.** The candidate states a brute force first: try every start `i` and extend the end `j`, keeping a running sum. O(n²) time, O(1) space. Correct, but too slow for 100,000.

Then the improvement. With prefix sums `P[j]` (the total of the first `j` days), the run from day `i` to day `j - 1` sums to `P[j] − P[i]`. We want `P[j] − P[i] = k`, that is `P[i] = P[j] − k`. So, walking left to right, keep a dictionary counting how many times each prefix sum has appeared, and at each step add the count of `prefix − k`. Seed it with `{0: 1}` for the empty prefix, so runs starting at day 0 count. O(n) time, O(n) space. The interviewer agrees.

Here is the whole conversation as a timeline.

```anim
{
  "type": "sequence",
  "title": "The shape of a 45-minute coding interview",
  "participants": ["Interviewer", "Candidate"],
  "messages": [
    {"from": "Interviewer", "to": "Candidate", "label": "the problem statement", "caption": "The interviewer reads the problem: count stretches of days that sum to k."},
    {"from": "Candidate", "to": "Interviewer", "label": "can values be negative?", "caption": "The candidate asks about negatives, empties and size before writing anything."},
    {"from": "Interviewer", "to": "Candidate", "label": "yes; n up to 100,000", "caption": "Negatives rule out a sliding window. n = 100,000 rules out O(n^2)."},
    {"from": "Candidate", "to": "Interviewer", "label": "example: answer 4", "caption": "The candidate works the given example by hand and agrees the answer is 4."},
    {"from": "Candidate", "to": "Interviewer", "label": "brute force O(n^2)", "caption": "The candidate states a correct brute force and its cost first."},
    {"from": "Candidate", "to": "Interviewer", "label": "prefix sums + hash map", "caption": "Then the optimisation: count earlier prefixes equal to prefix minus k."},
    {"from": "Interviewer", "to": "Candidate", "label": "go ahead and code it", "caption": "The interviewer agrees with the plan before any code is written."},
    {"from": "Candidate", "to": "Candidate", "label": "write and narrate code", "caption": "The candidate codes while saying what each line is for."},
    {"from": "Candidate", "to": "Interviewer", "label": "trace + edge cases", "caption": "The candidate traces the example and runs edge cases aloud."},
    {"from": "Interviewer", "to": "Candidate", "label": "what if only positives?", "caption": "A follow-up: with positives only, a sliding window uses O(1) space."}
  ]
}
```

Notice that no code is written until message 8. Everything before it is cheap, and everything after it depends on it.

**Minutes 14 to 26: code, narrated.**

```python
def count_runs(changes: list[int], k: int) -> int:
    seen = {0: 1}          # prefix sum -> how many times it has appeared
    prefix = count = 0
    for x in changes:
        prefix += x
        count += seen.get(prefix - k, 0)   # runs ending here with sum k
        seen[prefix] = seen.get(prefix, 0) + 1
    return count

assert count_runs([-2, 2, 2, 3, -2, 2], 3) == 4
```

While typing, the candidate says why the order of the two lines inside the loop matters: look up *before* inserting the current prefix, otherwise with `k = 0` the current prefix would match itself and count an empty run.

**Minutes 26 to 31: trace and test.** The candidate traces the example out loud, one day per step.

```anim
{
  "type": "array",
  "title": "Counting subarrays that sum to 3",
  "frames": [
    {"values": [-2, 2, 2, 3, -2, 2], "caption": "Target k = 3. seen = {0: 1} so a prefix equal to k counts."},
    {"values": [-2, 2, 2, 3, -2, 2], "pointers": {"i": 0}, "highlight": [0], "done": [], "caption": "prefix = -2. Need -5 seen 0 times; count = 0."},
    {"values": [-2, 2, 2, 3, -2, 2], "pointers": {"i": 1}, "highlight": [1], "done": [0], "caption": "prefix = 0. Need -3 seen 0 times; count = 0."},
    {"values": [-2, 2, 2, 3, -2, 2], "pointers": {"i": 2}, "highlight": [2], "done": [0, 1], "caption": "prefix = 2. Need -1 seen 0 times; count = 0."},
    {"values": [-2, 2, 2, 3, -2, 2], "pointers": {"i": 3}, "highlight": [3], "done": [0, 1, 2], "caption": "prefix = 5. Need 2 seen 1 time; count = 1."},
    {"values": [-2, 2, 2, 3, -2, 2], "pointers": {"i": 4}, "highlight": [4], "done": [0, 1, 2, 3], "caption": "prefix = 3. Need 0 seen 2 times; count = 3."},
    {"values": [-2, 2, 2, 3, -2, 2], "pointers": {"i": 5}, "highlight": [5], "done": [0, 1, 2, 3, 4], "caption": "prefix = 5. Need 2 seen 1 time; count = 4."},
    {"values": [-2, 2, 2, 3, -2, 2], "done": [0, 1, 2, 3, 4, 5], "caption": "One pass: 4 subarrays sum to 3. Brute force agrees."}
  ]
}
```

Notice day 4: the prefix is 3, and `3 − 3 = 0` has been seen twice (the seed and day 1), so two runs end there at once. That is where the easy-to-miss run starting at day 0 is counted.

Then edge cases, compared against the brute force:

```python
import random

def count_runs(changes: list[int], k: int) -> int:
    seen = {0: 1}
    prefix = count = 0
    for x in changes:
        prefix += x
        count += seen.get(prefix - k, 0)
        seen[prefix] = seen.get(prefix, 0) + 1
    return count

def brute(changes: list[int], k: int) -> int:
    n, total = len(changes), 0
    for i in range(n):
        s = 0
        for j in range(i, n):
            s += changes[j]
            total += s == k
    return total

cases = [([-2, 2, 2, 3, -2, 2], 3), ([], 3), ([3], 3), ([0, 0, 0], 0),
         ([1, -1, 1, -1], 0), ([1, 2], 7)]
for nums, k in cases:
    assert count_runs(nums, k) == brute(nums, k), (nums, k)
for _ in range(500):
    nums = [random.randint(-3, 3) for _ in range(random.randint(0, 12))]
    k = random.randint(-4, 4)
    assert count_runs(nums, k) == brute(nums, k)
print([count_runs(n, k) for n, k in cases])   # [4, 0, 1, 6, 4, 0]
```

```anim
{
  "type": "table",
  "title": "Testing against the brute force",
  "columns": ["case", "nums", "k", "brute", "fast"],
  "frames": [
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4]], "highlight": [[0, 4]], "caption": "Given: brute force says 4, fast version says 4."},
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4], ["empty", "(none)", 3, 0, 0]], "highlight": [[1, 4]], "caption": "Empty: brute force says 0, fast version says 0."},
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4], ["empty", "(none)", 3, 0, 0], ["one hit", "3", 3, 1, 1]], "highlight": [[2, 4]], "caption": "One hit: brute force says 1, fast version says 1."},
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4], ["empty", "(none)", 3, 0, 0], ["one hit", "3", 3, 1, 1], ["zeros", "0 0 0", 0, 6, 6]], "highlight": [[3, 4]], "caption": "Zeros: every one of the 6 subarrays sums to 0. Both say 6."},
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4], ["empty", "(none)", 3, 0, 0], ["one hit", "3", 3, 1, 1], ["zeros", "0 0 0", 0, 6, 6], ["negatives", "1 -1 1 -1", 0, 4, 4]], "highlight": [[4, 4]], "caption": "Negatives: brute force says 4, fast version says 4."},
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4], ["empty", "(none)", 3, 0, 0], ["one hit", "3", 3, 1, 1], ["zeros", "0 0 0", 0, 6, 6], ["negatives", "1 -1 1 -1", 0, 4, 4], ["no hit", "1 2", 7, 0, 0]], "highlight": [[5, 4]], "caption": "No hit: brute force says 0, fast version says 0."},
    {"rows": [["given", "-2 2 2 3 -2 2", 3, 4, 4], ["empty", "(none)", 3, 0, 0], ["one hit", "3", 3, 1, 1], ["zeros", "0 0 0", 0, 6, 6], ["negatives", "1 -1 1 -1", 0, 4, 4], ["no hit", "1 2", 7, 0, 0]], "highlightRows": [0, 1, 2, 3, 4, 5], "caption": "All six cases agree. Only now say the solution is done."}
  ]
}
```

Notice the zeros case: `[0, 0, 0]` with `k = 0` has 6 runs (3 of length 1, 2 of length 2, 1 of length 3). It is the case most likely to break the order of lookup and insert, and it passes.

**Minutes 31 to 35: complexity and follow-ups.** One pass, O(1) expected per dictionary operation: O(n) time. The dictionary holds up to n + 1 prefix sums: O(n) space. The interviewer asks two follow-ups:

- *"What if all values are positive?"* Then window sums grow monotonically, so a sliding window finds all runs in O(n) time and O(1) space.
- *"What if the list arrives as a stream?"* The same code works one value at a time, because it never looks back; memory is the dictionary of prefix sums seen so far.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Brute force first | Correct baseline and a test oracle | 2 to 4 minutes | Almost always, at least spoken aloud |
| Jump straight to the optimal idea | Saves time when you are sure | No fallback if the idea is wrong | You have solved this exact pattern many times |
| Top-down DP with a cache | Fast to write from a recurrence | Recursion depth, harder to shrink | Time is short and n is moderate |
| Bottom-up DP | No recursion, easy space optimisation | Fill order to get right | You have time, or n is large |
| Code the brute force when stuck | Guarantees a working answer | Lower ceiling | 25 minutes in without a better idea |

Failure modes:

- **Solving the wrong problem.** Skipping clarification leads to elegant code for a different question. Restate the problem in your own words and confirm.
- **Going silent.** The interviewer cannot credit reasoning they never heard. Narrate, especially when stuck.
- **Untested "done".** Saying "this should work" invites the interviewer to find the bug for you. Trace and test before you say you are finished.

## Common mistakes

- **Coding in the first two minutes:** you miss constraints like negatives or duplicates. Ask about input range, size, empties and duplicates first.
- **Not stating complexity:** the interviewer has to ask, and you look unsure. Give time and space for the brute force and for the final solution, unprompted.
- **Rejecting hints:** a hint is information about the expected path. Engage with it out loud, even if you then explain why you prefer another approach.
- **Testing only the happy path:** bugs live in empty inputs, single elements, zeros and duplicates. Pick edge cases from the clarification notes.
- **Over-engineering:** classes, generics and logging cost minutes and hide the algorithm. Write one clear function plus small helpers.
- **Memorising solutions instead of signals:** a twist in wording defeats a memorised answer. Learn the signal-to-pattern table and the reasons behind it.

## In an interview

This lesson *is* the interview, so the follow-ups here are the meta-questions candidates ask most.

A strong performance shows four things: you understood the problem (clarifying questions), you can find an efficient approach (brute force, then a named pattern with its cost), you can write clean working code (narrated), and you check your own work (trace, edge cases, complexity).

Likely follow-ups:

- **"What if I do not recognise the pattern?"** Use the constraints table to pick a target complexity, solve a tiny example by hand, and look for repeated work. That usually points to a known structure.
- **"Should I use built-ins like `sorted`, `heapq` and `Counter`?"** Yes, and say their costs (O(n log n), O(log n) per push, O(n)). Offer to implement one if asked.
- **"What if I find a bug while testing?"** Good: say what the trace showed, fix it, and re-run the case. Finding your own bug is a positive signal.

## Practice

1. For each problem, name the pattern and the target complexity: (a) the k most frequent error codes in a log of 10⁶ lines; (b) the fewest moves for a knight between two squares on a 100 × 100 board; (c) whether 18 tasks can be split into two groups of equal total time.

> [!TIP]
> **Answer:** (a) Hash map count, then a heap of size k: O(n + m log k) for m distinct codes. (b) BFS on the board as an unweighted graph: O(V + E) with V = 10,000 squares and 8 moves each. (c) Subset sum: a 1D boolean knapsack over half the total, O(n·T); with n = 18 a bitmask over 2¹⁸ = 262,144 subsets also works.

2. You are 20 minutes into a 35-minute problem with only a brute force idea, O(n²), and the constraint is n ≤ 10⁵. What do you do?

> [!TIP]
> **Answer:** Say where you are, then spend at most 3 to 5 more minutes looking for waste: what does the inner loop recompute? Ask whether sorting, a hash map or a prefix sum helps. If nothing comes, code the brute force cleanly, test it, state its cost honestly, and describe what you would explore next. A correct, tested answer beats an unfinished one.

3. Write the clarifying questions you would ask for: "Given a list of meeting times, find the minimum number of rooms needed."

> [!TIP]
> **Answer:** Are times integers or timestamps? Are intervals half-open, so a meeting ending at 10 and one starting at 10 can share a room? Can the list be empty or unsorted? How many meetings, roughly? Can a meeting have zero length? The half-open question decides whether you sort ends before starts when times are equal.

## Recap

- Budget the 35 working minutes: clarify, examples, approach, code, test, follow-ups.
- Get agreement on the approach before coding; it protects the most expensive phase.
- Say the plan, narrate decisions and invariants, and treat hints as data.
- Let the input size choose the target complexity, and the wording choose the pattern.
- Always state a brute force with its cost; it is your fallback and your test oracle.
- Test by tracing the example, then edge cases, then comparing with the brute force.
- When stuck, say so, shrink the example, change one constraint, and fall back to a clean brute force if needed.

## Further reading

- [Introduction to Algorithms (CLRS)](https://mitpress.mit.edu/9780262046305/introduction-to-algorithms/): the reference for every pattern in the cheat sheet, with proofs of why each one works.
- [MIT OCW 6.006, Spring 2020](https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-spring-2020/): problem sets that practise choosing an algorithm from constraints.
- [Python wiki: TimeComplexity](https://wiki.python.org/moin/TimeComplexity): the costs of list, dict, set and deque operations you will quote in interviews.
- [Python docs: collections](https://docs.python.org/3/library/collections.html): `Counter`, `defaultdict` and `deque`, the built-ins that shorten interview code.
