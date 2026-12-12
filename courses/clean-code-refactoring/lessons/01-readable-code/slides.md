<!-- layout: title -->
# Readable code
## Names, boundaries, and safe simplification

Clean Code & Refactoring · Lesson 1 · 25 minutes

???
Readable code makes important decisions easier to find and behavior easier to check. We will improve a small order-total function while keeping its rules visible.

---

<!-- layout: statement -->
# Readability lowers the cost of guessing

- What does each value represent?
- What job does this function own?
- Which rule runs first—and why?
- What does an error tell the caller?

???
Short names and mixed responsibilities make readers reconstruct the author’s intent. Clear names and a straightforward sequence help teammates review behavior and make changes with less guesswork.

---

<!-- layout: statement -->
# A reader’s path through the code

```mermaid
flowchart LR
    A[Input data] --> B[Names reveal meaning]
    B --> C[Functions show responsibility]
    C --> D[Control flow shows decisions]
    D --> E[Result or clear error]


???
Readability is the path from a question about the code to an answer. Tests support that path by checking behavior we intend to preserve, though they cannot prove every possible input is handled correctly.
```

---

<!-- layout: statement -->
# Names and boundaries

- Name a value for its role: `subtotal`, not `amount`.
- Name a function for its promise: `calculate_order_total`, not `process_order`.
- Use keyword-only flags to make choices visible: `is_member=True`.
- Split at meaningful rules or responsibilities—not at every line.

???
Short loop names can work when their meaning is obvious nearby, but abbreviations become costly across a whole function. A useful helper clarifies a concept, removes meaningful duplication, or creates a test seam; extracting an obvious line may add needless indirection.

---

<!-- layout: statement -->
# Control flow and errors

| Make the route clear | Make failure useful |
| --- | --- |
| Handle exceptional cases early when that reduces nesting. | Use an error that identifies the problem and lets the caller respond. |
| Keep rule order explicit. | Use `ValueError` for an unacceptable value; a missing mapping key naturally raises `KeyError`. |
| Test before moving order-sensitive logic. | Avoid broad catches that hide useful information. |

???
In the order example, the member discount is applied before checking the order-discount threshold. Reordering those steps changes the pricing policy, so capture the expected behavior before refactoring.

---

<!-- layout: statement -->
# Comments, duplication, and cohesion

- Comment on a surprising rule or constraint—not a line that already says what it does.
- Treat similar code as a signal to investigate, not an automatic extraction request.
- Extract repeated logic when it represents the same rule and should change together.
- Keep responsibilities cohesive; split work that has independent reasons to change.

???
A comment that repeats the next line adds little and can become stale. A named value such as `delivery_fee` may communicate meaning more directly, but a constant or helper is worthwhile only when it clarifies a real concept or policy.

---

<!-- layout: statement -->
# Worked example: make the rules visible

```python
from decimal import Decimal

def calculate_total(items, *, is_member=False, express=False):
    subtotal = Decimal('0.00')
    for item in items:
        price = item['price']
        quantity = item['quantity']
        if not isinstance(price, Decimal) or not price.is_finite() or price < 0:
            raise ValueError('price must be a finite, non-negative Decimal')
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError('quantity must be a positive integer')
        subtotal += price * quantity

    member_discount = subtotal * Decimal('0.10') if is_member else Decimal('0.00')
    discounted_subtotal = subtotal - member_discount
    order_discount = Decimal('5.00') if discounted_subtotal > Decimal('100.00') else Decimal('0.00')
    delivery_fee = Decimal('12.00') if express else Decimal('0.00')
    return discounted_subtotal - order_discount + delivery_fee


???
The names show the stages, and the keyword-only flags make calls clearer. The policy is explicit: apply the member discount, subtract five dollars only when the discounted subtotal is strictly greater than one hundred, then add the express fee. Prices are expected as `Decimal` values, for example `Decimal('24.50')`.
```

---

<!-- layout: statement -->
# Refactor in small, test-backed steps

1. Record the behavior that should stay the same.
2. Make one structural change.
3. Run focused tests and the project test suite.
4. Review the names, structure, and diff.

```bash
python -m unittest -q >/dev/null && printf 'tests passed\n'


???
The example tests cover important interactions, an invalid quantity, and the chosen empty-order behavior. A passing test suite is useful evidence, not proof of every possible case; agree on uncertain product rules and add tests for them.
```

---

<!-- layout: statement -->
# Trade-offs and common mistakes

- More functions do not automatically mean clearer code.
- Similar-looking code may have different reasons to change.
- Reordering conditions can change behavior.
- Broad exception handling can conceal failures.
- A refactor can accidentally become a policy change.

???
Add an abstraction when it names a meaningful operation or a useful boundary, not merely to make a function shorter. When changing behavior is necessary, separate that policy change from structural cleanup where possible so review and rollback are easier.

---

<!-- layout: recap -->
# Make the next change easier

- Name values and functions for their meaning and purpose.
- Keep responsibilities focused and control flow easy to follow.
- Explain surprising rules; avoid noisy or stale comments.
- Refactor one step at a time and check behavior with tests.

**Practise:** What should happen when the discounted subtotal is exactly $100?

???
The order discount applies only when the discounted subtotal is strictly greater than one hundred, so exactly one hundred does not qualify. In an interview or code review, explain the behavior you believe the code implements, call out uncertainty, and describe how tests will protect a small change.
