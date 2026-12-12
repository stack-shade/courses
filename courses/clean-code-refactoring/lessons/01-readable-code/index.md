---
title: "Readable Code: Names, Boundaries, and Safe Simplification"
slug: "01-readable-code"
number: 1
module: "readable-code"
summary: "Learn to make code easier to understand through clear names, focused functions, straightforward control flow, useful comments, and small test-backed refactors."
objectives:
  - "Choose names that explain a value’s role and a function’s purpose."
  - "Split functions at useful boundaries without creating needless abstractions."
  - "Use clear control flow and handle errors deliberately."
  - "Recognise when comments, duplication, or low cohesion make code harder to change."
  - "Refactor in small steps and use tests to check behavior."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "Refactoring, Martin Fowler"
    url: "https://refactoring.com/"
  - title: "Martin Fowler: Code Smells"
    url: "https://refactoring.guru/refactoring/smells"
  - title: "pytest Documentation"
    url: "https://docs.pytest.org/en/stable/"
---


## Why this matters

Imagine joining a project and finding this function:

```python
def total(xs, m, e):
    t = 0
    for x in xs:
        t += x["p"] * x["q"]
    if m:
        t *= 0.9
    if t > 100:
        t -= 5
    if e:
        t += 12
    return round(t, 2)
```

You can probably guess that it calculates a price. But you must infer what `xs`, `m`, `e`, `p`, and `q` mean. You must also work out whether the $5 discount is based on the original amount or the amount after the member discount. A future change—such as adding a delivery option—could easily alter the wrong rule.

Readable code lowers that guessing cost. It helps a teammate check behavior, find a mistake, and make a change without having to reconstruct the author’s intentions. This is not a demand to make every line long or explain every detail in comments. It is a practice of making important decisions visible.

In this lesson, you will improve a small order-total function. The example is deliberately modest: the habits apply just as well to a report generator, form handler, or command-line tool.

## Mental model

Readability is a property of the path from a question to its answer. A reader asks: What is this value? What work does this function own? What happens when a condition is true? What does this error mean? Good names, boundaries, and control flow make those answers easier to find.

```mermaid
flowchart LR
    A[Input data] --> B[Names reveal meaning]
    B --> C[Functions show responsibility]
    C --> D[Control flow shows decisions]
    D --> E[Result or clear error]
```

Think of a function as a small promise: given valid inputs, it performs a stated job and returns a result. Its name and parameters should make the promise understandable. Its body should make the important steps easy to follow. If the function also reads files, changes global state, sends messages, and calculates a price, the promise is hard to describe—and the function is probably carrying too many responsibilities.

Tests support this model by recording behavior that matters. A test does not make a confusing implementation readable, and it cannot prove every possible input is handled correctly. It does give you a way to check that a small change has not accidentally changed a behavior you meant to preserve.

A useful change loop is:

```mermaid
flowchart TD
    A[Observe a confusing spot] --> B[Record expected behavior]
    B --> C[Make one small change]
    C --> D[Run the tests]
    D -->|Pass| E[Review names and structure]
    D -->|Fail| F[Investigate or undo]
    F --> C
```

The order matters. First establish what the code is expected to do; then improve its structure. If you change policy and structure at the same time, a failing test is harder to diagnose.

## Naming, functions and boundaries

A good name tells the reader why a value exists, not just what kind of thing it contains. `subtotal` is more helpful than `amount` when the value is the cost of items before discounts and delivery. `is_member` signals a yes-or-no condition; `m` does not. Names should fit the scope: a short loop variable can be fine when its meaning is obvious locally, but abbreviations become costly when they travel through a whole function.

Function names work similarly. A name such as `calculate_order_total` promises a calculation. A vague name such as `process_order` leaves open whether the function validates, saves, emails, or charges. Parameters should expose choices that matter. Keyword-only parameters in Python, written after `*`, make calls such as `calculate_total(items, is_member=True)` clearer than a pair of unexplained positional booleans.

A useful function boundary often separates a distinct rule or operation. For example, a larger checkout workflow might have one function to validate submitted items, another to calculate a total, and another to save an order. Those operations have different reasons to change. By contrast, extracting a one-line expression into a new function is not automatically an improvement. Ask whether the new name clarifies a concept, removes meaningful duplication, or creates a useful seam for testing.

Use this quick boundary check:

| Question | A helpful sign |
| --- | --- |
| Can I describe the function’s job in one sentence? | Its responsibility is focused. |
| Does it need many unrelated inputs? | It may be doing several jobs. |
| Would a name for a repeated rule help? | A small helper may clarify the rule. |
| Does a helper merely hide one obvious line? | Keeping the line may be clearer. |

A simple diagram can help locate a boundary:

```mermaid
flowchart LR
    A[Submitted items] --> B[Validate and sum]
    B --> C[Apply member rule]
    C --> D[Apply order discount]
    D --> E[Add delivery fee]
    E --> F[Total]
```

