---
title: "Testing Foundations: Cases, Fixtures, and Unit Tests"
slug: "01-testing-foundations"
number: 1
module: "testing-foundations"
summary: "Learn how to choose useful tests, structure cases and fixtures, and isolate a unit from external dependencies with test doubles."
objectives:
  - "Choose tests based on behavior, risk, and the boundary being checked."
  - "Write clear test cases using fixtures and assertions."
  - "Use a test double to check a unit’s interaction with a dependency."
  - "Run a small test suite from the command line and interpret its result."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "pytest Documentation"
    url: "https://docs.pytest.org/en/stable/"
  - title: "Vitest Guide"
    url: "https://vitest.dev/guide/"
  - title: "Playwright Documentation"
    url: "https://playwright.dev/docs/intro"
---


## Why this matters

Imagine a checkout function that receives an order with a subtotal of 1,000 cents and shipping of 250 cents. It displays a total of 1,250 cents, but accidentally sends only 1,000 cents to the payment service. A quick manual check of the receipt might miss the defect. A focused automated test can check both the displayed total and the amount passed to the payment boundary.

Testing is a way to make important expectations executable. It helps you detect regressions, clarify what a piece of code promises, and change code with more confidence. A passing test does not prove that a program is correct. It does provide evidence that specific behaviors worked for the inputs and conditions you checked.

The useful question is not “How can I test every line?” It is “Which behavior matters, and what is the clearest test of it?” This lesson builds that habit with small, repeatable examples.

## Mental model

Think of a test as a controlled experiment:

1. **Arrange** the input and any required dependencies.
2. **Act** by calling the code under test.
3. **Assert** that the observed result matches the expected behavior.

A test is most valuable when its setup is understandable, its action is narrow, and its failure tells you what expectation was broken. Keep the behavior visible; avoid making a test depend on incidental details such as a private helper’s name unless that detail is itself part of a deliberate contract.

Tests can also be grouped by the boundary they exercise. A unit test checks a small piece of behavior in isolation. An integration test checks collaborating parts together. A browser test checks a user journey through the interface. This lesson concentrates on unit tests, while keeping the other levels in view.

```mermaid
flowchart LR
  S[Behavior to protect] --> A[Arrange inputs and dependencies]
  A --> C[Call the code]
  C --> O[Observe result or interaction]
  O --> T{Matches expectation?}
  T -->|Yes| P[Pass]
  T -->|No| F[Fail with a clue]
```

The levels are complementary, not a ranking of quality. A unit test can pinpoint a calculation defect; an integration test can reveal that two real components disagree; a browser test can catch a broken user journey. Choose the smallest level that gives reliable evidence for the risk you care about, then add broader tests where boundaries matter.

## Choosing what to test and why

Start from a rule, promise, or risk—not from a line of code. For a checkout, rules might include “shipping is included in the total,” “a declined payment is represented as declined,” and “invalid negative amounts are rejected before charging.” Each rule can become one or more test cases.

A useful case usually identifies:

- **Input:** the relevant values and state.
- **Action:** the operation being exercised.
- **Expected observation:** a return value, exception, state change, or interaction with a dependency.

Prioritize behaviors where a defect would be costly, confusing, or likely: boundaries, error handling, calculations, permissions, and changes that have caused regressions. A test of a simple getter may add little if it has no meaningful behavior; a test that verifies a payment amount can protect a consequential contract.

Use this decision path as a starting point, not a rigid law:

```mermaid
flowchart TD
  B[Name the behavior or risk] --> I{Does it fit in one small unit?}
  I -->|Yes| U[Write a focused unit test]
  I -->|No| C{Is the risk at a component boundary?}
  C -->|Yes| G[Exercise collaborating components]
  C -->|No| J[Test the user journey or clarify the rule]
  U --> R{Does real integration add important evidence?}
  R -->|Yes| G
  R -->|No| D[Keep the test focused]
```

Do not choose a test level only to maximize the number of tests. A suite with many assertions around implementation details can be less useful than a smaller suite that protects the important contracts. The best level depends on the question: “Does this calculation work?” is different from “Can this service communicate with the database?” or “Can a user complete checkout?”

## Test cases, fixtures, and assertions

A **test case** is a defined situation and its expected outcome. Include representative ordinary inputs, meaningful edge cases, and relevant failure conditions. For a non-negative amount rule, zero and negative values deserve attention; a large value may matter if the system has a documented limit. Avoid inventing rules that the product has not specified.

A **fixture** is setup data or state needed by a test. A fixture might be an order, a temporary file, or a prepared database record. Keep fixtures small and close to the tests that use them. Shared setup can reduce repetition, but excessive shared state makes it harder to see why a test passes or fails.

