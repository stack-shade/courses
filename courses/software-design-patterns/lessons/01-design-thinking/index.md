---
title: "Design Thinking: Patterns, Change, and Simplicity"
slug: "01-design-thinking"
number: 1
module: "design-thinking"
summary: "Learn to recognize patterns as responses to recurring change, and to choose a design that fits the problem rather than adding abstraction by default."
objectives:
  - "Explain what design patterns are—and what they are not."
  - "Describe how composition, coupling, and cohesion affect a design."
  - "Choose abstractions in response to likely change."
  - "Read a design and explain its trade-offs."
prerequisites: []
estimatedMinutes: 14
status: "draft"
sources:
  - title: "Refactoring Guru Design Patterns"
    url: "https://refactoring.guru/design-patterns"
  - title: "GoF Design Patterns Reference"
    url: "https://refactoring.guru/design-patterns/catalog"
  - title: "Martin Fowler: Dependency Injection"
    url: "https://martinfowler.com/articles/injection.html"
---


## Why this matters

A weekly sales report currently prints a total as plain text. A new request asks for a CSV version that finance can import. The total must be calculated the same way in both versions. What should change: add a second branch, duplicate the calculation, or introduce a reusable design?

This is a small problem, but the answer reflects a larger skill: deciding where a design needs flexibility and where it does not. Too little structure makes changes risky. Too much structure makes ordinary work harder to understand.

Design patterns give names to recurring solutions. Their value is not in using the most patterns; it is in recognizing the problem a pattern addresses, comparing it with simpler options, and explaining the consequences. That judgment helps in code reviews, interviews, and day-to-day maintenance.

## Mental model

Think of a design as a response to expected change. A useful abstraction puts a boundary around work that changes for a different reason or at a different rate. It gives callers a stable way to use that work while allowing its implementation to vary.

A pattern is a reusable description of such a response. It is not a library, a mandatory class diagram, or a rule to apply whenever a familiar word appears. Patterns come with costs: extra concepts, indirection, and sometimes more places to make a change. A pattern is useful when those costs are lower than the costs of the problem it addresses.

Start with four questions:

1. What does the system need to do today?
2. What specific change is likely, and why?
3. Which part of the design should change if that change happens?
4. What simpler design would work, and what would it cost to keep?

The questions keep design grounded in observable requirements. “We might need flexibility” is not yet a reason to add an abstraction. A concrete pressure—such as formats changing independently from the calculation—is a better reason.

## What patterns are and are not

A pattern describes a problem that recurs, a general solution, and the trade-offs that solution brings. In object-oriented design, familiar examples include Strategy, Observer, and Factory Method. Their names let developers discuss a design concisely, but the name is not proof that the design is appropriate.

The same pattern can take different forms in different languages. In a language with functions as values, a strategy may be a function passed as an argument rather than a family of classes. Conversely, several classes do not automatically constitute a useful pattern. What matters is the relationship between the parts and the problem being solved.

Patterns are not:

- A checklist for making every program “well designed.”
- A substitute for understanding the requirements.
- A guarantee of better performance, testability, or extensibility.
- A reason to introduce a general-purpose framework for one known case.

Prefer plain language first: “We pass in the formatter so the report does not need to know its output format.” If a pattern name helps a team understand that decision, use it. If it obscures the decision, leave it out.

## Composition, coupling, and cohesion

**Composition** means building a larger piece of behavior from smaller collaborating pieces. A report can use a formatter; a checkout can use a payment service. The containing object delegates work rather than inheriting all of another object's behavior. This is often called “has a” rather than “is a.”

**Coupling** describes how strongly one part depends on another. A report that imports and constructs a particular CSV implementation is more tied to that implementation than a report that receives a formatter through a small interface. Lower coupling can make replacement easier, but it is not an end in itself: every boundary also adds a concept to understand.

**Cohesion** describes how closely the responsibilities within one part belong together. A formatter that only turns report data into text has a focused responsibility. A class that calculates totals, opens files, sends email, and chooses formats has several reasons to change.

A useful design tends to keep responsibilities understandable and dependencies visible. It does not necessarily minimize the number of dependencies or classes. For example, injecting a clock can help test time-dependent behavior, but doing so in a one-line script with no time-related requirements may add needless ceremony.

```mermaid
flowchart LR
    Input["Sales amounts"] --> Report["Sales report"]
    Report --> Total["Calculate total"]
    Report --> Formatter["Formatter"]
    Formatter --> Text["Plain text or CSV"]
```

The diagram shows two decisions: the report owns the reporting task, while a formatter owns representation. That boundary is worth keeping if formats vary independently. If there is only one fixed format and no likely variation, one function may be clearer.

## Choose abstractions by change pressure