Do not extract every box into a function just because the diagram has boxes. The diagram shows conceptual steps, not a required number of functions. Start with names and a coherent sequence; split code when the split makes a responsibility clearer or gives a useful place to test it.

## Control flow and error handling

Control flow is the route through a function: loops, conditions, returns, and exceptions. Prefer a sequence a reader can follow without mentally executing several layers of nesting. When a condition represents an exceptional case, handling it early can keep the main path less indented:

```python
if quantity < 1:
    raise ValueError("quantity must be positive")

line_total = price * quantity
```

That is often easier to read than wrapping the entire calculation in `if quantity >= 1`. Neither style is always right; the goal is to make the expected path and the exceptional path apparent.

Errors are part of a function’s interface. Choose an error that tells the caller what went wrong and where the caller can act. In Python, `ValueError` is appropriate when an argument has an acceptable type but an unacceptable value. A missing required key in a mapping naturally raises `KeyError`; catching every exception and replacing it with “something went wrong” can hide useful information.

Do not add defensive checks without deciding what inputs the function promises to support. If a function accepts a list of item mappings, decide what each mapping must contain, what a price may be, and whether a zero quantity is valid. Check the important boundary conditions; avoid repetitive checks that merely restate a guarantee already enforced at a clear boundary. Also avoid catching an exception simply to continue with a fabricated value. That turns a visible failure into potentially incorrect output.

When there are several conditions, make their order explicit. In the opening function, membership changes the amount before the threshold check. That means an order above $100 before the member discount might not qualify for the $5 discount afterward. Reordering those checks would change policy, not just readability. Tests should capture such rules before you move code.

## Comments, duplication and cohesion

Comments are useful when they explain information that code cannot make clear on its own: a business rule, a surprising constraint, or why a non-obvious choice exists. They are less useful when they repeat the next line.

```python
# Add 12 dollars to the total.
total += Decimal("12.00")
```

The comment adds little. A named variable can make the reason clearer:

```python
delivery_fee = Decimal("12.00")
total += delivery_fee
```

If the fee is a policy that may change, a constant or a more focused function might be appropriate. If it is used once and its meaning is already clear, the extra abstraction may not help. Comments can become stale when code changes, so keep them close to the rule they explain and update them with that rule.

Duplication is a signal to investigate, not a command to extract a shared helper. Two similar pieces of code may represent the same business rule, in which case changing one without the other risks inconsistency. They may instead look similar while having different reasons to change. Extracting them prematurely can create a helper with many flags and branches, making the shared code harder to understand than the original.

Cohesion describes how closely the parts of a function or module belong together. A function that validates item fields and computes a price has related work. One that also writes a file and sends an email has responsibilities that may change independently. Look for a reason to split, not just a large line count. A modest function with one clear purpose can be easier to maintain than a set of tiny functions whose names obscure a simple sequence.

## Worked example

We will refactor the opening function while preserving its behavior for valid inputs. For this example, the input is a sequence of item mappings. Each has a `price` as a `Decimal` amount and a positive integer `quantity`. The rules are: sum the item prices; apply a 10% member discount; if the discounted subtotal is strictly greater than $100, subtract $5; then add a $12 express fee when requested. This order and the strict `>` threshold are intentional.

The original names hide those rules. First, write down the sequence:

```mermaid
flowchart LR
    A[Sum price times quantity] --> B[Member discount]
    B --> C[Discounted subtotal greater than 100?]
    C -->|Yes| D[Subtract 5]
    C -->|No| E[No order discount]
    D --> F[Express requested?]
    E --> F
    F -->|Yes| G[Add 12]
    F -->|No| H[Return amount]
    G --> H
```

Now improve names and make the values visible. Use `Decimal` for this example’s currency inputs so decimal amounts are represented explicitly. The caller should construct prices from strings, such as `Decimal("24.50")`, rather than first creating a binary floating-point value. This code returns the calculated `Decimal`; it does not impose a currency-rounding rule beyond the input assumptions.

Save the function in `cart.py`:

```python
from decimal import Decimal


def calculate_total(items, *, is_member=False, express=False):
    subtotal = Decimal("0.00")

    for item in items:
        price = item["price"]
        quantity = item["quantity"]

        if not isinstance(price, Decimal) or not price.is_finite() or price < 0:
            raise ValueError("price must be a finite, non-negative Decimal")

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")

        subtotal += price * quantity

    member_discount = (
        subtotal * Decimal("0.10") if is_member else Decimal("0.00")
    )
    discounted_subtotal = subtotal - member_discount

    order_discount = (
        Decimal("5.00")
        if discounted_subtotal > Decimal("100.00")
        else Decimal("0.00")
    )
    delivery_fee = Decimal("12.00") if express else Decimal("0.00")

    return discounted_subtotal - order_discount + delivery_fee
```

The changes are small and purposeful. `subtotal` and `discounted_subtotal` distinguish two different stages. The names for discounts and the fee expose the policy without a comment on every line. The keyword-only flags make calls self-explanatory and prevent accidental confusion between two positional booleans. Validation gives invalid prices and quantities a clear `ValueError`. The function still has one job: calculate a total.