An **assertion** compares an observation with an expectation. Choose the narrowest assertion that expresses the rule: equality for an exact total, an exception assertion for invalid input, or a call assertion for an important dependency interaction. A test with no meaningful assertion can run successfully without checking the behavior it claims to protect.

A test name should communicate the condition and outcome, such as `test_declined_payment_returns_unaccepted_receipt`. If a failure occurs, the name and assertion should help a reader locate the broken rule without first reverse-engineering the test.

## Unit tests and test doubles

A unit test isolates a small unit of behavior from unrelated systems. Isolation can make tests predictable and quick to understand, but it should not hide important integration risks. If you replace every dependency with a double, you may never discover that the real components disagree.

A **test double** is a substitute used in a test. A stub supplies a prepared response. A mock can also record interactions so a test can assert that a call occurred with the right arguments. Use a double when a real dependency is slow, costly, nondeterministic, or unsafe to invoke in a focused test. Do not mock a value simply because it is easy to mock.

In the checkout example, the payment function is a boundary. The unit test should not charge a real card. A mock can return a chosen response and record the amount it received. That proves the checkout unit uses the boundary as expected; it does not prove the real payment service works.

```mermaid
sequenceDiagram
  participant T as Test
  participant C as checkout
  participant M as Mock charge
  T->>C: order and mock
  C->>C: Validate and add amounts
  C->>M: charge(total)
  M-->>C: accepted or declined
  C-->>T: receipt
  T->>M: Check called once with total
```

Here is the interaction in three frames:

```json
{
  "frames": [
    {"step": 1, "caption": "Arrange an order and a controlled charge response.", "focus": "test setup"},
    {"step": 2, "caption": "Call checkout; it calculates the total and calls the dependency.", "focus": "unit behavior"},
    {"step": 3, "caption": "Assert the receipt and the amount passed to charge.", "focus": "observable evidence"}
  ]
}
```

## Worked example

Assumptions for this example: amounts are integer cents; the checkout rule rejects negative subtotal or shipping; the charge function accepts the total and returns a Boolean. The example does not define how a real payment provider behaves. It deliberately lets exceptions from that dependency propagate, and it does not retry a charge.

Create a directory and save these two files in it. The unit under test is small enough to read as one piece:

`checkout.py`

```python
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Order:
    subtotal_cents: int
    shipping_cents: int


@dataclass(frozen=True)
class Receipt:
    total_cents: int
    accepted: bool


def checkout(order: Order, charge: Callable[[int], bool]) -> Receipt:
    if order.subtotal_cents < 0 or order.shipping_cents < 0:
        raise ValueError("amounts must not be negative")

    total = order.subtotal_cents + order.shipping_cents
    accepted = charge(total)
    return Receipt(total_cents=total, accepted=accepted)
```

Now add tests. `setUp` provides a small fixture for each test method. The mock controls the dependency’s answer, while its call assertion checks the payment boundary:

`test_checkout.py`

```python
import unittest
from unittest.mock import Mock

from checkout import Order, Receipt, checkout


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.order = Order(subtotal_cents=1000, shipping_cents=250)

    def test_successful_payment_returns_total_and_acceptance(self):
        charge = Mock(return_value=True)

        result = checkout(self.order, charge)

        self.assertEqual(result, Receipt(total_cents=1250, accepted=True))
        charge.assert_called_once_with(1250)

    def test_declined_payment_is_reflected_in_receipt(self):
        charge = Mock(return_value=False)

        result = checkout(self.order, charge)

        self.assertEqual(result, Receipt(total_cents=1250, accepted=False))
        charge.assert_called_once_with(1250)

    def test_negative_amounts_are_rejected_before_charge(self):
        charge = Mock(return_value=True)
        invalid_orders = [
            Order(subtotal_cents=-1, shipping_cents=0),
            Order(subtotal_cents=0, shipping_cents=-1),
        ]

        for order in invalid_orders:
            with self.subTest(order=order):
                with self.assertRaises(ValueError):
                    checkout(order, charge)

        charge.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```

Run the suite from that directory:

```text
python -m unittest -v
```

Expected output has this form; the elapsed time varies:

```text
test_declined_payment_is_reflected_in_receipt (test_checkout.CheckoutTests.test_declined_payment_is_reflected_in_receipt) ... ok
test_negative_amounts_are_rejected_before_charge (test_checkout.CheckoutTests.test_negative_amounts_are_rejected_before_charge) ... ok
test_successful_payment_returns_total_and_acceptance (test_checkout.CheckoutTests.test_successful_payment_returns_total_and_acceptance) ... ok

----------------------------------------------------------------------
Ran 3 tests in ...s

OK
```

