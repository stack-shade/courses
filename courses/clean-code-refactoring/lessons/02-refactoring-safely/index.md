---
title: "Refactoring safely"
slug: "02-refactoring-safely"
number: 2
module: "refactoring-safely"
summary: "Recognise code smells, use tests to protect behaviour, and improve a small feature in controlled steps."
objectives:
  - "Recognise common code smells without treating every unusual choice as a defect."
  - "Use tests to preserve existing behaviour while making small changes."
  - "Refactor a small feature and verify its behaviour at important boundaries."
  - "Explain the trade-offs and limits of a test safety net."
prerequisites: []
estimatedMinutes: 35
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

Imagine you maintain a shop checkout. A customer spends exactly $50, but the checkout charges standard shipping. The requirement is to make standard shipping free for orders of $50 or more. The shipping function already has several branches for delivery speed and destination. Changing one condition seems easy, but an accidental change could also make express shipping free or remove a remote-area surcharge.

That is the everyday problem refactoring addresses: code must change, but the existing behaviour that matters should not change by accident. Refactoring means improving the internal structure of code while preserving its externally observable behaviour. A feature change, by contrast, deliberately changes what the program does. They can happen in the same piece of work, but separating them makes mistakes easier to find.

Refactoring is not a large rewrite or a promise that code will become perfect. It is a sequence of small, reviewable changes. Tests provide evidence that important behaviour remains intact; careful choices keep the change understandable to the next person.

## Mental model

Think of a change as a controlled route between two states:

```mermaid
flowchart LR
    A[Known behaviour] --> B[Make one small change]
    B --> C[Run relevant tests]
    C -->|pass| D[Review the diff]
    C -->|fail| E[Investigate or revert]
    E --> B
    D --> F[Commit a clear step]
```

A passing test does not prove that the whole program is correct. It tells you that the behaviours covered by that test still match the expected results. Your job is to choose tests that make the important contract visible, then make a change small enough to reason about.

A useful distinction is:

| Activity | Intended result | Example |
|---|---|---|
| Refactoring | Same behaviour, clearer structure | Give an unclear fee value a named constant |
| Feature work | Deliberately different behaviour | Make standard shipping free at $50 |
| Bug fix | Correct behaviour that was wrong | Ensure the $50 boundary qualifies |

You may combine these activities, but avoid disguising a behaviour change as “just cleanup.” State what is meant to change, and test it separately from what must stay the same.

## Smells are clues, not verdicts

A code smell is a sign that a part of the code may be harder to understand or change than necessary. Common clues include repeated conditions, deeply nested branches, long functions with several responsibilities, and names that hide purpose. A smell is not proof of a defect. Some repetition is clearer than a premature abstraction, and a short function can be perfectly readable.

Ask a practical question: “What change would be difficult here, and what structure is making it difficult?” In the shipping example, unexplained numbers such as `5` and `16` make it hard to see which part is the standard fee and which part is the surcharge. Repeated combinations of delivery speed and region can also obscure the rule.

A useful refactoring move addresses one cause at a time: extract a well-named constant, simplify a conditional, or move a calculation into a small helper. Avoid changing names, data structures, and business rules all at once. If a move does not make the code easier to explain or safer to change, it may not be an improvement.

## Tests as a safety net

A test is an executable statement about a behaviour you care about. Before changing existing code, find the tests that describe its current contract. If coverage is missing around a risky branch, add a test that records the intended current behaviour before refactoring. These are sometimes called characterization tests: they make observed behaviour explicit, including behaviour that may be surprising.

For a new requirement, write tests for the new contract as well. Include boundaries and neighbouring cases. “Free at $50 or more” means that $49 is not free, $50 is free, and a larger amount remains free. If a surcharge is independent of the free-shipping rule, test that combination too.

```mermaid
flowchart TD
    A[Choose a behaviour] --> B[Write an assertion]
    B --> C[Run the test]
    C -->|failure| D[Understand the failure]
    C -->|pass| E[Make one small change]
    E --> F[Run tests again]
    F -->|failure| D
    F -->|pass| G[Review what changed]
```

Tests can be incomplete, mistaken, or too closely tied to implementation details. A test that only checks a private helper may pass while the checkout still shows the wrong total. Prefer assertions at the level where the behaviour matters, and keep the test suite understandable enough that a failure gives you a useful next step.

## Choose a small refactoring move

Small changes are easier to review and easier to undo. First identify the behaviour that should remain unchanged. Then select one move that reduces confusion without changing that behaviour. Run the relevant tests immediately afterwards. If several moves are needed, make them separately where practical.

A good sequence is to establish the current behaviour, make a structural change, and check that behaviour again. Once the structure is clear, add a new behaviour with tests that describe it. In a feature branch, you may need to alternate between tests and implementation, but keep each step focused.

