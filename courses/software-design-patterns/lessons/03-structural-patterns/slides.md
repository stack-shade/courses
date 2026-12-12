<!-- layout: title -->
# Structural Patterns
## Adapt, wrap, compose, and separate

**Software Design Patterns · Lesson 3**

???
Structural patterns organize relationships between objects so changes stay easier to isolate. We will focus on the problem each pattern addresses, not just its class structure. The goal is to choose the smallest design that makes a real boundary clear.

---

<!-- layout: statement -->
# Start with the relationship

- **Connect:** Adapter translates between interfaces.
- **Simplify:** Facade gives callers a smaller entry point.
- **Wrap:** Decorator adds behavior; proxy mediates access.
- **Group:** Composite gives leaves and groups a shared operation.
- **Separate:** Bridge lets two dimensions vary independently.

???
These patterns often share a shape: an object holds another object and delegates work. Their intent is a more reliable way to distinguish them than their class diagrams. Ask which relationship is making the code hard to change, then choose a structure that addresses it.

---

<!-- layout: statement -->
# One possible shipping integration

```mermaid
flowchart LR
    Checkout --> Facade[Shipping facade]
    Facade --> Composite[Quote composite]
    Composite --> Audit[Audit decorator]
    Audit --> Proxy[Weight-limit proxy]
    Proxy --> Adapter[Carrier adapter]
    Adapter --> Legacy[Legacy carrier]
    Composite --> Local[Local rate source]


*An example arrangement—not a required stack.*

???
The adapter keeps the legacy carrier's interface and field names at the boundary. The composite groups quote sources, while the facade offers checkout one entry point. Each layer is worthwhile only if it represents a responsibility you can explain and test separately.
```

---

<!-- layout: statement -->
# Adapter or facade?

| Pattern | Main purpose | Shipping responsibility |
|---|---|---|
| **Adapter** | Translate an interface | Map a carrier dictionary to a typed `Quote` |
| **Facade** | Simplify subsystem use | Collect quotes, select one, and return a result |

**Keep translation with the adapter. Keep the facade focused on its workflow.**

???
Use an adapter when the caller's expected contract differs from a dependency's contract. Use a facade when callers should not coordinate several subsystem steps themselves. A facade may coordinate components, but it should not become a home for every business rule.

---

<!-- layout: statement -->
# Decorator or proxy?

| Pattern | Intent | Example |
|---|---|---|
| **Decorator** | Add behavior while preserving normal use | Record the number of quotes returned |
| **Proxy** | Control or mediate access | Reject an unsupported weight before forwarding |

**Order matters:** audit outside validation can observe rejected requests.

???
A decorator and a proxy can have nearly identical delegation structures. Name the intent: adding a responsibility points to a decorator, while standing in the way of access to enforce a boundary points to a proxy. Decide wrapper order deliberately when logging, validation, or other behavior depends on it.

---

<!-- layout: statement -->
# Composite and bridge

**Composite — treat leaves and groups uniformly**
- A quote source returns quotes.
- A quote composite asks child sources and combines results.
- Useful when callers need the same operation on a group and an individual.

**Bridge — separate two changing dimensions**
- A report provides the abstraction; a renderer provides the implementation.
- A report can use text or JSON without each report type implementing each format.

???
A composite is most useful when the domain is naturally tree-shaped or callers need uniform operations on individual objects and groups. If there are always exactly two sources, a list and loop may be clearer. A bridge pays off when both sides genuinely vary; otherwise, a simple formatting function may be easier to maintain.

---

<!-- layout: statement -->
# Follow a quote request

1. Checkout calls the shipping facade.
2. The composite asks each source for quotes.
3. The proxy checks weight; the adapter translates the carrier response.
4. The facade selects a quote, then a report and renderer produce the output.

???
This sequence shows how responsibilities can be divided across the integration. Real implementations can differ in call order and error handling. In particular, decide whether a failed source should fail the whole operation or whether other sources can still provide useful results.

---

<!-- layout: statement -->
# Runnable example: adapt, group, select

Save as `structural_demo.py` and run with `python3 structural_demo.py`.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Quote:
    carrier: str
    price_cents: int

class LegacyCarrier:
    def fetch_quote(self, weight_grams: int) -> dict:
        return {'provider_name': 'Acme', 'amount_cents': 725}

class CarrierAdapter:
    def __init__(self, legacy: LegacyCarrier):
        self.legacy = legacy

    def quotes(self, weight_grams: int) -> list[Quote]:
        data = self.legacy.fetch_quote(weight_grams)
        return [Quote(str(data['provider_name']), int(data['amount_cents']))]

class LocalRateSource:
    def quotes(self, weight_grams: int) -> list[Quote]:
        return [Quote('Local', 800)]

class QuoteComposite:
    def __init__(self, sources):
        self.sources = sources

    def quotes(self, weight_grams: int) -> list[Quote]:
        return [q for source in self.sources for q in source.quotes(weight_grams)]

class ShippingFacade:
    def __init__(self, source: QuoteComposite):
        self.source = source

    def quote(self, weight_grams: int) -> str:
        quotes = self.source.quotes(weight_grams)
        if not quotes:
            raise LookupError('no shipping quotes available')
        best = min(quotes, key=lambda q: q.price_cents)
        return f'{best.carrier}: {best.price_cents} cents'

sources = QuoteComposite([CarrierAdapter(LegacyCarrier()), LocalRateSource()])
print(ShippingFacade(sources).quote(1200))


**Output:** `Acme: 725 cents`

???
This compact example is runnable on Python 3.10 or newer and uses only the standard library. The adapter translates the legacy response, the composite combines source results, and the facade selects the cheapest quote. It leaves out wrappers and rendering to keep the example focused.
```

---

<!-- layout: statement -->
# Trade-offs and common mistakes

- Every wrapper adds an object to understand, construct, and test.
- Check boundary data and define how malformed values and carrier errors are handled.
- Decide whether one child failure should fail the operation or allow partial results.
- Do not use a composite as a performance feature or a bridge when only one side varies.
- Avoid turning the facade into a catch-all for translation, validation, and presentation.

???
Patterns organize complexity; they do not remove it. A tiny, stable conversion may be clearer as a function than as an adapter class, and a direct loop may be clearer than a composite. Make policies such as input limits and partial failures explicit rather than assuming a pattern decides them for you.

---

<!-- layout: recap -->
# Choose the smallest clear structure

- **Adapter:** translate an incompatible contract.
- **Facade:** simplify a subsystem workflow.
- **Decorator / proxy:** add behavior / mediate access.
- **Composite:** use one operation on leaves and groups.
- **Bridge:** let two independently changing sides vary.

**Practise:** name the changing parts, sketch their contracts, then compare the pattern with a simpler alternative.

???
In an interview or code review, explain the contract the client needs and where translation belongs. For wrappers, state both their shared structure and their different intent; for a bridge, name the two axes that should vary independently. Close by explaining the trade-off and when a simpler design would be enough.
