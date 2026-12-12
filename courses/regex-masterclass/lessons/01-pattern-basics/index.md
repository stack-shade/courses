---
title: "Pattern Basics: Read and Build Regular Expressions"
slug: "01-pattern-basics"
number: 1
module: "pattern-basics"
summary: "Learn how characters, character classes, anchors, quantifiers, alternation, groups, captures, and backreferences work together."
objectives:
  - "Read common regular-expression characters and character classes."
  - "Use anchors to control where a match can occur."
  - "Apply quantifiers and alternation to describe choices and repetition."
  - "Use groups and captures to organize a pattern and extract text."
  - "Build and test a pattern incrementally, including its edge cases."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "MDN Regular Expressions"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Regular_expressions"
  - title: "Python re Documentation"
    url: "https://docs.python.org/3/library/re.html"
  - title: "ECMAScript RegExp"
    url: "https://tc39.es/ecma262/#sec-regexp-regular-expression-objects"
---


## Why this matters

Suppose a small import script accepts task identifiers such as `TASK-2048`. A teammate sends `task-2048`, `TASK-204`, and `note: TASK-2048`. Which strings should the script accept? If the format is “three uppercase ASCII letters, a hyphen, then four digits,” you need a pattern that states those rules clearly—and a test that checks the whole identifier, not just a matching piece inside it.

Regular expressions (regexes) help search, extract, and validate text. They are useful for recurring jobs such as finding dates in logs, separating fields, or checking simple input formats. They are also easy to make too broad or too narrow. A pattern that happens to match a few examples may fail on ordinary edge cases.

The goal of this lesson is not to memorize a large syntax catalog. It is to build a pattern from small decisions: which characters are allowed, how many are expected, where a match may occur, and which parts you want to keep.

## Mental model

A regex is a small description of text. An engine compares that description with input according to the rules of a particular regex flavor. Python, JavaScript, Java, and command-line tools share much syntax, but not every feature or behavior. Examples here use Python’s `re` module unless noted.

Read a simple pattern from left to right. In `ABC-[0-9]{4}`, the letters and hyphen are literal characters, `[0-9]` describes one digit, and `{4}` says to repeat that class four times. An engine may try different possible matches when a pattern has choices or repetition. The pattern describes what can match; your code determines whether you search for a match, require a whole-string match, or extract groups.

```mermaid
flowchart LR
    A["Input text"] --> B["Pattern rules"]
    B --> C["Engine checks possible matches"]
    C --> D{"Does the chosen operation succeed?"}
    D -->|"search"| E["A matching part may be enough"]
    D -->|"full match"| F["The entire input must match"]
```

This distinction matters. Searching for `[A-Z]{3}-[0-9]{4}` inside `note: TASK-2048` succeeds. Requiring the entire input to match the same pattern does not. The pattern alone does not decide which operation you intended.

```json
{
  "frames": [
    {
      "caption": "Start with the complete input: TASK-2048",
      "highlight": "TASK-2048"
    },
    {
      "caption": "Check three uppercase letters and a hyphen",
      "highlight": "TASK-"
    },
    {
      "caption": "Check exactly four digits; then require the whole input",
      "highlight": "2048"
    }
  ]
}
```

## Characters, classes, and anchors

A literal character matches itself in ordinary regex syntax. So `cat` matches the sequence `cat`. Some characters have special meanings: `.`, `*`, `+`, `?`, `(`, `)`, `[`, `]`, `^`, `$`, and `|` are common examples. To match a special character literally, escape it when the regex flavor requires that, such as `\.` for a period in Python.

A character class in square brackets describes one character from a set:

| Pattern | Meaning in Python `re` | Example match |
|---|---|---|
| `[abc]` | One of `a`, `b`, or `c` | `b` |
| `[A-Z]` | One ASCII uppercase letter | `Q` |
| `[0-9]` | One ASCII digit | `7` |
| `[^0-9]` | One character other than an ASCII digit | `x` |

A hyphen can describe a range inside a class, as in `[A-Z]`. If you need a literal hyphen, put it at an edge of the class or escape it; outside a class, `-` is literal. A caret at the start of a class negates it: `[^0-9]` means “not a digit.” These rules are easy to misread, so test a class with both wanted and unwanted characters.

Shorthand classes can be convenient, but their definitions vary by flavor and options. In Python, `\d` matches Unicode decimal digits by default, while `[0-9]` spells out ASCII digits. For an ASCII-only identifier, `[0-9]` makes the rule visible. Similar care applies to `\w` and `\s`: do not assume they mean the same thing in every tool.

Anchors describe positions rather than characters. In Python, `^` refers to the start of a string by default, and `$` refers to its end or, in some circumstances, just before a final newline. With multiline mode, their behavior changes to apply at line boundaries. For strict validation in Python, `re.fullmatch` is often clearer than adding anchors. `\b` marks a boundary between a word character and a non-word character; it is not a general-purpose boundary between words in every language.