The first test checks both the returned receipt and the exact amount sent to the charge function. The second changes only the dependency’s response, checking that a decline is represented. The third checks two invalid inputs and confirms the dependency was not called. Together, these cases protect several explicit rules without contacting an external payment system.

```json
{
  "frames": [
    {"step": 1, "caption": "The order contains 1,000 cents plus 250 cents shipping.", "focus": "input"},
    {"step": 2, "caption": "checkout calculates 1,250 cents and passes it to the mock.", "focus": "dependency call"},
    {"step": 3, "caption": "The receipt and recorded call both match the expected total.", "focus": "assertions"}
  ]
}
```

## Trade-offs and failure modes

Isolation trades realism for control. A mock lets the test select an acceptance or rejection response, but it cannot establish that a real payment adapter interprets the provider’s response correctly. Cover that boundary separately with integration tests that use a safe test environment or a controlled local substitute.

Mocks can also couple tests to implementation. If a test asserts every internal call, a harmless refactor may break it even when the public behavior stays correct. Assert interactions when they are part of the contract—such as the amount and number of charge calls—not merely because the mock exposes them.

Test data should expose the rule. Values such as 1,000 and 250 make the addition visible; values that happen to produce the same answer under two different calculations can conceal a defect. For edge cases, use inputs that distinguish the intended behavior from plausible mistakes.

The example checks negative values but does not enforce that inputs are integers at runtime. Python type annotations describe intended types; they do not validate values by themselves. If callers can provide floats, strings, or other unexpected values, define the desired policy and add validation and tests for it. Likewise, the behavior of charging a zero total is not specified here; it should be decided by the product rather than guessed by a test author.

## Common mistakes

- **Testing only the happy path.** Add important boundary and failure cases, not every imaginable combination.
- **Asserting only that a function ran.** Check the result, state change, exception, or interaction that matters.
- **Using real external services in unit tests.** This can introduce cost, side effects, and dependencies outside the unit. Keep real-service checks in a controlled integration layer.
- **Overusing mocks.** Prefer real simple values and objects when they make the test clearer. A double is useful when controlling or observing a boundary matters.
- **Sharing mutable fixture state.** One test can then affect another. Create fresh state or reset it deliberately.
- **Making tests depend on private implementation details.** Test a stable behavior unless the internal detail is intentionally part of the contract.
- **Treating a passing suite as proof.** Tests only check the conditions they express; review whether the important risks are covered.

## In an interview

If asked how you would test a checkout calculation, state the contract first: valid amounts are non-negative, the total includes shipping, and the charge result is represented in the receipt. Then describe cases for success, decline, and invalid values.

Explain why the charge dependency is replaced in a unit test: the test needs a controlled response and should not perform a real transaction. Mention that a separate integration test should check the real adapter boundary. This shows you can distinguish isolated behavior from collaboration between components.

A strong answer also names a limitation. For example, the test does not establish how the provider handles timeouts, and the product has not specified whether zero-value orders should be charged. Identifying those questions is better than silently assuming answers.

## Practice

1. Add a test for a zero subtotal and positive shipping. What total should reach the charge function under the rules in this example?
2. Add a test showing that an exception raised by `charge` propagates. Should checkout catch it? Decide from a stated product contract rather than guessing.
3. Change the implementation so the receipt uses the subtotal but the charge still receives the full total. Which existing assertion fails, and what does that tell you?
4. Write down one behavior that needs a real integration test rather than another mock-based unit test.

For each case, write the expected behavior before editing the code. Run `python -m unittest -v` after a change, and read the failing test name and assertion before changing the test. If you discover the rule was unclear, clarify it first; tests should preserve intended behavior, not make an accidental implementation permanent.

## Recap

- Choose tests from behavior and risk, then pick the narrowest useful test level.
- Structure cases around setup, action, and meaningful assertions.
- Use fixtures to make setup clear and test doubles to control or observe relevant dependencies.
- A unit test provides focused evidence; it does not replace integration or user-journey tests.
- State assumptions and test edge cases only after the expected behavior is clear.

## Further reading

- [Python `unittest` documentation](https://docs.python.org/3/library/unittest.html) — test cases, fixtures, assertions, and command-line use.
- [Python `unittest.mock` documentation](https://docs.python.org/3/library/unittest.mock.html) — mocks, stubs, and checking interactions.
- [Python `dataclasses` documentation](https://docs.python.org/3/library/dataclasses.html) — the data classes used for the example’s order and receipt.