This is also a useful review habit. A reviewer should be able to answer: which part is cleanup, which part changes behaviour, and what evidence supports both? A small diff and a focused test often answer that better than a long explanation.

## Worked example

Assume the checkout accepts nonnegative whole-dollar subtotals, a region of either `local` or `remote`, and a Boolean `express` flag. Existing rules charge $5 for local standard shipping, $9 for remote standard shipping, $12 for local express shipping, and $16 for remote express shipping. The new rule makes **standard** shipping free at $50 or more. The remote surcharge still applies, and express shipping is never free.

These are the assumptions for this example, not universal shipping rules. Input validation, fractional currency, taxes, and other regions are outside this function’s stated contract. In a real checkout, use the project’s established money representation rather than assuming floating-point arithmetic is appropriate.

Start by recording the existing behaviour. The old code expresses each combination as a separate branch:

```python
def shipping_fee(subtotal, region, express):
    if express and region == "remote":
        return 16
    if express:
        return 12
    if region == "remote":
        return 9
    return 5
```

Before changing it, test the four combinations. Then add tests for the new rule: the threshold, the amount below it, remote standard shipping at the threshold, and express shipping at the threshold. Those new tests should fail against the old implementation because it does not yet implement free standard shipping.

Now simplify the calculation. Name values that have business meaning, calculate the base fee once, and add the remote surcharge independently. This makes the interaction between “free standard” and “remote” visible.

Save the implementation as `shipping.py`:

```python
STANDARD_SHIPPING = 5
EXPRESS_SHIPPING = 12
REMOTE_SURCHARGE = 4
FREE_STANDARD_THRESHOLD = 50


def shipping_fee(subtotal, region, express):
    base_fee = EXPRESS_SHIPPING if express else STANDARD_SHIPPING

    if not express and subtotal >= FREE_STANDARD_THRESHOLD:
        base_fee = 0

    if region == "remote":
        base_fee += REMOTE_SURCHARGE

    return base_fee
```

Save these tests as `test_shipping.py`. They cover the existing combinations as well as the new feature and its boundaries:

```python
import unittest

from shipping import shipping_fee


class ShippingFeeTests(unittest.TestCase):
    def test_local_standard_below_threshold(self):
        self.assertEqual(shipping_fee(49, "local", False), 5)

    def test_local_standard_at_threshold_is_free(self):
        self.assertEqual(shipping_fee(50, "local", False), 0)

    def test_local_standard_above_threshold_is_free(self):
        self.assertEqual(shipping_fee(60, "local", False), 0)

    def test_remote_standard_below_threshold(self):
        self.assertEqual(shipping_fee(49, "remote", False), 9)

    def test_remote_standard_at_threshold_keeps_surcharge(self):
        self.assertEqual(shipping_fee(50, "remote", False), 4)

    def test_local_express_is_not_free(self):
        self.assertEqual(shipping_fee(50, "local", True), 12)

    def test_remote_express_includes_surcharge(self):
        self.assertEqual(shipping_fee(50, "remote", True), 16)


if __name__ == "__main__":
    unittest.main()
```

Run the tests from the directory containing both files:

```text
python -m unittest -v test_shipping
```

Expected output (the elapsed time may vary):

```text
test_local_express_is_not_free (test_shipping.ShippingFeeTests.test_local_express_is_not_free) ... ok
test_local_standard_above_threshold_is_free (test_shipping.ShippingFeeTests.test_local_standard_above_threshold_is_free) ... ok
test_local_standard_at_threshold_is_free (test_shipping.ShippingFeeTests.test_local_standard_at_threshold_is_free) ... ok
test_local_standard_below_threshold (test_shipping.ShippingFeeTests.test_local_standard_below_threshold) ... ok
test_remote_express_includes_surcharge (test_shipping.ShippingFeeTests.test_remote_express_includes_surcharge) ... ok
test_remote_standard_at_threshold_keeps_surcharge (test_shipping.ShippingFeeTests.test_remote_standard_at_threshold_keeps_surcharge) ... ok
test_remote_standard_below_threshold (test_shipping.ShippingFeeTests.test_remote_standard_below_threshold) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.000s

OK
```

The implementation deliberately applies the free-shipping condition only when `express` is false. It then adds the remote surcharge, so remote standard shipping costs $4 at the threshold. This is not an accidental exception: it follows the stated rule that the surcharge remains payable. The named constants also show which numbers belong to the policy.

The work can be pictured as two related tracks: preserve the old combinations while making the structure clearer, then verify the new rule at its boundary.