## Quantifiers and alternation

Quantifiers apply to the character or group immediately before them. The basic forms are:

| Quantifier | Meaning | Example |
|---|---|---|
| `?` | Zero or one | `colou?r` matches `color` or `colour` |
| `*` | Zero or more | `ab*` matches `a`, `ab`, or `abbb` |
| `+` | One or more | `ab+` matches `ab` or `abbb`, but not `a` |
| `{n}` | Exactly `n` | `[0-9]{4}` matches four digits |
| `{n,m}` | From `n` through `m` | `a{2,4}` matches two to four `a` characters |

For example, `ab+` means one `a` followed by one or more `b` characters; it does not repeat the whole `ab` pair. To repeat a sequence, group it: `(ab)+` matches `ab`, `abab`, and so on. When the number of repetitions matters, write it explicitly instead of relying on an unbounded quantifier.

Many engines use greedy quantifiers by default: they initially try to consume as much as they can while still allowing the rest of the pattern to match. A lazy form such as `.*?` tries to consume less first. Lazy does not mean “correct” or “safe”; it only changes the engine’s preference. The surrounding pattern still determines the final match.

```mermaid
flowchart LR
    A["Pattern: ab+"] --> B["Match a"]
    B --> C["Require one b"]
    C --> D["Try more b characters"]
    D --> E["Continue with the rest of the pattern"]
```

Alternation, written with `|`, expresses a choice. For example, `cat|dog` can match either string. Group alternatives when they share surrounding rules: `^(cat|dog)s?$` describes `cat`, `cats`, `dog`, or `dogs` in a flavor where these anchors have the intended meaning. Without grouping, `^cat|dog$` means “starts with `cat`” or “ends with `dog`,” which is a different rule. Parentheses affect how alternatives combine, so use them to show the intended structure.

## Groups, captures, and backreferences

Parentheses group parts of a pattern. In Python, a capturing group also saves the text it matched. For the task identifier, `([A-Z]{3})-([0-9]{4})` has two captures: the letter code and the number. Python numbers these groups from left to right, starting at 1. Naming groups makes extraction easier to read: `(?P<kind>...)` and `(?P<number>...)`.

A group is not always needed for extraction. Use a non-capturing group, `(?:...)`, when you need grouping for alternation or repetition but do not need to save its contents. For example, `(?:cat|dog)s?` groups the choice without creating a capture. This keeps later group references easier to follow.

A backreference asks for the same text a prior capture matched. In Python, `(?P=word)` refers to a named capture called `word`; `\1` refers to capture number 1. For example, `\b(?P<word>[A-Za-z]+)\s+(?P=word)\b` can find two identical, case-sensitive ASCII words separated by whitespace, such as `go go`. It does not treat `go Go` as identical unless you change the pattern’s case behavior.

```mermaid
flowchart LR
  A[Characters classes and anchors] --> B
  B[Quantifiers and alternation] --> C
  C[Groups captures and backreferences]
```

Backreferences are useful for repeated text, but they can make patterns harder to read and are not supported in every regex context. Prefer ordinary structure and captures when they solve the problem. Use a backreference when “match exactly what appeared earlier” is genuinely part of the rule.

```json
{
  "frames": [
    {
      "caption": "Capture the first word as word",
      "highlight": "go"
    },
    {
      "caption": "Move past one or more whitespace characters",
      "highlight": " "
    },
    {
      "caption": "The backreference requires the same captured text",
      "highlight": "go"
    }
  ]
}
```

## Worked example

Build a validator for an identifier with this format:

- Exactly three uppercase ASCII letters.
- One hyphen.
- Exactly four ASCII digits.
- No extra characters before or after it.

Start with the pieces. `[A-Z]` describes one allowed letter; `{3}` requires three. `-` is literal here. `[0-9]{4}` requires four digits. Captures let the program retrieve the two meaningful fields.

```python
import re

pattern = re.compile(r"(?P<kind>[A-Z]{3})-(?P<number>[0-9]{4})")

samples = [
    "TASK-2048",
    "BUG-0042",
    "task-2048",
    "TASK-204",
    "note: TASK-2048",
    "TASK-2048\n",
]

for text in samples:
    match = pattern.fullmatch(text)
    if match:
        print(f"{text!r} -> kind={match.group('kind')}, number={match.group('number')}")
    else:
        print(f"{text!r} -> no match")
```

Expected output:

```text
'TASK-2048' -> kind=TASK, number=2048
'BUG-0042' -> kind=BUG, number=0042
'task-2048' -> no match
'TASK-204' -> no match
'note: TASK-2048' -> no match
'TASK-2048\n' -> no match
```

Read the pattern from left to right. `(?P<kind>...)` captures three uppercase letters and names the capture `kind`. The hyphen must appear next. `(?P<number>...)` captures four digits and names that group `number`. The raw string, written with the `r` prefix, avoids Python string-literal escaping becoming another thing to manage.

