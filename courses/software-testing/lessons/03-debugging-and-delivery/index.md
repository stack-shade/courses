---
title: "Debugging and Delivery: From Reproduction to CI"
slug: "03-debugging-and-delivery"
number: 3
module: "debugging-and-delivery"
summary: "Reproduce and reduce bugs, use coverage thoughtfully, control flaky tests and test data, and add a basic automated test pipeline."
objectives:
  - "Turn a bug report into a small, repeatable failing test."
  - "Use coverage to find untested code without treating a percentage as proof of quality."
  - "Reduce flaky tests through deterministic inputs and isolated test data."
  - "Run a project's tests automatically in continuous integration."
prerequisites: []
estimatedMinutes: 55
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

A customer says that applying a 50% discount to a one-cent item produces a total of zero cents. The report is short, but it leaves important questions open: Can you reproduce it? Is the discount rule clear? Does the problem appear only for tiny prices, or for every price? Can a test catch it next time?

A reliable delivery process answers those questions before a fix reaches users. You reproduce the behavior, reduce it to a small example, encode the expected behavior in a test, and run that test automatically. Coverage and test data help you find gaps, but neither replaces a clear specification.

This lesson uses a small Python pricing function. The techniques apply to other languages and projects: make failures repeatable, change one thing at a time, and keep checks easy to run.

## Mental model

Treat debugging and delivery as a feedback loop:

```mermaid
flowchart LR
    R["Report"] --> P["Reproduce"]
    P --> I["Isolate"]
    I --> T["Write a regression test"]
    T --> F["Fix"]
    F --> V["Verify locally"]
    V --> C["Run checks in CI"]
    C -->|failure| I
    C -->|pass| D["Deliver"]
```

Each step has a different job. Reproduction confirms that the report describes observable behavior. Isolation narrows down what causes it. A regression test preserves the expected behavior. CI runs the check in a clean, repeatable environment.

A useful bug report includes the input, the observed result, the expected result, and the conditions needed to reproduce it. “Discounts are wrong” is not yet a reproducible report. “With integer cents, a one-cent subtotal and a 50% discount return zero; our stated half-up rule requires one cent” is much more actionable.

## Reproduce, isolate, and minimize

First, reproduce the failure using the same inputs and conditions as the report. Record the command, relevant environment, and actual output. If the issue happens only with a particular database record, browser, time zone, or configuration, preserve that condition rather than guessing at it.

Then isolate the cause. Change one variable at a time: the input size, configuration, dependency, or code path. A minimal example helps distinguish a defect in your code from an environment problem or an unclear requirement. If a large test case fails, remove unrelated setup and inputs while checking that the failure remains. This is often called minimizing the reproduction.

A regression test should express the smallest useful statement of expected behavior. It should fail against the buggy implementation and pass against the correction. Keep the test close to the public behavior you intend to preserve; avoid asserting private implementation details unless those details are themselves the contract.

A disciplined sequence is:

1. Capture the exact input and observed result.
2. State the expected result and the rule behind it.
3. Reproduce the issue with a repeatable command or test.
4. Reduce the case without removing the failure.
5. Add the regression test, then make the smallest appropriate fix.
6. Rerun the focused test and the broader suite.

This prevents a common debugging trap: making a plausible change before confirming what is actually broken.

## Coverage, flaky tests, and test data

Coverage reports which code ran during a test run. Line coverage can reveal code that no test exercised; branch coverage can reveal untested outcomes of conditions. Neither measure tells you whether the assertions are meaningful. A test can execute every line and still fail to check the result that matters.

Use coverage as a map for investigation, not as a score to maximize. Ask what important behavior is missing: boundaries, error handling, alternate branches, and interactions with dependencies. A low-coverage area may be unimportant or difficult to exercise; a high-coverage area may still have weak assertions. Choose tests based on risk and requirements, then use the report to notice blind spots.

A flaky test passes and fails without a relevant code change. Common causes include uncontrolled time, randomness, shared mutable state, order-dependent setup, network services, and assumptions about machine speed. Do not hide a flaky failure by rerunning until it passes. First capture when it fails, then remove or control the source of nondeterminism. For example, inject a clock into time-sensitive code, seed a random generator when appropriate, and replace external services with stable test doubles when the purpose is to test your own logic.

Test data should be explicit and isolated. Give each test the records it needs, avoid depending on leftover files or database state, and clean up resources. Include boundary cases deliberately. In the pricing example, the one-cent subtotal is useful because it exposes the rounding rule; ordinary prices alone could conceal it.

```mermaid
flowchart TD
    C["Run tests with coverage"] --> R["Review unexecuted lines and branches"]
    R --> Q{"Is important behavior untested?"}
    Q -->|Yes| A["Add a behavior-focused test"]
    Q -->|No| N["Record the risk or rationale"]
    A --> C
    N --> D["Review assertions and test data"]
```