An abstraction is useful when it gives a name and boundary to something the system needs to vary, hide, or reuse. “Could change someday” applies to nearly every line of code. Instead, look for evidence: separate teams own two implementations, users already request multiple options, or tests repeatedly need to isolate a dependency.

One practical approach is to start with the simplest design that meets the current requirement. When a second real case arrives, compare it with the first. The shared behavior and the varying behavior become easier to see. Then extract the smallest interface that captures the variation. This is sometimes called refactoring toward a pattern: let the design emerge from repeated evidence instead of predicting every future feature.

A change-pressure map can help:

| Likely change | Possible boundary | Question to ask |
|---|---|---|
| Output format changes | Formatter | Do formats vary independently of report data? |
| Calculation rules change | Calculation policy | Are there genuinely different rules or just one rule? |
| Data source changes | Repository or input adapter | Is storage variation a current requirement? |
| Nothing varies yet | No new boundary | Would a helper function be enough? |

Do not mistake a possible boundary for a required class. A function can be an excellent abstraction. Use the least complicated boundary that makes the change local and understandable.

## Read a design and identify trade-offs

When reading unfamiliar code, trace one ordinary request through the system. Identify who creates each object, who calls it, and where decisions are made. Then ask what must change to support a new requirement. This exposes both the intended flexibility and the cost of using it.

For example, if adding a format requires editing a central conditional, that is simple and visible, but the conditional grows with each format. If each format is a separate implementation passed to a report, adding a format may be local, but readers must follow an extra indirection. Neither choice is universally better.

```mermaid
flowchart TD
    Need["New requirement"] --> Evidence{"Is variation real and likely?"}
    Evidence -- "No" --> Simple["Keep the direct implementation"]
    Evidence -- "Yes" --> Boundary["Name the changing responsibility"]
    Boundary --> Compare["Compare change cost with abstraction cost"]
    Compare --> Decision["Keep, revise, or remove the boundary"]
```

A good review comment states the pressure and the cost, not just a pattern name: “These formats are maintained separately, so passing a formatter here keeps their changes out of the report. The extra interface is acceptable because we already have two formats.”

## Worked example

We will implement the weekly sales report from the opening problem. Assume amounts are whole-number units, the report is built in memory, and output is printed by the caller. There is no requirement to save files or send email. We will use Python 3.10 or later for the type syntax.

**Step 1: start with the behavior.** With one format, a function and a conditional are enough:

```python
def report(title, amounts, format_name):
    total = sum(amounts)
    if format_name == "text":
        return f"{title}\nTotal: {total}"
    if format_name == "csv":
        return f"title,total\n{title},{total}"
    raise ValueError(f"Unknown format: {format_name}")
```

This code is easy to run and has one calculation. Its limitation is that the report knows every format. As formats grow, the function accumulates formatting rules and the report changes whenever a format is added. The CSV line also fails to represent every possible title correctly: a comma or newline in the title needs escaping.

**Step 2: separate the stable task from the varying behavior.** The report still calculates a total. A formatter receives the title and total, then represents them. In Python, `Protocol` describes the operations a compatible formatter should provide to static type checkers. It does not force a class to inherit from a base class, and type annotations are not runtime validation.

**Step 3: compose the report with a formatter.** Save the following as `report.py`:

```python
import csv
import io
from typing import Protocol


class Formatter(Protocol):
    def render(self, title: str, total: int) -> str:
        ...


class PlainTextFormatter:
    def render(self, title: str, total: int) -> str:
        return f"{title}\nTotal: {total}"


class CsvFormatter:
    def render(self, title: str, total: int) -> str:
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["title", "total"])
        writer.writerow([title, total])
        return output.getvalue().rstrip("\r\n")


class SalesReport:
    def __init__(self, formatter: Formatter) -> None:
        self.formatter = formatter

    def build(self, title: str, amounts: list[int]) -> str:
        total = sum(amounts)
        return self.formatter.render(title, total)


if __name__ == "__main__":
    amounts = [12, 10, 20]
    for label, formatter in (
        ("text", PlainTextFormatter()),
        ("csv", CsvFormatter()),
    ):
        print(f"--- {label} ---")
        print(SalesReport(formatter).build("Weekly sales", amounts))
```

Run it with:

```text
python3 report.py
```

Expected output:

```text
--- text ---
Weekly sales
Total: 42
--- csv ---
title,total
Weekly sales,42
```

`SalesReport` is composed with an object that provides `render`. It does not create a particular formatter internally, so the caller chooses the behavior. `CsvFormatter` uses Python’s CSV library rather than joining fields with commas; that matters when a title contains punctuation that CSV must represent. The example still assumes that amounts are integers and that an empty list means a total of zero, as Python’s `sum` does. If those assumptions are wrong for the business, define and test the intended rules rather than relying on an incidental implementation.

