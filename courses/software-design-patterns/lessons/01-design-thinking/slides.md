<!-- layout: title -->
# Design Thinking
## Patterns, Change, and Simplicity

**Software Design Patterns · Lesson 1 · 14 minutes**

Choose a design that fits the problem—not an abstraction by default.

???
This lesson is about making design choices in response to real requirements and likely change. We will use a sales report to see how a pattern can help—and when a simpler design is enough.

---

<!-- layout: statement -->
# Design for expected change

A useful abstraction gives a boundary to work that changes for a different reason or at a different rate.

Ask:
1. What must the system do today?
2. What specific change is likely, and why?
3. What part should change if it happens?
4. What would a simpler design cost to keep?

???
Start from observable requirements rather than a vague wish for flexibility. The right boundary makes a likely change local without adding more complexity than the change warrants.

---

<!-- layout: statement -->
# Patterns are tools, not targets

A pattern describes a recurring problem, a general solution, and its trade-offs.

**Patterns are not:**
- A checklist or a mandatory class diagram.
- A substitute for understanding requirements.
- A guarantee of better performance or testability.
- A reason to build a framework for one known case.

Use a pattern name when it clarifies the decision; otherwise, explain the decision in plain language.

???
Pattern names help developers communicate, but a name does not prove a design is appropriate. The same idea can use classes or functions, depending on the language and the problem.

---

<!-- layout: statement -->
# Separate the task from its representation

```mermaid
flowchart LR
    Input[Sales amounts] --> Report[Sales report]
    Report --> Total[Calculate total]
    Report --> Formatter[Formatter]
    Formatter --> Output[Plain text or CSV]


- **Composition:** the report delegates representation to a formatter.
- **Coupling:** receiving a formatter ties the report less closely to a specific format.
- **Cohesion:** calculation and formatting each have a focused responsibility.

```
???
The report owns the reporting task, while the formatter represents the result. This boundary is useful if formats vary independently; with one fixed format and no likely variation, a single function may be clearer.

---

<!-- layout: statement -->
# Let change pressure guide the boundary

| Evidence or likely change | Possible response |
|---|---|
| Users need independently selected formats | Pass in a formatter |
| Calculation rules genuinely differ | Consider a calculation policy |
| Data source variation is a requirement | Consider an input or repository boundary |
| Nothing varies yet | Keep the direct implementation or use a helper |

Start simple. When a second real case arrives, compare it with the first and extract the smallest boundary that captures the variation.

???
A possible future change is not automatically a reason to add an interface or class. Real evidence—such as multiple requested formats or repeated test isolation needs—helps show which variation deserves a boundary.

---

<!-- layout: statement -->
# Worked example: compose a report and formatter

```python
import csv
import io

class PlainTextFormatter:
    def render(self, title, total):
        return f'{title}\nTotal: {total}'

class CsvFormatter:
    def render(self, title, total):
        output = io.StringIO(newline='')
        writer = csv.writer(output)
        writer.writerow(['title', 'total'])
        writer.writerow([title, total])
        return output.getvalue().rstrip('\r\n')

class SalesReport:
    def __init__(self, formatter):
        self.formatter = formatter

    def build(self, title, amounts):
        return self.formatter.render(title, sum(amounts))

amounts = [12, 10, 20]
for formatter in (PlainTextFormatter(), CsvFormatter()):
    print(SalesReport(formatter).build('Weekly sales', amounts))


Run with `python3 report.py`. The report calculates the total; the supplied formatter controls representation.

```
???
This is a runnable example of composition: the caller chooses the formatter, and the report delegates rendering. The CSV library handles field representation, including punctuation that a simple comma-joining approach can mishandle.

---

<!-- layout: statement -->
# Every boundary has a cost

| Choice | Benefit | Cost |
|---|---|---|
| Conditional in one function | Direct and easy to follow | Grows as formats accumulate |
| Formatter objects | Format changes can stay local | More types and indirection |
| Formatter functions | Small and composable | May be less discoverable in some codebases |

The example resembles **Strategy**: interchangeable implementations provide behavior that a context delegates to. The pattern name is vocabulary, not a requirement to add more classes.

???
A conditional may be the best choice when formats are few and stable. Formatter objects can make independently changing formats local, but the extra types and delegation must be worth their cost.

---

<!-- layout: statement -->
# Read designs—and avoid common traps

Trace one ordinary request: who creates each object, who calls it, and where are decisions made?

Avoid:
- Choosing a pattern name before identifying the problem.
- Abstracting hypothetical futures without evidence.
- Assuming composition automatically means low coupling.
- Making an interface for one call by habit.
- Ignoring assumptions about data and errors.

A useful review comment names both the change pressure and the cost of the boundary.

???
For example, explain that independently maintained formats can stay out of the report, while acknowledging the extra interface. Also check assumptions such as whether negative amounts are valid or an empty report should total zero.

---

<!-- layout: statement -->
# Practise the design judgment

1. Add a Markdown formatter. Does `SalesReport` need to change?
2. Use a fake formatter to check the title and total passed to it.
3. Decide where a customer-specific tax rule belongs—and name the requirement guiding that choice.
4. Replace formatter objects with functions. Which version is easier for your team to follow?

For each choice, state **one benefit and one cost**.

???
Adding a format tests whether the boundary captured the intended variation. A fake formatter can verify delegation, while tests for CSV should include titles with commas or quotes.

---

<!-- layout: recap -->
# Keep the design proportional to the change

- Patterns describe recurring solutions; they are tools for reasoning, not goals.
- Composition delegates behavior; coupling and cohesion help reveal the design’s shape.
- Add an abstraction when real change pressure justifies its cost.
- Keep the direct solution when it is clearer and sufficient.

**Explain what becomes easier to change—and what complexity you add.**

???
A strong design decision connects a requirement to a specific boundary and acknowledges the trade-off. Start with the simplest viable design, then revise it when real evidence shows where change is occurring.
