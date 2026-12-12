<!-- layout: title -->
# Pattern Basics
## Read and build regular expressions

Regexes describe text rules. Build them from allowed characters, repetition, position, and the parts you want to keep.

???
This lesson is about reading and building practical regular expressions, not memorizing a syntax catalog. We will work from a clear rule, then test the pattern against both valid and invalid inputs.

---

<!-- layout: statement -->
# A pattern is only part of the decision

```mermaid
flowchart LR
    A[Input text] --> B[Pattern rules]
    B --> C[Engine checks possible matches]
    C --> D{Chosen operation}
    D -->|search| E[A matching part may be enough]
    D -->|fullmatch| F[The entire input must match]


Searching for `[A-Z]{3}-[0-9]{4}` can find `TASK-2048` inside `note: TASK-2048`. In Python, `fullmatch` requires the complete input to fit.

???
The regex describes what text can match, while the matching operation determines whether a substring is enough. That distinction is essential when you validate an entire identifier. The examples in this lesson use Python's `re` module unless noted.
```

---

<!-- layout: statement -->
# Characters, classes, and positions

- `cat` matches those literal characters in sequence; escape special characters such as `.` to match them literally.
- `[abc]` matches one listed character; `[A-Z]` matches one ASCII uppercase letter.
- `[0-9]` matches one ASCII digit; `[^0-9]` matches one character that is not an ASCII digit.
- `^` and `$` describe positions; in Python, `re.fullmatch` is often clearer for strict whole-input validation.
- Python `\d` includes Unicode decimal digits by default, so use `[0-9]` when the rule specifically requires ASCII digits.

???
A character class describes one character, not a whole sequence. A caret at the start of a class negates it, while anchors describe positions in the input. Check the regex flavor and options because shorthand classes and anchor behavior can vary.

---

<!-- layout: statement -->
# Quantifiers repeat the item before them

| Pattern | What it describes |
|---|---|
| `colou?r` | `color` or `colour` |
| `ab*` | `a`, followed by zero or more `b` characters |
| `ab+` | `a`, followed by one or more `b` characters |
| `[0-9]{4}` | Exactly four digits |
| `a{2,4}` | Two through four `a` characters |

`ab+` repeats only `b`; `(ab)+` repeats the pair. Greedy quantifiers try to consume as much as possible while still allowing the rest of the pattern to match; lazy forms such as `.*?` try less first.

???
Quantifiers attach to the single character or group immediately before them. Add parentheses when the repeated unit is a sequence. Greedy and lazy forms express different matching preferences, but neither is automatically the right choice without considering the surrounding pattern.

---

<!-- layout: statement -->
# Group alternatives to show the intended rule

`^(cat|dog)s?$` describes `cat`, `cats`, `dog`, or `dogs` in a flavor where these anchors have the intended meaning.

`^cat|dog$` is different: it means a match can start with `cat` or end with `dog`.

???
The `|` operator expresses a choice, and parentheses determine how that choice combines with the rest of a pattern. Group alternatives when they share a suffix or boundary. This makes the intended structure easier to read and review.

---

<!-- layout: statement -->
# Groups, captures, and backreferences

- `([A-Z]{3})-([0-9]{4})` groups the two fields and captures them from left to right.
- In Python, `(?P<kind>...)` names a capture; retrieve it with `match.group('kind')`.
- Use `(?:cat|dog)` to group a choice without capturing its text.
- `\b(?P<word>[A-Za-z]+)\s+(?P=word)\b` finds two identical, case-sensitive ASCII words separated by whitespace, such as `go go`.

???
Captures save text so code can extract it or a later part of the pattern can refer to it. A backreference requires the same text as an earlier capture, so `go Go` does not match the example by default. Prefer non-capturing groups when you need structure but do not need to save the text.

---

<!-- layout: statement -->
# Worked example: validate an identifier

Rule: three uppercase ASCII letters, one hyphen, then four ASCII digits—with no extra input.

```python
import re

pattern = re.compile(r'(?P<kind>[A-Z]{3})-(?P<number>[0-9]{4})')

for text in ['TASK-2048', 'task-2048', 'note: TASK-2048', 'TASK-204']:
    match = pattern.fullmatch(text)
    print(text, '->', match.groupdict() if match else 'no match')


???
Read the pattern from left to right: the named `kind` capture, a literal hyphen, and the named `number` capture. The raw string keeps Python string escaping separate from regex syntax. `fullmatch` rejects lowercase text, incomplete numbers, and identifiers embedded in other text.
```

---

<!-- layout: statement -->
# Build and test incrementally

1. Write the rule in plain language: allowed characters, lengths, and case.
2. Build one piece at a time: `[A-Z]`, then `{3}`, then `-`, then `[0-9]{4}`.
3. Test examples that should match: `TASK-2048`, `BUG-0042`.
4. Test examples that should fail: `task-2048`, `TASK-204`, `TASK-20480`, and `note: TASK-2048`.
5. Say whether the job is searching for a substring or validating the full input.

???
A few successful examples are not enough to establish that a pattern follows the rule. Include negative cases that target each requirement, such as case, length, separator, and extra surrounding text. When the rule changes, update the written specification and tests along with the pattern.

---

<!-- layout: statement -->
# Trade-offs and common mistakes

- Use `fullmatch` for whole-input validation; `search` can accept a valid-looking piece inside invalid text.
- Do not assume `\d`, `\w`, `\s`, anchors, or named-group syntax behave identically across regex engines.
- Group the intended repeated or alternative unit: `ab+` is not `(ab)+`, and `^cat|dog$` is not `^(cat|dog)$`.
- Capture only text you need; use `(?:...)` for structural grouping without extraction.
- A regex may be the wrong tool for complex structure or semantic checks; consider a parser or ordinary validation code.
- Keep patterns simple and test long non-matching inputs when input size may be large.

???
Regexes are useful for compact text rules, but compactness is not the same as clarity. Engine behavior can differ, and some ambiguous patterns can take substantial time in backtracking engines. When the rules become complex, use a parser or domain-specific validation where that is clearer.

---

<!-- layout: recap -->
# Recap and practise

A regex combines literal characters, character classes, positions, quantifiers, alternatives, and groups. The matching operation decides whether a substring or the entire input must match.

Practise: write and test a country-code pattern, group alternatives for `draft` or `published` with an optional version suffix, find repeated words with a backreference, and adapt the identifier to allow two to four digits.

For each task, state the engine and whether you are searching or validating. Test valid and invalid examples, including boundaries and edge cases.

???
Start with the written requirement, then build the pattern in small, explainable pieces. Use tests to check both what should match and what should not, and consult the documentation for your regex engine. Choose a different tool when a regex no longer expresses the rule clearly.
