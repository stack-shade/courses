<!-- layout: title -->
# Testing foundations
Choose what to test, make outcomes repeatable and build trust in changes.

???
Testing is an engineering feedback loop. This lesson explains how to choose a useful test boundary and how to make a test provide evidence rather than noise.

---

<!-- layout: statement -->
# A test is an executable example
It fixes an input, performs an action and checks an observable result.

???
A good test makes an expectation precise. When that expectation fails, the developer should understand what broke and why the example matters.

---

<!-- layout: statement -->
# The basic test cycle
flowchart LR
  A[Arrange inputs] --> B[Act on behaviour]
  B --> C[Assert outcome]
  C --> D[Read failure]
  D --> A

???
Arrange, Act, Assert keeps the setup separate from the behaviour and the expectation. This makes failures easier to diagnose and tests easier to review.

---

<!-- layout: statement -->
# Choose the right boundary
- Unit: one small unit of behaviour
- Integration: two or more parts working together
- End-to-end: a user journey through the system

???
No layer replaces the others. Unit tests give fast, focused feedback; integration tests expose boundary mistakes; end-to-end tests prove that a critical journey still works.

---

<!-- layout: statement -->
# Deterministic versus flaky
## Deterministic test
- Same input and controlled dependencies
- Stable expected result
- Repeatable locally and in CI
## Flaky test
- Depends on timing or shared state
- Fails without a code change
- Hard to trust

???
A flaky test consumes team attention and weakens the value of the suite. Control time, network access, random values and test data wherever practical.

---

<!-- layout: statement -->
# Assertions describe behaviour
- Check the result a caller can observe
- Include useful failure messages
- Avoid coupling tests to private implementation details

???
A test should permit a safe refactor. Assert the contract, state change or visible output rather than the exact sequence of internal helper calls unless that sequence is itself the contract.

---

<!-- layout: statement -->
# A small pytest example
Example: def add_tax(price, rate): return price * (1 + rate). A test can assert add_tax(100, 0.18) == 118.

???
This test states an input and expected result. A production suite should also cover boundaries such as zero price, zero rate and the allowed rate range.

---

<!-- layout: statement -->
# Make failure actionable
- Show the expected value
- Show the actual value
- Identify the input or fixture
- Keep the test small enough to reproduce

???
A useful failure narrows the search. A developer should not need to read a long log to discover which behaviour the test intended to protect.

---

<!-- layout: statement -->
# Check your test design
A test should fail for the wrong behaviour and pass after the correct behaviour is restored.

???
A suite becomes valuable when its failures point to observable defects rather than formatting details or incidental implementation choices.

---

<!-- layout: recap -->
# Test behaviour at clear boundaries
Pick a useful level. Control dependencies. Make assertions readable.

???
Start with one clear example and expand to boundaries and failure modes. A small, trusted suite is more useful than a large suite nobody believes.