## Add a test pipeline to a project

Continuous integration (CI) runs checks automatically when code changes. A basic pipeline checks out the code, selects a known runtime, and invokes the same test command developers run locally. This catches failures that might otherwise be missed before merging.

Keep the first pipeline small. Start with tests that need no external services, then add formatting, static analysis, integration services, or browser tests as the project needs them. Make failures visible and actionable: a failed test job should show the command and its output. Avoid relying on developer-specific files or unrecorded machine state.

For a GitHub Actions workflow, YAML files belong in `.github/workflows/`. The example later in the article uses a specified Python version and runs the standard-library test runner; it does not install project dependencies because the example has none. A real project should list and install its own dependencies using its chosen packaging approach.

## Worked example

Assume the product rule is explicit: subtotal is a non-negative integer number of cents, discount is an integer from 0 through 100, and the final total rounds half-cent results upward. The rounding policy matters; without it, “correct” behavior at half a cent is ambiguous.

Create `discount.py` with the initial implementation:

```python
def total_after_discount(subtotal_cents, percent):
    return int(subtotal_cents * (100 - percent) / 100)
```

Now create `tests/test_discount.py` with a focused regression test:

```python
import unittest

from discount import total_after_discount


class DiscountTests(unittest.TestCase):
    def test_half_cent_rounds_up(self):
        self.assertEqual(total_after_discount(1, 50), 1)


if __name__ == "__main__":
    unittest.main()
```

From the project root, run:

```console
python -m unittest discover -s tests -v
```

The test should fail against the initial implementation. The relevant output is:

```text
test_half_cent_rounds_up (test_discount.DiscountTests.test_half_cent_rounds_up) ... FAIL
AssertionError: 0 != 1
Ran 1 test
FAILED (failures=1)
```

The minimal input points to rounding, not a large shopping-cart calculation. Replace the implementation with integer arithmetic and explicit input checks. Integer arithmetic avoids introducing floating-point representation into this calculation. The formula adds 50 before integer division, which implements the stated half-up rule for non-negative values.

```python
def total_after_discount(subtotal_cents: int, percent: int) -> int:
    """Return the discounted total in cents, rounding half cents upward."""
    if type(subtotal_cents) is not int:
        raise TypeError("subtotal_cents must be an integer")
    if type(percent) is not int:
        raise TypeError("percent must be an integer")
    if subtotal_cents < 0:
        raise ValueError("subtotal_cents must be non-negative")
    if not 0 <= percent <= 100:
        raise ValueError("percent must be between 0 and 100")

    return (subtotal_cents * (100 - percent) + 50) // 100
```

The exact-type checks are deliberate: in Python, `bool` is a subclass of `int`, so `isinstance(True, int)` is true. If the application wants to accept booleans as numbers, use a different validation rule and document it. Here, the contract says integer cents and integer percentages, not boolean values.

Expand `tests/test_discount.py` to exercise normal values and invalid inputs:

```python
import unittest

from discount import total_after_discount


class DiscountTests(unittest.TestCase):
    def test_half_cent_rounds_up(self):
        self.assertEqual(total_after_discount(1, 50), 1)

    def test_zero_percent(self):
        self.assertEqual(total_after_discount(1999, 0), 1999)

    def test_full_discount(self):
        self.assertEqual(total_after_discount(1999, 100), 0)

    def test_negative_subtotal_is_rejected(self):
        with self.assertRaises(ValueError):
            total_after_discount(-1, 10)

    def test_out_of_range_percent_is_rejected(self):
        with self.assertRaises(ValueError):
            total_after_discount(100, 101)

    def test_non_integer_subtotal_is_rejected(self):
        with self.assertRaises(TypeError):
            total_after_discount(1.5, 10)

    def test_non_integer_percent_is_rejected(self):
        with self.assertRaises(TypeError):
            total_after_discount(100, 10.0)


if __name__ == "__main__":
    unittest.main()
```

Run the suite again:

```console
python -m unittest discover -s tests -v
```

Expected result:

```text
Ran 7 tests in 0.001s
OK
```

The elapsed time varies by machine; the important result is that all seven tests pass. The test set checks the rounding boundary, two endpoints, and validation. It is not proof that every possible price and percentage has been checked. Further tests could cover other half-cent boundaries and representative values around them.

If `coverage.py` is installed, you can also run:

```console
coverage run -m unittest discover -s tests
coverage report -m
```

Use that report to ask which important branches still need tests. Do not change the expected behavior merely to improve the reported percentage.

To automate the same suite, add `.github/workflows/tests.yml`:

```yaml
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
          python-version: "3.12"
      - name: Run unit tests
        run: python -m unittest discover -s tests -v
```

This workflow checks pushes and pull requests using the stated Python version. The action tags shown are examples; maintainers should review and update action versions as part of routine dependency maintenance. For a project with dependencies, add explicit installation steps so CI tests the project in the environment it actually requires.

```mermaid
flowchart LR
    S["Push or pull request"] --> W["CI checks out code"]
    W --> E["Set up declared runtime"]
    E --> T["Run the test command"]
    T -->|Pass| G["Show successful check"]
    T -->|Fail| X["Show logs and block the check"]
```

## Trade-offs and failure modes

A minimal reproduction saves time, but reducing a case too aggressively can remove the condition that causes the bug. Preserve relevant inputs and environment details, and compare the minimized case with the original report.

Strict input validation makes the function's contract clear, but a different application may prefer coercion or a different rounding convention. Choose the rule at the product boundary and test it there. Do not silently change a business rule to match an implementation.

A unit-test-only CI job is fast to understand, but it does not prove that databases, browsers, or deployed services work together. Add integration and end-to-end checks where their extra setup answers a real risk. Keep the test layer appropriate to the behavior under test.

Coverage and automated checks can create false confidence if assertions are weak, test data is unrealistic, or tests share state. Review test meaning as well as test results.

## Common mistakes

- **Fixing before reproducing:** A change may hide the symptom while leaving the cause intact. Capture a failing case first.
- **Testing only typical inputs:** Ordinary prices did not expose the half-cent policy. Include boundaries and invalid values.
- **Treating coverage as correctness:** Executed code is not necessarily well tested. Check assertions and requirements.
- **Retrying flaky tests without investigation:** A passing retry does not explain the original failure. Find the uncontrolled variable.
- **Sharing mutable fixtures between tests:** One test can then affect another. Build or reset test data per test.
- **Making CI different from local testing:** If commands or dependency versions differ, local success may not predict CI results. Document and share the same test command.

## In an interview

A concise debugging answer follows evidence: “I would capture the exact input and expected behavior, reproduce it, reduce the case, add a regression test, fix the cause, and run the wider suite.” Explain what would make the result nondeterministic and how you would control it.

For coverage, say that you use reports to locate untested lines or branches, then decide whether those paths represent meaningful risk. For CI, describe the smallest useful check and how failures reach the team. These answers show a repeatable method rather than a guess at a particular bug.

## Practice

1. Change the pricing rule to round half-cent results downward. Update the function and tests, and explain why the old test should now change.
2. Add a test for a subtotal of 1999 cents with a 15% discount. Calculate the expected result using the stated rounding policy before running the test.
3. Introduce a test that reads the current time. Identify why it may be flaky, then refactor the code so the test controls the time.
4. Add the workflow to a small project of your own. Confirm the local command and CI command are the same. If the project needs dependencies, add a documented installation step.

## Recap

Reproduce a bug before changing code. Minimize the failing case while preserving its cause, and turn the expected behavior into a regression test. Use coverage to discover possible gaps, not to certify quality. Make test data isolated and deterministic. Finally, run the same explicit checks locally and in CI so failures are easier to reproduce and safer to address.

## Further reading

- [Python `unittest` documentation](https://docs.python.org/3/library/unittest.html) — test cases, assertions, and test discovery.
- [Coverage.py documentation](https://coverage.readthedocs.io/en/latest/) — running coverage and interpreting reports.
- [GitHub Docs: Building and testing Python](https://docs.github.com/en/actions/automating-builds-and-tests/building-and-testing-python) — a Python workflow example.
- [GitHub Docs: Workflow syntax](https://docs.github.com/en/actions/writing-workflows/workflow-syntax-for-github-actions) — triggers, jobs, and workflow fields.

```json
{
  "frames": [
    {
      "caption": "Reproduce the reported input and observe the wrong result.",
      "durationMs": 900
    },
    {
      "caption": "Reduce the case to one cent at a 50% discount.",
      "durationMs": 900
    },
    {
      "caption": "Keep the expected half-up result in a regression test.",
      "durationMs": 900
    },
    {
      "caption": "Fix the calculation and rerun the test suite.",
      "durationMs": 900
    }
  ]
}
```

```json
{
  "frames": [
    {
      "caption": "A code change starts the CI workflow.",
      "durationMs": 900
    },
    {
      "caption": "CI selects the declared runtime and runs the test command.",
      "durationMs": 900
    },
    {
      "caption": "A passing check is visible to the team.",
      "durationMs": 900
    },
    {
      "caption": "A failing check provides logs for investigation.",
      "durationMs": 900
    }
  ]
}
```
