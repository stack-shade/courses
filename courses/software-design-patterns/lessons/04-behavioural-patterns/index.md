---
title: "Behavioural Patterns: Choosing How Objects Collaborate"
slug: "04-behavioural-patterns"
number: 4
module: "behavioural-patterns"
summary: "Use behavioural patterns to make changing policies, requests, object lifecycles, algorithms, and traversal easier to understand."
objectives:
  - "Distinguish Strategy, Observer, Command, State, Template Method, and Iterator by the problem each addresses."
  - "Refactor a changing feature without adding abstractions that do not pay for themselves."
  - "Explain pattern trade-offs, assumptions, and edge cases in a code review."
prerequisites: []
estimatedMinutes: 20
status: "draft"
sources:
  - title: "Refactoring Guru Design Patterns"
    url: "https://refactoring.guru/design-patterns"
  - title: "GoF Design Patterns Reference"
    url: "https://refactoring.guru/design-patterns/catalog"
  - title: "Martin Fowler: Dependency Injection"
    url: "https://martinfowler.com/articles/injection.html"
---


## Why this matters

A checkout feature starts with one shipping option. A few weeks later, customers can choose standard or express delivery. Then the product team asks for shipment notifications, the support team needs to retry a failed operation, and a new order rule forbids dispatching a cancelled order.

A quick implementation may put all of this in one function: a chain of `if` statements, direct calls to email code, and checks of string statuses. That can work initially. As more variations arrive, however, unrelated decisions become tangled. A change to shipping prices might accidentally alter notification behaviour. A new status might be accepted in one code path and rejected in another.

Behavioural patterns describe common ways objects coordinate or choose what to do. They can make a feature easier to extend, test, and explain. They are not a checklist: a small conditional or ordinary function can be clearer than a pattern. The goal is to isolate a real source of change, not to make every interaction use an interface.

## Mental model

Ask what kind of change is causing friction:

- **A choice of behaviour:** Strategy makes interchangeable policies explicit.
- **A request that should be represented as data:** Command wraps an action so it can be queued, logged, retried, or sometimes undone.
- **A reaction to an event:** Observer lets interested listeners respond without the subject naming every listener.
- **A lifecycle with legal transitions:** State gives each state responsibility for the operations it permits.
- **A stable sequence of steps with variable details:** Template Method fixes the outline and lets subclasses supply selected steps.
- **A need to consume elements in order:** Iterator separates traversal from the collection’s representation.

These patterns address different questions. Strategy answers “which policy should run?” Command answers “what request was made?” State answers “what is legal now?” Observer answers “who should hear about this event?” A single feature may use several, but each should have a specific job.

```mermaid
flowchart LR
    Caller --> Context
    Context -->|delegates choice| Strategy
    Context -->|publishes event| Subject
    Subject --> ListenerA
    Subject --> ListenerB
    Strategy --> Result
```

The diagram shows two separate relationships. The context delegates a decision to one policy; the subject broadcasts an event to its listeners. A strategy normally returns a result to its caller. An observer normally reacts to something that has already happened.

## Choose behaviour at runtime: Strategy and Observer

**Strategy** packages a family of interchangeable algorithms behind a common contract. A checkout can ask a shipping policy for a fee without containing the details of standard and express pricing. The caller selects a policy, and the checkout delegates the calculation.