```mermaid
sequenceDiagram
    participant Dev as Developer
    participant Test as Tests
    participant Code as Shipping function
    Dev->>Test: Record existing combinations
    Dev->>Test: Add threshold expectations
    Test->>Code: Check current implementation
    Code-->>Test: New expectations fail
    Dev->>Code: Simplify and add free-standard rule
    Dev->>Test: Run full focused suite
    Test-->>Dev: Seven behaviours pass
```

Here is a small animation of the independent fee parts:

```json
{
  "frames": [
    {
      "title": "Choose the base",
      "detail": "Standard starts at 5; express starts at 12."
    },
    {
      "title": "Apply the threshold",
      "detail": "At 50 or more, standard base shipping becomes 0. Express is unchanged."
    },
    {
      "title": "Add the remote surcharge",
      "detail": "Remote delivery adds 4, including when the standard base is free."
    }
  ]
}
```

## Trade-offs and failure modes

The example uses named constants and a single fee calculation because the rules are small and related. If more shipping methods arrive, a strategy object or table-driven rule model might help. Introducing that structure now would add indirection without solving a demonstrated problem. Choose the simplest design that makes today’s rules clear and tomorrow’s likely change manageable.

A passing suite is evidence, not a guarantee. Tests only protect cases they actually exercise, and a mistaken expected value can confidently preserve the wrong rule. For important calculations, compare tests with a written requirement, an existing product contract, or examples agreed with the team. Review the diff as well as the test result.

There is another limit: a structural cleanup can change behaviour for inputs your tests do not cover. The old function treats any region other than `"remote"` as local. The revised function does too. That may be acceptable under this example’s stated input contract, but it is not validation. If unknown regions can reach the function, agree on the desired behaviour and add validation as a separate, explicit change.

## Common mistakes

- **Changing too much at once.** A rename, rewrite, and rule change in one diff makes failures harder to diagnose. Separate changes when the separation is useful.
- **Testing only the happy path.** Check the threshold itself, a value on either side, and combinations that interact with the rule.
- **Assuming tests prove everything.** Tests sample behaviour. Read the requirement, inspect edge cases, and review the code.
- **Over-abstracting early.** A generic shipping framework is not automatically clearer than a few well-named values and a short function.
- **Changing an unclear behaviour silently.** If invalid input or an unknown region matters, state the intended policy and test it rather than letting a refactor decide by accident.
- **Ignoring the diff.** A green test run cannot tell you whether unrelated files or behaviour changed. Use version control to inspect the actual change.

## In an interview

When asked how you would refactor a risky function, describe your process before proposing a rewrite. Identify its externally visible behaviours, locate or add tests, and choose a small structural move. Explain which results must stay the same and which requirement is intentionally new.

For this example, say that you would first capture the four existing speed-and-region outcomes. Then you would test the $49 and $50 boundary, including remote standard and express delivery. You would make the base fee explicit, apply the threshold only to standard shipping, and add the remote surcharge independently. Finally, you would run the tests and inspect the diff.

That answer demonstrates more than familiarity with a refactoring vocabulary. It shows that you can reason about behaviour, uncertainty, edge cases, and reviewability. If the tests are incomplete, say what you would investigate rather than claiming that a passing suite proves correctness.

## Practice

1. Add a test for subtotal `$0` in local standard shipping. What should it return under the assumptions above?
2. Add a test for subtotal `$49` in remote express shipping. Write down the expected fee before running it.
3. Change the threshold constant temporarily from `50` to `51`. Which tests fail, and what does that tell you about the boundary coverage?
4. Consider an unknown region such as `"island"`. Decide whether the function should reject it or treat it like local. Write the rule down before implementing and testing it.
5. Review the example’s diff. Could a clearer function name or parameter name improve it? Make one change, run the tests, and decide whether the result is genuinely easier to read.

For the first two exercises, use the rules in the worked example rather than guessing a new policy. For the unknown region, there is no required answer: the important step is to make the contract explicit.

## Recap

Refactoring improves structure while preserving behaviour; feature work intentionally changes behaviour. Smells help you notice possible friction, but they need a reasoned response rather than automatic cleanup. Establish the contract with focused tests, make one small move, run the tests, and inspect the diff. Cover boundaries and interacting rules, and be clear about assumptions your tests do not address.

## Further reading

- Martin Fowler, [“Refactoring”](https://martinfowler.com/bliki/DefinitionOfRefactoring.html), on the meaning of refactoring.
- Python documentation, [`unittest`](https://docs.python.org/3/library/unittest.html), for the standard test framework used here.
- Git documentation, [`git diff`](https://git-scm.com/docs/git-diff), for reviewing changes between versions.
- Python documentation, [Built-in Constants](https://docs.python.org/3/library/constants.html), for language-level constants and conventions.
