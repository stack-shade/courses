---
title: "Interview strategy"
subtitle: "Module 6: Dynamic programming and beyond"
---

<!-- layout: title -->
# Interview strategy
From clarification to testing, with a full mock interview.

???
This last lesson is about the process around the algorithm. We will budget the time, choose a pattern from the constraints, run a complete mock interview, and practise getting unstuck.

---

<!-- layout: numbers -->
# The clock you actually have
- **45 minutes** on the calendar
- **About 35** for the problem itself
- **3 to 5** to clarify, **5 to 8** to agree an approach
- **12 to 15** to code, **5** to test

???
After introductions and your own questions, about thirty-five minutes remain. This split is a suggestion, not a rule from any company. Having a budget at all is what lets you notice when you are behind.

---

<!-- layout: diagram -->
# The loop
```mermaid
flowchart LR
    C["Clarify"] --> E["Examples"]
    E --> B["Brute force"]
    B --> O["Optimise"]
    O --> G{"Agreed?"}
    G -->|yes| K["Code"]
    K --> T["Test"]
```
Get agreement before the most expensive phase.

???
This is the method from lesson one, compressed for a clock. The checkpoint before coding takes thirty seconds and protects fifteen minutes of typing. Brute force always comes first, because it is your fallback and your test oracle.

---

<!-- layout: bullets -->
# Communicating while you think
- Say the plan before the detail
- Narrate **decisions and invariants**, not keystrokes
- Treat every hint as data
- Keep notes: constraints, examples, approach, cost

???
The interviewer cannot credit reasoning they never heard. One sentence at the start of each phase keeps them with you. When they ask what if the array were sorted, that is a hint, so think about it out loud.

---

<!-- layout: numbers -->
# Constraints pick the complexity
- **n ≤ 20:** O(2ⁿ), subsets or bitmask DP
- **n ≤ 5,000:** O(n²), 2D DP
- **n ≤ 10⁶:** O(n log n) or O(n)
- **About 10⁷** simple Python steps per second (illustrative)

???
Multiply out the complexity with the given n and compare with roughly ten million simple steps per second in Python. If n is a hundred thousand, n squared is ten billion, so the interviewer expects n log n or better. The constraint is a hint about the intended pattern.

---

<!-- layout: diagram -->
# Wording picks the pattern
```mermaid
flowchart TD
    S["Read the ask"] --> Q1{"Count or optimise over choices?"}
    Q1 -->|yes| DP["DP or greedy"]
    Q1 -->|no| Q2{"Contiguous run?"}
    Q2 -->|yes| W["Window or prefix sums"]
    Q2 -->|no| Q3{"Connections?"}
    Q3 -->|yes| G["Graph search"]
    Q3 -->|no| H["Hash, sort, heap"]
```

???
Ask the most specific question first. Counting or optimising over choices suggests dynamic programming. A contiguous run suggests a window or prefix sums. Connections suggest a graph. Otherwise, a hash map, sorting or a heap usually does it.

---

<!-- layout: bullets -->
# Cheat sheet highlights
- "Subarrays summing to k" → **prefix sums + hash map**
- "Next greater" → **monotonic stack**
- "Top k" → **heap**, O(n log k)
- "Fewest steps", unweighted → **BFS**
- "Number of ways", "minimum cost" → **DP**

???
The article has the full table, one row per pattern in the course. When two rows match, the constraints decide. For example, sums to k with only positive numbers allows a sliding window, but negatives need prefix sums.

---

<!-- layout: section -->
# A full mock interview
Count runs of days with net change exactly k.

???
Now we run one interview end to end. The input is a list of daily cash changes, which may be negative, and a target k.

---

<!-- layout: anim -->
# The shape of the conversation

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

No code before the approach is agreed.

???
The candidate clarifies, and learns that negatives are allowed and n is a hundred thousand. They work the example, state a brute force with its cost, then the prefix-sum idea. Only after the interviewer agrees does the code start, and it ends with a trace, edge cases and a follow-up.

---

<!-- layout: code -->
# The solution
```python
def count_runs(changes: list[int], k: int) -> int:
    seen = {0: 1}          # prefix sum -> times seen
    prefix = count = 0
    for x in changes:
        prefix += x
        count += seen.get(prefix - k, 0)
        seen[prefix] = seen.get(prefix, 0) + 1
    return count

assert count_runs([-2, 2, 2, 3, -2, 2], 3) == 4
```

???
A run from i to j sums to k exactly when an earlier prefix equals the current prefix minus k. So we count earlier prefixes in a dictionary. The seed of zero handles runs that start on day zero. Look up before inserting, or k equal to zero counts empty runs.

---

<!-- layout: anim -->
# Tracing the example aloud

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

Day 4 finds two runs at once.

???
The prefix sums are minus two, zero, two, five, three and five. At day three, five minus three is two, seen once. At day four, three minus three is zero, seen twice, so two runs end there. The total is four.

---

<!-- layout: anim -->
# Testing against the brute force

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

Edge cases come from the clarification notes.

???
Each row runs the fast version and the brute force on the same input. Empty input, a single hit, all zeros, alternating signs and no hit all agree. The zeros case is the one that would expose a lookup-after-insert bug.

---

<!-- layout: compare -->
# Follow-ups and their answers
## Only positive values?
- Window sums only grow
- Sliding window works
- O(n) time, **O(1)** space
## Values arrive as a stream?
- Same code, one value at a time
- Never looks back
- Memory: prefixes seen so far

???
Follow-ups test whether you understand why your solution works. With positives only, the sliding window becomes valid and saves the dictionary. For a stream, the prefix-sum loop already processes one value at a time.

---

<!-- layout: diagram -->
# When you are stuck
```mermaid
flowchart TD
    S["Stuck"] --> A["Say so, restate"]
    A --> B["Tiny example by hand"]
    B --> C["Name the repeated work"]
    C --> D["Change one constraint"]
    D --> E["Fallback: clean brute force"]
```

???
Silence is the most expensive state. Say you are stuck, restate the problem, and solve a tiny example by hand. Look for repeated work, or relax one constraint to find a foothold. If time runs low, code and test the brute force well.

---

<!-- layout: quiz -->
# Values can be negative and n ≤ 100,000. Which approach fits "count subarrays summing to k"?
- Sliding window, O(n)
- Prefix sums with a hash map, O(n) (correct)
- All pairs, O(n²)
- Sort, then two pointers

???
Negatives break the sliding window, because a longer window can have a smaller sum. All pairs is about five billion sums. Sorting destroys contiguity. Prefix sums with a dictionary is linear and handles negatives.

---

<!-- layout: statement -->
# A correct, tested brute force beats an unfinished clever idea.
State its cost, test it, and say what you would try next.

???
If you are twenty-five minutes in without the better idea, switch to the fallback. Interviewers grade the whole performance: understanding, approach, code and testing. A clean working answer with honest analysis scores on all four.

---

<!-- layout: recap -->
# Recap
- Budget the time and get agreement before coding
- Constraints pick the complexity; wording picks the pattern
- Brute force first: fallback and test oracle
- Trace, test edge cases, compare with brute force
- When stuck, talk, shrink the example, relax a constraint

???
That completes the course. You now have the patterns, the animations of how each one moves, and a process for using them under pressure. Keep practising with a timer, out loud, and test every solution before you call it done.
