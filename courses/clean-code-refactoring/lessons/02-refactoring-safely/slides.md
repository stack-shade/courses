<!-- layout: title -->
# Refactoring safely
## Clean Code & Refactoring · Lesson 2

Make small, test-backed improvements while protecting behaviour that matters.

???
Refactoring improves code structure while preserving externally observable behaviour. This lesson uses a checkout shipping rule to practise making focused changes. The aim is to make the work easier to understand, verify, and review.

---

<!-- layout: statement -->
# Lesson slide 2
## A controlled route between states

```mermaid
flowchart LR
    A[Known behaviour] --> B[Make one small change]
    B --> C[Run relevant tests]
    C -->|pass| D[Review the diff]
    C -->|fail| E[Investigate or revert]
    E --> B
    D --> F[Commit a clear step]


A passing test is evidence about covered behaviour—not proof that the whole program is correct.

???
Begin with behaviour you understand, then make a change small enough to reason about. A failing test is a signal to investigate or revert, not a reason to keep adding changes. After tests pass, review the diff to see what actually changed.
```

---

<!-- layout: statement -->
# Lesson slide 3
## Smells are clues, not verdicts

- Repeated conditions or deeply nested branches
- Long functions with several responsibilities
- Names that hide purpose; unexplained values such as `5` or `16`
- Ask: **What change is difficult, and what makes it difficult?**
- Choose one useful move: name a constant, simplify a condition, or extract a helper

???
A smell suggests possible friction, but it does not prove the code is defective. Some repetition may be clearer than a premature abstraction. Choose a move that makes the code easier to explain or safer to change.

---

<!-- layout: statement -->
# Lesson slide 4
## Tests make behaviour visible

- Find tests that describe the existing contract; add characterization tests where risky branches are uncovered.
- For a new rule, test the boundary and neighbouring cases: `$49`, `$50`, and a larger subtotal.
- Test interactions too: remote standard shipping and express shipping at the threshold.
- Prefer assertions at the level where the behaviour matters.

???
Tests are executable statements about behaviours you care about. A useful test suite covers both the important contract and combinations that could interact with a new rule. Tests can be incomplete, mistaken, or too tied to implementation details, so review their assumptions too.

---

<!-- layout: statement -->
# Lesson slide 5
## Keep cleanup distinct from behaviour change

| Activity | Intended result | Shipping example |
|---|---|---|
| Refactoring | Same behaviour, clearer structure | Name the standard fee constant |
| Feature work | Deliberately different behaviour | Standard shipping is free at `$50+` |
| Bug fix | Correct behaviour that was wrong | Make the `$50` boundary qualify |

**Useful sequence:** establish behaviour → make one structural change → test → add and verify the new rule.

???
Cleanup and feature work can happen in the same task, but separating them makes failures easier to diagnose. Be explicit about what should change and what should stay the same. A focused diff and focused tests help reviewers verify both.

---

<!-- layout: statement -->
# Lesson slide 6
## Worked example: state the contract

Assumptions: nonnegative whole-dollar subtotal; region is `local` or `remote`; `express` is Boolean.

| Delivery | Local | Remote |
|---|---:|---:|
| Standard below `$50` | `$5` | `$9` |
| Standard at or above `$50` | `$0` | `$4` surcharge remains |
| Express at `$50` | `$12` | `$16` |

The new rule applies to **standard** shipping only; remote adds `$4` independently.

???
These are the example's stated rules, not universal shipping policies. The boundary matters: standard shipping becomes free at exactly fifty, not only above it. Remote delivery still pays its surcharge, and express shipping is not made free.

---

<!-- layout: statement -->
# Lesson slide 7
## Make the rule easy to see

```python
STANDARD_SHIPPING = 5
EXPRESS_SHIPPING = 12
REMOTE_SURCHARGE = 4
FREE_STANDARD_THRESHOLD = 50


def shipping_fee(subtotal, region, express):
    base_fee = EXPRESS_SHIPPING if express else STANDARD_SHIPPING

    if not express and subtotal >= FREE_STANDARD_THRESHOLD:
        base_fee = 0

    if region == 'remote':
        base_fee += REMOTE_SURCHARGE

    return base_fee


Run the focused suite from the directory containing the module and tests:

text
python -m unittest -v test_shipping


???
Named constants give the numbers a business meaning. The free-shipping condition applies only to standard delivery, then the remote surcharge is added independently. The lesson's seven focused tests cover the existing combinations and the new rule's boundaries and interactions.
```

---

<!-- layout: statement -->
# Lesson slide 8
## What the safety net cannot decide

- A green suite covers only the behaviours its tests exercise.
- Compare expected values with the requirement or an agreed product contract.
- Unknown regions currently behave like local; that is not input validation.
- Use the simplest structure that clarifies today's rules; add indirection only when it solves a demonstrated problem.

???
The example assumes inputs meet its stated contract and does not define what an unknown region should mean. If that case matters, agree on a policy and test it as an explicit change. Review the diff as well as the test result.

---

<!-- layout: statement -->
# Lesson slide 9
## Common mistakes and practice

- Changing a rename, rewrite, and business rule all at once
- Testing only the happy path or assuming tests prove everything
- Over-abstracting before a real need appears
- Ignoring the diff after a green test run

**Practise:** add tests for local standard at `$0` and remote express at `$49`; decide and write down the policy for an unknown region before implementing it.

???
The practice cases use the example's existing assumptions, so write down expected fees before running the tests. For unknown regions, there is no required policy in this lesson. The important skill is to make the contract explicit rather than let a refactor decide accidentally.

---

<!-- layout: recap -->
# Lesson slide 10
## Refactor safely

1. Identify the behaviour that must remain and what is intentionally changing.
2. Use focused tests for existing behaviour, boundaries, and interactions.
3. Make one small structural move; run tests and inspect the diff.
4. Treat smells as clues, tests as evidence, and assumptions as things to state.

???
Refactoring improves structure while preserving behaviour; feature work intentionally changes behaviour. Small, reviewable steps make mistakes easier to find and changes easier to undo. A useful safety net combines meaningful tests, a clear requirement, and a careful diff review.
