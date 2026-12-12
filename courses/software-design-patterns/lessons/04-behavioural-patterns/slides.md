<!-- layout: title -->
# Behavioural Patterns
## Choosing how objects collaborate

- Select a pattern by the source of change—not by checklist
- Strategy · Observer · Command · State · Template Method · Iterator

???
Behavioural patterns help organize how objects choose actions, represent requests, react to events, and manage sequences. The goal is to isolate a real source of change, not to apply a pattern everywhere.

---

<!-- layout: statement -->
# Start with the change

- Choice of policy → **Strategy**
- Request represented as data → **Command**
- Reaction to an event → **Observer**
- Legal lifecycle actions → **State**
- Stable algorithm outline with variable steps → **Template Method**
- Sequential consumption → **Iterator**

???
Ask what kind of change is causing friction before choosing a pattern. These patterns answer different questions, even when they appear in the same feature. A simple function or conditional may still be the clearest design.

---

<!-- layout: statement -->
# Strategy: delegate a changing policy

- Checkout asks the selected shipping policy to calculate a fee.
- Standard and express policies share a small contract, such as `fee(subtotal)`.
- In Python, a `Protocol` can describe that contract structurally.
- Use it when behaviour varies independently; a short, stable conditional may be simpler.

???
Strategy makes interchangeable algorithms explicit and keeps their details out of the caller. The caller selects a policy, then delegates the calculation. Avoid adding a class for every trivial formula unless the abstraction makes substitution or testing clearer.

---

<!-- layout: statement -->
# Observer: react to an event

- An order publishes “shipped”; email and analytics listeners handle their own reactions.
- The subject need not name every interested component.
- A simple in-process observer may be synchronous; a listener exception can interrupt notification.
- Durable delivery, retries, or cross-service communication may need a broker or transactional outbox.

???
Observer reduces direct coupling between the event source and its listeners. It does not define delivery guarantees: a process can stop before a notification is handled. Choose the mechanism according to the reliability the feature requires.

---

<!-- layout: statement -->
# Command records a request; State governs what is legal

- **Command** wraps an operation so it can be stored, queued, audited, or sometimes undone.
- **State** makes lifecycle rules consistent: this example permits dispatch or cancellation only from `New`.
- Undo must restore state or perform a compensating action; it is not automatic.

```mermaid
stateDiagram-v2
    [*] --> New
    New --> Shipped: dispatch
    New --> Cancelled: cancel
    Shipped --> [*]
    Cancelled --> [*]


```
???
The diagram shows the example order lifecycle, where shipped and cancelled are terminal states. State is useful when operations differ meaningfully by lifecycle stage; an enum and a few clear checks may be enough for simpler rules. A command can undo a local fee edit, but it cannot erase an email that has already been sent.

---

<!-- layout: statement -->
# Template Method and Iterator

| Pattern | Problem it addresses | Keep in mind |
|---|---|---|
| **Template Method** | A stable algorithm outline with selected steps supplied by subclasses | Prefer composition or injected functions when steps vary independently. |
| **Iterator** | Consume elements in order without exposing collection storage | A generator can stream results, but is not automatically faster. |

- An importer might always read, validate, convert, and report, while conversion varies.
- `events_after` can yield every matching event in input order; it does not assume IDs are sorted.

???
Template Method works best when the sequence should stay consistent and inheritance is a natural fit. Iterator separates traversal from the collection’s representation. State the assumptions of a traversal, including whether values are comparable and what ordering it preserves.

---

<!-- layout: statement -->
# Worked example: order checkout

- Select `ExpressShipping` for a `$40.00` subtotal → `$12.00` shipping fee.
- `SetShippingCommand` remembers the previous fee and can restore it before dispatch.
- Dispatch changes the order from new to shipped, then notifies an in-process listener.

Run the complete example saved as `order_patterns.py`:

text
python3 order_patterns.py


Expected output:

text
shipping: $12.00
after undo: $0.00
email: shipped order A-17
state: shipped


???
The example combines Strategy for shipping fees, Command for a reversible local edit, State for order transitions, and Observer for the shipped notification. Its listener calls are synchronous, and a listener exception propagates after the state changes. The example has no persistence or concurrency control.

---

<!-- layout: statement -->
# Compare patterns with simpler alternatives

| Change or problem | Possible design | Simpler alternative to consider |
|---|---|---|
| Shipping rules vary | Strategy | Short conditional for a tiny, stable set |
| Several components react to events | Observer | Direct call to one fixed recipient |
| Requests need queuing or undo | Command | Plain function call |
| Operations depend on lifecycle | State | Enum with a few clear checks |
| Algorithm outline is fixed | Template Method | Function with injected callbacks |
| Consumers need sequential access | Iterator | Return a small, already-materialized list |

???
A pattern moves complexity rather than removing it. Compare the abstraction with the simplest design that meets the feature’s actual needs. The simpler option can be refactored later when a real variation appears.

---

<!-- layout: statement -->
# Trade-offs and common mistakes

- Treating Observer as a guarantee of durable delivery or retries
- Assuming Command automatically reverses external side effects
- Creating state classes when a status is only displayed
- Assuming an unsorted input becomes sorted through iteration
- Choosing a generator for presumed speed rather than a useful lazy contract
- Using floating-point values for production money instead of `Decimal` or integer minor units

???
Patterns add contracts, objects, and indirection, so use them only when that complexity pays for itself. Make assumptions and failure behaviour visible, especially around listener errors, reversibility, and lifecycle rules. For production money calculations, use decimal arithmetic or integer minor units rather than the teaching example’s floating-point values.

---

<!-- layout: statement -->
# Practise: refactor only where needed

1. Add tests around the current checkout behaviour.
2. Extract shipping calculation into a function.
3. Introduce Strategy when multiple policies or a clear substitution need appears.
4. Add Observer when multiple independent reactions need the event.
5. Model order states when lifecycle rules are duplicated or inconsistently enforced.

???
Start from observed change rather than from a list of pattern names. For each step, explain what becomes easier to change or test, and what new complexity the design introduces. Practise defending a simpler alternative when it is sufficient.

---

<!-- layout: recap -->
# Match the pattern to the collaboration problem

- **Strategy** chooses a policy; **Observer** reacts to an event.
- **Command** represents a request; **State** governs legal lifecycle actions.
- **Template Method** fixes an algorithm outline; **Iterator** supports sequential consumption.
- Prefer a function, conditional, enum, or list when it communicates the design more clearly.

???
The key is to identify what varies and choose the smallest design that keeps that change understandable. In code review, explain the pattern’s job, its assumptions, and its trade-offs. Practise by refactoring one real feature incrementally and testing each step.
