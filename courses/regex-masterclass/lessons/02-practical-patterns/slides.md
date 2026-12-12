<!-- layout: title -->
# Boundaries, Lookarounds, and Practical Patterns
## Find the right text—and make each rule testable
Regex Masterclass · Module 2

???
We’ll use boundaries and lookarounds to express what a match must be next to or accompanied by. We’ll also compare greedy and lazy matching, then build a practical pattern in small steps.

---

<!-- layout: statement -->
# The practical challenge
- Select `path` only from successful request records.
- Fields may appear in either order:
  - `path=/docs/start status=200`
  - `status=200 path=/health`
- Avoid matching failed requests or partial field names.

???
A pattern that just finds `path=` also returns paths from failed requests. Requiring the status to follow the path would miss records where the fields are reversed.

---

<!-- layout: statement -->
# A useful mental model
- **Consuming tokens** match characters, such as `path` or `\S+`.
- **Assertions** check a position without consuming characters.

```mermaid
flowchart LR
    A[Input text] --> B{Assertion holds?}
    B -->|yes| C[Consume matching characters]
    B -->|no| D[Try another position or fail]
    C --> E[Return match or capture]


```
???
A regex engine checks conditions at positions in the input. Assertions can verify context, while consuming parts of the pattern match the text you want to return.

---

<!-- layout: statement -->
# Boundaries: choose the one your data needs
- `\b` asserts a transition between `\w` and `\W`, or a word character at a string edge.
- In Python, `\w` includes Unicode alphanumerics and `_`.
- `\bcat\b` matches `cat`, but not `cat_2`.
- For fields separated by whitespace, use `(?:^|\s)path=`.

???
A word boundary is not a universal field separator. For example, a hyphen is a non-word character, so `\bpath` can match the `path` suffix in `not-path`.

---

<!-- layout: statement -->
# Lookarounds assert without consuming
| Form | Condition at the current position |
| --- | --- |
| `(?=...)` | Following text must match |
| `(?!...)` | Following text must not match |
| `(?<=...)` | Preceding text must match |
| `(?<!...)` | Preceding text must not match |

- `(?=.*status=200)` checks for later text without consuming it.
- `^(?!#)` rejects a line that starts with `#`.

???
A lookahead can check for a status field while leaving the position available for matching the path. Keep the assertion’s scope clear: an unrestricted `.*` can inspect farther than intended unless the input is limited, for example, to one line.

---

<!-- layout: statement -->
# Greedy and lazy matching
```python
import re

text = "a <tag>one</tag> b <tag>two</tag>"
print(re.findall(r"<tag>(.*)</tag>", text))
print(re.findall(r"<tag>(.*?)</tag>", text))


- Greedy `.*` tries to consume as much as possible.
- Lazy `.*?` tries to consume as little as possible while allowing the rest to match.
- Output: `['one</tag> b <tag>two']` then `['one', 'two']`.

```
???
Greedy and lazy quantifiers differ in which match lengths they try first. The whole pattern still determines what can match, so laziness does not replace a clear delimiter or a tested input assumption.

---

<!-- layout: statement -->
# Build and debug one step at a time
1. Match the literal key: `path=`.
2. Capture a whitespace-free value: `path=(\S+)`.
3. Add the appropriate field boundary.
4. Add one assertion for the success condition.
5. Test positive, negative, reversed-order, and edge cases.

???
Start with the smallest condition you can test, then add one feature at a time. If a result is wrong, simplify the pattern to find whether the issue is an assertion, a consuming token, or a boundary.

---

<!-- layout: statement -->
# Worked pattern: success status, either field order
regex
^(?=.*(?:^|\s)status=200(?:\s|$)).*?(?:^|\s)path=(\S+)


- `^` starts at the record’s beginning; the lookahead checks for a complete `status=200` field.
- `.*?` advances to the path field.
- `(?:^|\s)path=` requires a field boundary; `([\S]+)` would capture its value.

**Assumptions:** one record per line, whitespace-separated fields, no spaces in values, and at most one path field.

???
The lookahead makes the success condition independent of whether the status appears before or after the path. The capture returns the path value, while the boundary prevents a key such as `not-path` from counting as the path field.

---

<!-- layout: statement -->
# Run it on one record per line
```python
import re

lines = [
    "INFO user=mina path=/docs/start status=200",
    "WARN user=lee path=/admin status=403",
    "INFO user=jo status=200 path=/health",
]
pattern = re.compile(
    r"^(?=.*(?:^|\s)status=200(?:\s|$)).*?(?:^|\s)path=(\S+)"
)

for line in lines:
    match = pattern.search(line)
    if match:
        print(match.group(1))


Output: `/docs/start` and `/health`.

```
???
Because the program searches each record separately, the anchors apply to that record. The failed request has no match, while both successful requests are selected even though their fields are ordered differently.

---

<!-- layout: statement -->
# Trade-offs and common mistakes
- Use ordinary parsing when it makes structured fields clearer to handle.
- `\S+` stops at whitespace; values containing spaces need a different rule.
- In Python `re`, lookbehinds must have fixed length.
- Regex syntax and behavior vary across engines; verify patterns in the target tool.
- Capturing a value does not validate its meaning.

???
Lookarounds can express order-independent conditions, but dense patterns can be harder to maintain than straightforward parsing code. Test realistic edge cases and treat syntax matching and domain validation as separate tasks.

---

<!-- layout: recap -->
# Recap and practise
- Boundaries describe positions; lookarounds assert without consuming.
- Greedy quantifiers try more; lazy quantifiers try less.
- Build incrementally, test both accepted and rejected inputs, and state assumptions.

**Practise:** test reversed field order, `status=2000`, `not-path=/admin`, missing paths, duplicate paths, and an empty tag.

???
Write down the expected result for each test so you can tell a pattern bug from an unclear requirement. If your assumptions do not match the actual data, revise the pattern or use a parser that expresses the rule more clearly.
