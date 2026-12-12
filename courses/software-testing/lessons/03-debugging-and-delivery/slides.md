<!-- layout: title -->
# Debugging and Delivery
## From Reproduction to CI

Reproduce bugs. Preserve expected behavior. Automate the checks.

**In this lesson:** minimal reproductions · regression tests · coverage · deterministic test data · CI

???
A reliable release process starts with evidence, not a guess at the fix. We will follow a small pricing bug from its first reproduction through an automated CI check.

---

<!-- layout: statement -->
# A feedback loop for safer delivery

```mermaid
flowchart LR
    R[Report] --> P[Reproduce]
    P --> I[Isolate]
    I --> T[Regression test]
    T --> F[Fix]
    F --> V[Verify locally]
    V --> C[Run checks in CI]
    C -->|failure| I
    C -->|pass| D[Deliver]


???
Reproduction confirms the reported behavior, while isolation narrows down its cause. A regression test records the expected behavior so the failure is less likely to return. CI runs the checks in a clean, repeatable environment.
```

---

<!-- layout: statement -->
# Reproduce, isolate, minimize

A useful report states:
- **Input and conditions** — including relevant configuration or environment
- **Observed result** — what actually happened
- **Expected result and rule** — what should have happened, and why

Then: capture → reproduce → reduce without losing the failure → test → fix → rerun focused and broader checks.

???
A report such as discounts are wrong does not give enough evidence to act on. A one-cent subtotal at 50% off, returning zero despite a stated half-up rule, is specific and repeatable. When reducing a case, preserve any condition that may cause the failure.

---

<!-- layout: statement -->
# Turn the report into a failing test

Initial `discount.py`:
```python
def total_after_discount(subtotal_cents, percent):
    return int(subtotal_cents * (100 - percent) / 100)


`tests/test_discount.py`:
python
import unittest
from discount import total_after_discount

class DiscountTests(unittest.TestCase):
    def test_half_cent_rounds_up(self):
        self.assertEqual(total_after_discount(1, 50), 1)

if __name__ == '__main__':
    unittest.main()


Run: `python -m unittest discover -s tests -v` → **fails: 0 != 1**

???
This small test captures the product rule at the boundary that exposes the bug. Run it against the original implementation first and confirm that it fails for the expected reason. The failing example points toward rounding rather than unrelated shopping-cart logic.
```

---

<!-- layout: statement -->
# Fix the cause; check the contract

```python
def total_after_discount(subtotal_cents, percent):
    if type(subtotal_cents) is not int:
        raise TypeError('subtotal_cents must be an integer')
    if type(percent) is not int:
        raise TypeError('percent must be an integer')
    if subtotal_cents < 0:
        raise ValueError('subtotal_cents must be non-negative')
    if not 0 <= percent <= 100:
        raise ValueError('percent must be between 0 and 100')
    return (subtotal_cents * (100 - percent) + 50) // 100


**Check:** half-cent boundary · 0% · 100% · invalid ranges · non-integer inputs

???
The integer formula adds 50 before division, implementing the specified half-up rule for non-negative values without using floating-point arithmetic. Exact type checks also reject booleans, which Python otherwise treats as a kind of integer. After the fix, rerun the focused test and the broader suite.
```

---

<!-- layout: statement -->
# Coverage is a map, not a quality score

| Coverage can help you… | Coverage cannot tell you… |
| --- | --- |
| Find lines tests never ran | Whether assertions check the right result |
| Notice untested branches | Whether the behavior matters to users |
| Choose areas to investigate | Whether a test suite proves correctness |

Use the report to ask about requirements, boundaries, error handling, and dependencies. Review the assertions as well as the percentage.

???
Line coverage shows which lines ran, and branch coverage can reveal untested outcomes of conditions. Neither measure tells you whether a test meaningfully checks the behavior that matters. Treat gaps as prompts for investigation, then choose tests based on requirements and risk.

---

<!-- layout: statement -->
# Keep tests deterministic and isolated

Flakiness can come from uncontrolled time or randomness, shared state, test order, network services, or machine-speed assumptions.

- Control inputs: inject a clock; seed randomness when appropriate.
- Replace external services with stable test doubles when testing your own logic.
- Give each test explicit data; reset or clean up files, records, and resources.
- Include boundary cases deliberately—ordinary prices may hide rounding defects.

???
A flaky test passes and fails without a relevant code change, so a passing retry does not explain the original failure. Capture when it fails and remove or control the source of nondeterminism. Isolated test data also prevents one test from changing the conditions of another.

---

<!-- layout: statement -->
# Run the same checks in CI

Add `.github/workflows/tests.yml`:
yaml
name: Tests
on:
  push:
  pull_request:
jobs:
  unit-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Run unit tests
        run: python -m unittest discover -s tests -v


**Flow:** checkout → declared runtime → test command → visible pass or failure logs

???
This small workflow runs on pushes and pull requests and uses the same test command developers can run locally. A project with dependencies should add explicit installation steps for its chosen packaging approach. Review and update action versions as part of routine maintenance.

---

<!-- layout: statement -->
# Trade-offs and common traps

- **Minimize carefully:** remove unrelated setup, but keep the condition that triggers the bug.
- **Choose the rule explicitly:** validation and rounding are product decisions, not implementation guesses.
- **Match test layers to risk:** a unit-test-only job does not prove databases, browsers, or deployed services work together.
- **Avoid false confidence:** weak assertions, unrealistic or shared data, retrying flaky tests, and local/CI differences can hide problems.
- **Do not:** fix before reproducing, test only typical inputs, or treat coverage as correctness.

???
A small reproduction and a fast unit-test job are useful, but only while they answer the right question. Add integration or end-to-end checks when their setup addresses a real risk. Keep the business rule, test data, and local and CI commands explicit.

---

<!-- layout: recap -->
# Practise the loop

1. Change the rule to round half-cent results down; update the tests because the expected behavior changed.
2. Calculate the expected total for 1999 cents at 15% off, then test it.
3. Make a time-dependent test deterministic by controlling the clock.
4. Add CI to a project and confirm its command matches your local test command.

**Recap:** reproduce → minimize → regression test → fix → verify → CI

???
The practice tasks help turn the workflow into habits: state the rule, choose meaningful test data, and control sources of nondeterminism. Use coverage to notice possible gaps, not to certify quality. A clear, repeatable check makes failures easier to investigate and safer to address.