There are also deliberate limits. A missing `"price"` or `"quantity"` key raises `KeyError`, so a caller can identify malformed item data. An empty `items` sequence produces zero unless `express=True`, in which case this policy adds the express fee. That may not be what a real shop wants; decide the rule and test it rather than quietly assuming. The function assumes prices are currency amounts with at most two decimal places, but does not enforce that scale. If the application needs to reject extra fractional digits or round results, define the exact policy and add tests before implementing it.

Put tests in `test_cart.py`:

```python
from decimal import Decimal
import unittest

from cart import calculate_total


class CalculateTotalTests(unittest.TestCase):
    def test_member_discount_precedes_order_threshold(self):
        items = [{"price": Decimal("50.00"), "quantity": 2}]
        # 100.00 less 10.00; this is not strictly greater than 100.00.
        self.assertEqual(
            calculate_total(items, is_member=True),
            Decimal("90.0000"),
        )

    def test_order_discount_and_express_fee(self):
        items = [{"price": Decimal("120.00"), "quantity": 1}]
        # 120.00 less 12.00 member discount, less 5.00, plus 12.00.
        self.assertEqual(
            calculate_total(items, is_member=True, express=True),
            Decimal("115.0000"),
        )

    def test_invalid_quantity_is_rejected(self):
        items = [{"price": Decimal("2.00"), "quantity": True}]
        with self.assertRaises(ValueError):
            calculate_total(items)

    def test_empty_regular_order_is_zero(self):
        self.assertEqual(calculate_total([]), Decimal("0.00"))


if __name__ == "__main__":
    unittest.main()
```

The first test captures an easy-to-miss detail: the threshold is checked after the member discount, and exactly $100 does not qualify. The second checks the interaction of all three price rules. The invalid-quantity test checks the boundary, and the empty-order test records the chosen behavior. Test names describe outcomes rather than implementation steps, so failures point toward the rule that needs attention.

Run the tests with a POSIX-compatible shell:

```sh
python -m unittest -q >/dev/null && printf 'tests passed\n'
```

Expected output on success:

```text
tests passed
```

If the command fails, the final message is not printed. A real refactor should run the existing project tests as well as any focused tests you add. The example shows the workflow; it does not replace the project’s test suite.

## Trade-offs and failure modes

Readable code is not the same as maximum abstraction. A helper can clarify a repeated rule, but a helper for every line creates indirection. A comment can explain a surprising choice, but a comment that merely repeats code adds noise. A short name can work in a small loop; the same name can become opaque when a value travels across a large function.

Tests have limits too. The example tests important interactions and an invalid input, but they do not verify every possible price, quantity, or combination of flags. They also do not settle whether an express fee should apply to an empty order. That is a product decision. Add a test once the expected behavior is agreed upon.

A further risk is changing behavior while “cleaning up.” The example’s validation is a deliberate improvement for invalid inputs, not a behavior-preserving change for every possible input. In a production refactor, separate such a policy change from structural changes when possible. That makes review and rollback easier.

## Common mistakes

- **Renaming without clarifying meaning.** Replacing `x` with `item` helps only if the value really is an item. Use `quantity` or `line_item` where that distinction matters.
- **Reordering conditions because it looks cleaner.** A different order can change which discount applies. Write the rule down and test it first.
- **Making functions tiny by default.** A helper is worthwhile when it names a meaningful operation or creates a useful boundary, not just because a function has several lines.
- **Commenting around unclear code instead of improving it.** If a comment has to explain what an abbreviation means, consider a better name.
- **Catching every exception.** Broad catches can conceal programming errors and leave callers unable to respond appropriately.
- **Treating all similarity as duplication.** Before extracting code, check whether the similar pieces represent the same rule and are likely to change together.

## In an interview

When asked how you would improve a confusing function, begin by explaining the behavior you believe it implements. Point out any uncertainty as a question rather than silently choosing an interpretation. Then name concrete issues: unclear names, a function with unrelated responsibilities, nested or order-sensitive control flow, repeated policy, or errors that are hard to interpret.

Describe a safe sequence: add or identify tests for current behavior, make one structural change, run the tests, and review the diff. Be ready to explain the trade-off in an abstraction you introduce. For example: “I would extract the discount calculation if it is a named rule used in multiple places; if it is only these two clear lines, I would keep it local.” That answer shows judgment rather than a fixed preference for more or less code.

## Practice

1. Rename the opening function’s variables and parameters without changing its operations. Explain what each name communicates.
2. Add a test for an order with a discounted subtotal exactly equal to $100. What should the result be

## Recap

- Identify the input and constraints before choosing a technique.
- Apply naming, functions and boundaries with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [Refactoring, Martin Fowler](https://refactoring.com/)
- [Martin Fowler: Code Smells](https://refactoring.guru/refactoring/smells)
- [pytest Documentation](https://docs.pytest.org/en/stable/)