The contract should express what clients need, not every detail of each implementation. In Python, a `Protocol` can describe that contract without requiring a shared base class. The official [typing documentation](https://docs.python.org/3/library/typing.html#typing.Protocol) explains structural protocols: an object can satisfy the contract by providing the required members.

Use Strategy when behaviour varies independently and choosing or testing a policy matters. If there are only two stable cases and the conditional is short, a conditional may be simpler. A class per trivial formula creates navigation and naming costs without necessarily improving design.

**Observer** establishes a subject–listener relationship. The subject announces an event; registered listeners decide how to react. For example, an order can publish “shipped” while email and analytics listeners handle their own work. This reduces direct coupling between order logic and every interested component.

That decoupling does not define delivery guarantees. A simple in-process observer may call listeners synchronously, stop when one raises an exception, and lose notifications if the process stops. For durable delivery, retries, or cross-service communication, a message broker or transactional outbox may be more appropriate. Say which guarantee the feature requires.

The following animation shows a policy being selected and used; it is a conceptual trace, not a performance claim.

```json
{
  "type": "animation",
  "frames": [
    {"title": "Select", "description": "Checkout receives the chosen express policy.", "highlight": ["Checkout", "ExpressShipping"]},
    {"title": "Delegate", "description": "Checkout asks the policy to calculate the fee.", "highlight": ["Checkout", "ExpressShipping.fee"]},
    {"title": "Return", "description": "The resulting fee goes back to checkout.", "highlight": ["fee", "Checkout"]}
  ]
}
```

## Represent requests and lifecycles: Command and State

**Command** represents an operation as an object. A command can hold the data required to perform an action and expose operations such as `execute`. This is useful when a request needs to be stored, queued, audited, or handled by a common invoker. A user-interface undo stack is a familiar example.

Undo is not automatic. It works only when the command can reliably restore the relevant state, or when the system can perform a compensating action. Reverting a local shipping-fee edit is straightforward. Recalling an email already sent is not. For external effects, an “undo” may mean sending a correction rather than erasing history.

**State** represents an object’s lifecycle through state-specific behaviour. Instead of scattering checks such as `if status == "new"` throughout the code, an order’s current state can decide whether dispatch or cancellation is allowed. State is valuable when rules differ meaningfully by state and invalid transitions must be rejected consistently. If a status is only displayed and does not change behaviour, an enum and a few simple checks may be enough.

```mermaid
stateDiagram-v2
    [*] --> New
    New --> Shipped: dispatch
    New --> Cancelled: cancel
    Shipped --> [*]
    Cancelled --> [*]
```

Here, shipped and cancelled are terminal states for this example. A real product might allow returns or cancellation requests after dispatch, but those are different business rules and should be represented explicitly rather than assumed.

This animation separates an undoable local edit from a lifecycle transition.

```json
{
  "type": "animation",
  "frames": [
    {"title": "Edit", "description": "A command sets the shipping fee while the order is new.", "highlight": ["SetShippingCommand", "shipping_fee"]},
    {"title": "Undo", "description": "The command restores the previous fee.", "highlight": ["SetShippingCommand.undo", "shipping_fee"]},
    {"title": "Dispatch", "description": "The order state changes and a shipped event is published.", "highlight": ["NewOrder", "ShippedOrder", "listeners"]}
  ]
}
```

## Fix an algorithm or traversal: Template Method and Iterator

**Template Method** defines the outline of an algorithm in one method and delegates selected steps to subclasses. Imagine a data import that always reads rows, validates them, converts them, and reports results, while the conversion differs by file format. A base class can own that sequence and subclasses can supply conversion behaviour.

```python
class Importer:
    def run(self, rows):
        self.validate(rows)
        return [self.convert(row) for row in rows]

    def validate(self, rows):
        if not rows:
            raise ValueError("input is empty")

    def convert(self, row):
        raise NotImplementedError("subclass must convert rows")
```

This small sketch shows the fixed sequence; a concrete importer would implement `convert`. Template Method is a good fit when the sequence should stay consistent and inheritance is already a natural relationship. If steps vary independently, injected functions or composed objects can be easier to combine and test. Too many override hooks make it hard to know which algorithm actually runs.

**Iterator** provides a way to consume items one at a time without exposing how a collection stores them. Python’s iteration protocol is used by `for` loops, generators, and many standard-library objects. The [Python iterator documentation](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator) and [PEP 234](https://peps.python.org/pep-0234/) describe the protocol.

A generator can stream matching events instead of building a second list:

```python
def events_after(events, after_id):
    for event in events:
        if event.id > after_id:
            yield event
```

This assumes `event.id` exists and that comparing it with `after_id` is valid. It does not assume the events are sorted: it returns every matching event in the input’s original order. If the caller needs only the first later event, or if IDs are not comparable, the contract should say so and the implementation should change accordingly. Iteration can reduce intermediate storage, but a generator is not automatically faster; choose it for a useful streaming or lazy-consumption contract.

## Refactor a feature with restraint

Refactor from observed change, not from a list of pattern names. First locate the decisions that change for different reasons. Then choose the smallest design that keeps those decisions understandable.

| Change or problem | Possible design | Simpler alternative to consider |
|---|---|---|
| Shipping rules vary independently | Strategy | A short conditional for a tiny, stable set |
| Several components react to order events | Observer | One direct function call for one fixed recipient |
| Requests need queuing or undo | Command | A plain function call |
| Operations depend on lifecycle state | State | An enum with a small number of clear checks |
| Algorithm outline is fixed; steps vary | Template Method | A function with injected callbacks |
| Consumers need sequential access | Iterator | Return a list when the data is small and already materialized |

A practical refactor might proceed in stages: add tests around the current checkout behaviour; extract shipping calculation into a function; introduce a policy interface only when there are multiple policies or a clear need to substitute them; publish a shipment event only when there are multiple independent reactions; then model order states if lifecycle rules are being duplicated or inconsistently enforced.

```mermaid
flowchart TD
    A[Find a repeated change or rule] --> B{What varies?}
    B -->|Policy choice| C[Consider Strategy]
    B -->|Request handling| D[Consider Command]
    B -->|Legal lifecycle actions| E[Consider State]
    B -->|Independent reactions| F[Consider Observer]
    B -->|Algorithm steps| G[Consider Template Method]
    B -->|Sequential consumption| H[Consider Iterator]
    C --> I{Is the abstraction clearer than a function or conditional?}
    D --> I
    E --> I
    F --> I
    G --> I
    H --> I
    I -->|No| J[Keep the simpler design]
    I -->|Yes| K[Add tests and introduce the pattern]
```

The decision is not permanent. A simple implementation can be refactored when a second real variation appears. This avoids guessing at future requirements while still leaving room to improve the design.

## Worked example

We will refactor a small order feature. The assumptions are deliberately narrow:

1. A new order can be dispatched or cancelled; shipped and cancelled orders cannot transition further.
2. Standard and express shipping are selected by the caller.
3. A fee edit is local and reversible before dispatch.
4. Dispatch publishes a synchronous event to in-process listeners.
5. This teaching example uses floating-point values for brevity. Production money calculations should use `Decimal` or integer minor units; Python’s [`decimal`](https://docs.python.org/3/library/decimal.html) documentation describes decimal arithmetic.

Save the following as `order_patterns.py`. The `Protocol` describes what a shipping strategy must provide. The state objects own transition rules. A command owns a reversible fee edit, and the order publishes a notification after dispatch.

```python
from typing import Callable, List, Protocol


class ShippingPolicy(Protocol):
    def fee(self, subtotal: float) -> float:
        ...


class StandardShipping:
    def fee(self, subtotal: float) -> float:
        return 5.0


class ExpressShipping:
    def fee(self, subtotal: float) -> float:
        return 12.0


class OrderState:
    name = "unknown"

    def dispatch(self):
        raise RuntimeError(f"cannot dispatch from {self.name}")

    def cancel(self):
        raise RuntimeError(f"cannot cancel from {self.name}")


class NewOrder(OrderState):
    name = "new"

    def dispatch(self):
        return ShippedOrder()

    def cancel(self):
        return CancelledOrder()


class ShippedOrder(OrderState):
    name = "shipped"


class CancelledOrder(OrderState):
    name = "cancelled"


class Order:
    def __init__(self, order_id: str, subtotal: float):
        self.order_id = order_id
        self.subtotal = subtotal
        self.shipping_fee = 0.0
        self.state = NewOrder()
        self.listeners: List[Callable[[str, "Order"], None]] = []

    def subscribe(self, listener: Callable[[str, "Order"], None]):
        self.listeners.append(listener)

    def dispatch(self):
        self.state = self.state.dispatch()
        for listener in tuple(self.listeners):
            listener(self.state.name, self)


class SetShippingCommand:
    def __init__(self, order: Order, policy: ShippingPolicy):
        self.order = order
        self.policy = policy
        self.previous_fee = 0.0
        self.executed = False

    def execute(self):
        if self.executed:
            raise RuntimeError("command is already executed")
        if self.order.state.name != "new":
            raise RuntimeError("shipping can only be edited on a new order")
        self.previous_fee = self.order.shipping_fee
        self.order.shipping_fee = self.policy.fee(self.order.subtotal)
        self.executed = True

    def undo(self):
        if not self.executed:
            raise RuntimeError("command has not been executed")
        self.order.shipping_fee = self.previous_fee
        self.executed = False


order = Order("A-17", 40.0)
order.subscribe(
    lambda event, current: print(f"email: {event} order {current.order_id}")
)

command = SetShippingCommand(order, ExpressShipping())
command.execute()
print(f"shipping: ${order.shipping_fee:.2f}")

command.undo()
print(f"after undo: ${order.shipping_fee:.2f}")

command.execute()
order.dispatch()
print(f"state: {order.state.name}")
```

Run it with:

```text
python3 order_patterns.py
```

Expected output:

```text
shipping: $12.00
after undo: $0.00
email: shipped order A-17
state: shipped
```

Read the example in sequence. First, the caller selects `ExpressShipping`; the order does not need to know the pricing formula. Second, `SetShippingCommand` records the old fee, applies the policy, and can restore the old value. Third, `dispatch` asks the current state for its next state. Finally, the order notifies a snapshot of its listeners. Taking a snapshot means changes to the listener list during notification affect a later event, not this iteration.

There are important limits. The command checks the order state when it executes, but the example has no concurrency control; another thread could change the order between checks and updates. The listener call is synchronous, and an exception from a listener propagates after the state has changed. A production system must decide whether listener failures should stop dispatch, be recorded, or be retried through a durable mechanism. The example also has no persistence, payment, inventory, or authorization rules.

## Trade-offs and failure modes

Patterns move complexity rather than remove it. Strategy adds a contract and multiple policy objects, but keeps pricing choices out of checkout. Observer reduces direct dependencies, but makes the flow less visible: a reader must discover who subscribes and

## Common mistakes

- Applying strategy and observer without checking its assumptions.
- Testing only the happy path.
- Adding abstraction before a real requirement needs it.
- Leaving errors difficult to inspect or recover from.

## In an interview

Restate the problem and constraints first. Explain a simple baseline, then show how the module's main technique improves correctness, clarity, or reliability. Trace a small example and discuss boundary cases. Finish by explaining the trade-off you would monitor in production.

## Practice

1. Explain strategy and observer and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply strategy and observer with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [Refactoring Guru Design Patterns](https://refactoring.guru/design-patterns)
- [GoF Design Patterns Reference](https://refactoring.guru/design-patterns/catalog)
- [Martin Fowler: Dependency Injection](https://martinfowler.com/articles/injection.html)