The design resembles the Strategy pattern: interchangeable implementations provide a behavior that a context delegates to. The resemblance is useful vocabulary, not a requirement to add more classes. A formatter could instead be a function with the same input and output shape. Choose the representation that your team can read and that fits the actual variation.

```mermaid
flowchart LR
  A[What patterns are and are not] --> B
  B[Composition coupling and cohesion] --> C
  C[Choose abstractions by change pres] --> D
  D[Read a design and identify tradeof]
```

The caller supplies the formatter, so it controls the choice. The report depends on the small behavior it needs rather than on either concrete format. A static checker can help catch a formatter that lacks the expected method; running the script alone does not enforce the protocol annotation.

## Trade-offs and failure modes

The refactored design localizes format-specific changes and makes it straightforward to test each formatter separately. It also costs more code than the original function: there is a protocol, multiple classes, and a delegation step. If there is just one format and no credible reason to expect another, the initial function may be the better design.

| Choice | Benefit | Cost |
|---|---|---|
| Conditional in one function | Direct and easy to follow | The function changes as formats accumulate |
| Formatter objects | Format changes can stay local | More types and indirection |
| Formatter functions | Small and composable | May be less discoverable in a class-oriented codebase |

The boundary also does not solve every future concern. It does not decide where files are stored, how errors are reported, or what currency means. Those are separate requirements. Adding them pre-emptively would make this example harder to use without solving a stated problem.

A useful design makes change easier in a specific way. If a new format still requires changing the report, inspect whether the variation was captured at the right boundary. If every tiny rendering detail now needs a new class, the abstraction may be too fine-grained.

## Common mistakes

- **Using pattern names as goals.** A design is not better just because it can be labeled Strategy or Factory. Explain what change the structure supports.
- **Abstracting hypothetical futures.** “We may need plugins” is weak evidence without a requirement or a realistic path to plugins.
- **Confusing composition with automatic flexibility.** Two objects collaborating can still be tightly coupled if one constructs and controls every detail of the other.
- **Making an interface for a single call by habit.** An interface is useful when it expresses a real boundary; otherwise, a function or direct call may be clearer.
- **Ignoring data and error assumptions.** The CSV library handles CSV field representation, but it does not decide whether a negative sale or an empty report is valid business data.

## In an interview

When asked how you would design for multiple formats, clarify the requirements before drawing a class diagram. Ask whether formats are known, whether they change independently, and whether callers select the format. State the simplest viable design first, then explain what evidence would justify a formatter abstraction.

A clear answer might be: “With one fixed format, I would keep rendering close to the report. Since the requirement now includes independently selected text and CSV output, I would keep the total calculation in the report and delegate representation to a formatter. That adds an interface and another object, but confines format-specific logic. If formats remain few and stable, a conditional may be simpler.”

This answer shows both application and restraint. If asked about testing, mention testing totals separately from rendering, and testing CSV output with titles containing commas or quotes. Avoid claiming that a pattern automatically makes code testable; the concrete boundary is what enables a focused test.

## Practice

1. Change the example to support a Markdown formatter. Identify the files or classes that must change. Does the report need editing?
2. Write a test for `SalesReport` using a small fake formatter that records the title and total it receives. What does this test verify?
3. Suppose report totals now need a tax adjustment for one customer type. Would you put that rule in each formatter, in `SalesReport`, or behind another boundary? State what requirement would guide your choice.
4. Remove the formatter classes and use functions instead. Which version is easier for you to follow? What might your team prefer?

For each answer, name one benefit and one cost. The goal is not to arrive at a single universal design, but to connect design choices to change pressure.

## Recap

Patterns describe recurring solutions; they are tools for reasoning, not targets. Composition lets a design delegate behavior. Coupling and cohesion help reveal whether responsibilities and dependencies are understandable. Add abstractions when real change pressure justifies their cost, and keep the direct solution when it does not. When reviewing code, explain what changes become local and what extra complexity the boundary introduces.

## Further reading

- [PEP 544: Protocols](https://peps.python.org/pep-0544/) explains structural subtyping for Python.
- [Python `typing` documentation](https://docs.python.org/3/library/typing.html#typing.Protocol) documents `Protocol` and related typing tools.
- [Martin Fowler: Inversion of Control Containers and the Dependency Injection pattern](https://martinfowler.com/articles/injection.html) discusses supplying collaborators rather than constructing them internally.
- [Gamma, Helm, Johnson, and Vlissides, *Design Patterns: Elements of Reusable Object-Oriented Software*](https://www.oreilly.com/library/view/design-patterns-elements/0201633612/) is a foundational catalog of object-oriented patterns.