`fullmatch` requires the match to cover the entire input. That is why the identifier inside `note: TASK-2048` is rejected, and why the final newline is rejected. If you wanted to find an identifier inside a sentence instead, use a search operation and decide how to handle neighboring characters. That is a different task, not a small adjustment to validation.

Test each rule with at least one accepted and one rejected example. Try too few letters, a lowercase letter, an extra digit, a missing hyphen, and surrounding whitespace. If the format later permits lowercase codes or variable-length numbers, update the written rule and tests before changing the pattern. This keeps the implementation tied to the actual requirement.

## Trade-offs and failure modes

A short regex can express a compact rule, but compactness is not the same as clarity. A named capture can make extraction readable; a long chain of nested groups and alternatives can hide the rule. If the format has many interacting conditions, ordinary code may be easier to review and maintain.

Regexes are also not complete validators for every kind of data. A pattern for a simple identifier is manageable. A pattern that tries to validate a complex language, a full address format, or a date with calendar rules may accept invalid values or reject valid ones. Use a parser or domain-specific validation when the rules require structure or semantic checks.

Behavior depends on the engine and its options. Character classes, Unicode handling, named-group syntax, anchors, and supported features can differ. When moving a pattern between Python, JavaScript, Java, `grep`, or another tool, consult that tool’s documentation and run the same test cases there.

Some backtracking engines can spend substantial time exploring ambiguous patterns, particularly when repetition and alternatives overlap. Avoid adding nested repetition by guesswork. Keep patterns simple, test long non-matching inputs when the input may be large, and use engine-specific safety controls where appropriate. Do not assume that a pattern’s behavior or cost is identical across engines.

## Common mistakes

- **Using search when validation needs the whole input.** `search` can find a valid-looking substring inside invalid text. In Python, use `fullmatch` for whole-string validation.
- **Assuming a shorthand class is ASCII-only.** In Python, `\d` includes Unicode decimal digits by default. Choose `[0-9]` if the requirement says ASCII digits.
- **Quantifying the wrong thing.** `ab+` repeats `b`; `(ab)+` repeats the pair. Add grouping when the repeated unit is a sequence.
- **Forgetting alternation precedence.** `^cat|dog$` is not the same as `^(cat|dog)$`. Group the choice that shares a boundary or suffix.
- **Capturing everything.** Captures are useful when you need their text. Use `(?:...)` for structural grouping you do not need to extract.
- **Treating `\b` as a universal word separator.** Its meaning depends on the engine’s definition of word characters and may not match your language’s idea of a word.

## In an interview

If asked to write a regex, first state the assumptions: allowed characters, length, case sensitivity, and whether the pattern should find a substring or validate a complete string. Then build the pattern in pieces and explain each one. For example: “I’ll use `[A-Z]{3}-[0-9]{4}` and Python `fullmatch`, so the code is ASCII uppercase and the whole input must have the specified format.”

Show a few tests, including a negative case and a boundary case. If the interviewer changes the requirement, say which part changes and why. This demonstrates that you are reasoning from a specification rather than guessing a pattern from one example. For more complex data, explain when you would choose parsing or ordinary validation instead.

## Practice

For each task, write a pattern and test at least two valid and two invalid inputs.

1. Match a two-letter uppercase country code followed by a hyphen and three digits. Decide whether the digits should be `[0-9]` or `\d`.
2. Match either `draft` or `published`, optionally followed by `-v` and one or more digits. Group the alternatives so the optional suffix applies to both.
3. Find adjacent repeated words separated by one or more spaces. Capture the first word and use a backreference. Decide whether `Echo echo` should count as a repeat.
4. Take the identifier validator from the worked example and change it to allow a two-to-four-digit number. Add tests for both ends of the range.

For every pattern, say whether you are searching or validating. Record the engine and any options you rely on. If your pattern accepts an input you meant to reject, revise the rule or the pattern, then add that input to your test set.

## Recap

A regex combines literal characters, character classes, positions, repetition, choices, and groups. Anchors and the matching operation determine whether a substring or the whole input must match. Quantifiers attach to the item before them; parentheses make larger units. Captures extract text, while backreferences can require previously captured text to repeat.

Build patterns from a written rule, test positive and negative cases, and check the documentation for the engine you use. Prefer a clear pattern—and a different tool when a regex is no longer the clearest way to express the requirement.

## Further reading

- [Python `re` documentation](https://docs.python.org/3/library/re.html) — Python syntax, matching operations, groups, flags, and character classes.
- [MDN: Regular expressions](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Regular_expressions) — JavaScript syntax and examples.
- [GNU grep manual](https://www.gnu.org/software/grep/manual/grep.html) — grep modes and command-line behavior.
- [Java `Pattern` API](https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/regex/Pattern.html) — Java’s regex syntax and engine-specific details.
