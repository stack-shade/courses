---
title: "Structural Patterns: Adapt, Wrap, Compose, and Separate"
slug: "03-structural-patterns"
number: 3
module: "structural-patterns"
summary: "Use structural patterns to connect incompatible interfaces, simplify subsystems, add controlled behavior, and keep changing design dimensions independent."
objectives:
  - "Choose between an adapter and a facade."
  - "Explain how decorators and proxies differ in intent."
  - "Apply a composite to uniform operations over individual objects and groups."
  - "Use a bridge to vary an abstraction independently from its implementation."
  - "Compose patterns only where they clarify a real integration problem."
prerequisites: []
estimatedMinutes: 15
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

Your checkout service needs a shipping quote. The old carrier library exposes `fetch_quote(weight_grams)` and returns a dictionary with unfamiliar field names. Your application expects a `quotes(weight_grams)` operation that returns typed quote objects. Meanwhile, a second carrier may be added, requests need basic auditing, and the checkout caller should not have to coordinate all those details.

You could change the checkout service to understand every carrier, logging rule, and output format. That works briefly, but each new integration spreads more knowledge through the code. Changes become harder to isolate and tests need to recreate more of the system.

Structural patterns help organize relationships between objects. They do not make complexity disappear: they give it a boundary. An adapter translates one interface into another. A facade offers a simpler entry point. A decorator and a proxy wrap an object for different reasons. A composite treats a group like one object. A bridge keeps two dimensions of change apart.

The useful question is not “Which pattern can I apply?” It is “Which relationship is making this code hard to change?” Start with that relationship, then choose the smallest structure that addresses it.

## Mental model

Think of structural patterns as ways to connect, wrap, group, or separate objects:

- **Connect:** An adapter translates between interfaces.
- **Simplify:** A facade hides subsystem coordination behind a smaller API.
- **Wrap:** A decorator adds behavior; a proxy controls access or mediation.
- **Group:** A composite lets callers use a tree of objects through a shared interface.
- **Separate:** A bridge connects two independently varying hierarchies through composition.

These patterns often share a shape: one object holds another and delegates work. The intent distinguishes them more reliably than the class diagram does. A useful design makes that intent clear in names and contracts.

```mermaid
flowchart LR
    Client --> Facade[Shipping facade]
    Facade --> Composite[Quote composite]
    Composite --> Audit[Audit decorator]
    Audit --> Proxy[Weight-limit proxy]
    Proxy --> Adapter[Carrier adapter]
    Adapter --> Legacy[Legacy carrier]
    Composite --> Local[Local rate source]
```

This is one possible arrangement, not a required stack. A small system may need only an adapter and a direct call. Add layers when they represent responsibilities you can explain and test separately.

## Adapter and facade

An **adapter** makes one interface usable where another is expected. It translates names, argument shapes, units, or return values. The caller depends on the application’s expected contract, not on the legacy library’s details.

For the shipping example, the adapter can map `fetch_quote` to `quotes`, rename `provider_name` to `carrier`, and turn the dictionary into a `Quote`. Keep translation here: if field-name knowledge leaks into the facade and user interface, the boundary is incomplete.

A **facade** provides a simpler interface to a subsystem. It may coordinate several components, but it does not necessarily translate one incompatible interface. The shipping facade can ask sources for quotes, choose one, handle the no-quote case, and return a formatted result. The caller makes one request instead of knowing the subsystem’s sequence.

| Pattern | Main purpose | Example responsibility |
|---|---|---|
| Adapter | Translate an interface | Convert a carrier’s dictionary to `Quote` |
| Facade | Simplify subsystem use | Collect and select quotes for checkout |

A facade should not become a new home for every business rule. Put carrier-specific translation in adapters and reusable validation in an appropriate boundary. Keep the facade focused on the workflow it exposes.

## Decorator and proxy

A **decorator** wraps an object that has the same usable interface and adds behavior before or after delegation. Several decorators can be stacked. An audit decorator might record how many quotes a source returned, then pass those quotes through unchanged.

A **proxy** also stands in for an object, but its intent is to control or mediate access. It might validate a request before forwarding it, restrict access, or represent a remote resource. In this example, a weight-limit proxy rejects unsupported weights before contacting the wrapped source.

The structures can look almost identical. Ask what the wrapper promises: “add a responsibility while preserving normal use” points to a decorator; “stand in the way of access to enforce a boundary” points to a proxy. These names describe intent, not a guarantee that every implementation will match one textbook diagram.

```mermaid
flowchart LR
  A[Adapter and facade] --> B
  B[Decorator and proxy] --> C
  C[Composite and bridge] --> D
  D[Compose a flexible integration]
```

One practical detail: wrapper order affects behavior. If auditing wraps validation, rejected requests can be observed by the audit layer; if validation wraps auditing, they may not be. Decide deliberately, and test the order when it matters.

## Composite and bridge

A **composite** organizes individual objects and groups behind the same interface. A quote-source leaf returns quotes; a quote composite asks several child sources and combines their results. The caller can query the group without knowing whether it contains one source or many.

This is most useful when the domain is naturally tree-shaped: folders and files, UI components, or groups of sources. If there are always exactly two sources and no need to treat them uniformly, a plain list and loop may be clearer than a composite class.

A **bridge** separates an abstraction from an implementation so both can vary independently. In the example, quote reports are the abstraction; renderers are the implementation side. A detailed report can use a text renderer or a JSON renderer without each report type having to implement each output format.

```mermaid
flowchart LR
  A[Adapter and facade] --> B
  B[Decorator and proxy] --> C
  C[Composite and bridge] --> D
  D[Compose a flexible integration]
```

A renderer parameter can also be described as a strategy in a design review. The bridge emphasis is on maintaining two sides that can grow independently; the strategy emphasis is on choosing an algorithm. Patterns overlap in structure, so explain the variation your design needs rather than arguing over labels.

## Compose a flexible integration

Compose patterns around real boundaries, not around a checklist. In this example, the adapter isolates the legacy carrier, the proxy rejects unsupported requests, the decorator audits results, and the composite groups sources. The facade gives checkout one entry point. The report and renderer form a bridge between report types and output formats.

```json
{
  "title": "A quote request through the integration",
  "frames": [
    {"step": 1, "caption": "Checkout calls the facade."},
    {"step": 2, "caption": "The composite asks each source for quotes."},
    {"step": 3, "caption": "The proxy checks weight; the adapter translates the carrier response."},
    {"step": 4, "caption": "The facade selects a quote and asks the report to render it."}
  ]
}
```

The animation is a compact sequence, not an execution trace: real implementations can differ in call order and error handling. The example below assumes the legacy carrier accepts whole grams and returns prices in cents. It also assumes Python 3.10 or newer.

## Worked example

Save this as `structural_demo.py`. It uses only the Python standard library. `QuoteSource` and `Renderer` describe the contracts; the concrete objects provide the behavior.

```python
from dataclasses import dataclass
import json
from typing import Protocol


@dataclass(frozen=True)
class Quote:
    carrier: str
    price_cents: int
    weight_grams: int


class QuoteSource(Protocol):
    def quotes(self, weight_grams: int) -> list[Quote]:
        ...


class LegacyCarrier:
    def fetch_quote(self, weight_grams: int) -> dict[str, object]:
        return {"provider_name": "Acme", "amount_cents": 725}


class LegacyAdapter:
    def __init__(self, legacy: LegacyCarrier) -> None:
        self.legacy = legacy

    def quotes(self, weight_grams: int) -> list[Quote]:
        result = self.legacy.fetch_quote(weight_grams)
        return [Quote(
            carrier=str(result["provider_name"]),
            price_cents=int(result["amount_cents"]),
            weight_grams=weight_grams,
        )]


class FlatRateSource:
    def quotes(self, weight_grams: int) -> list[Quote]:
        return [Quote("Local", 800, weight_grams)]


class WeightLimitProxy:
    def __init__(self, source: QuoteSource) -> None:
        self.source = source

    def quotes(self, weight_grams: int) -> list[Quote]:
        if not 1 <= weight_grams <= 30_000:
            raise ValueError("weight must be between 1 and 30000 grams")
        return self.source.quotes(weight_grams)


class AuditDecorator:
    def __init__(self, source: QuoteSource) -> None:
        self.source = source

    def quotes(self, weight_grams: int) -> list[Quote]:
        result = self.source.quotes(weight_grams)
        print(f"audit: received {len(result)} quotes")
        return result


class QuoteComposite:
    def __init__(self, sources: list[QuoteSource]) -> None:
        self.sources = sources

    def quotes(self, weight_grams: int) -> list[Quote]:
        return [
            quote
            for source in self.sources
            for quote in source.quotes(weight_grams)
        ]


class Renderer(Protocol):
    def render(self, title: str, fields: dict[str, str | int]) -> str:
        ...


class TextRenderer:
    def render(self, title: str, fields: dict[str, str | int]) -> str:
        lines = [title]
        lines.extend(f"{key}: {value}" for key, value in fields.items())
        return "\n".join(lines)


class JsonRenderer:
    def render(self, title: str, fields: dict[str, str | int]) -> str:
        return json.dumps({"title": title, **fields}, sort_keys=True)


class QuoteReport:
    def __init__(self, renderer: Renderer) -> None:
        self.renderer = renderer

    def render(self, quote: Quote) -> str:
        fields = {
            "carrier": quote.carrier,
            "price_cents": quote.price_cents,
            "weight_grams": quote.weight_grams,
        }
        return self.renderer.render("Shipping quote", fields)


class DetailedQuoteReport(QuoteReport):
    def render(self, quote: Quote) -> str:
        fields = {
            "carrier": quote.carrier,
            "price_cents": quote.price_cents,
            "weight_grams": quote.weight_grams,
        }
        return self.renderer.render("Detailed shipping quote", fields)


class ShippingFacade:
    def __init__(self, source: QuoteSource, report: QuoteReport) -> None:
        self.source = source
        self.report = report

    def quote(self, weight_grams: int) -> str:
        quotes = self.source.quotes(weight_grams)
        if not quotes:
            raise LookupError("no shipping quotes available")
        best = min(quotes, key=lambda quote: quote.price_cents)
        return self.report.render(best)


sources = QuoteComposite([
    AuditDecorator(WeightLimitProxy(LegacyAdapter(LegacyCarrier()))),
    WeightLimitProxy(FlatRateSource()),
])

text_checkout = ShippingFacade(sources, QuoteReport(TextRenderer()))
print(text_checkout.quote(1200))

json_checkout = ShippingFacade(sources, DetailedQuoteReport(JsonRenderer()))
print(json_checkout.quote(1200))
```

Run it:

```text
python3 structural_demo.py
```

Expected output:

```text
audit: received 1 quotes
audit: received 2 quotes
Shipping quote
carrier: Acme
price_cents: 725
weight_grams: 1200
audit: received 1 quotes
audit: received 2 quotes
{"carrier": "Acme", "price_cents": 725, "title": "Detailed shipping quote", "weight_grams": 1200}
```

The two audit lines per request are intentional: one decorator wraps the carrier source and the composite also queries a local source. The facade selects the cheaper of the two returned quotes. The second call reuses the same source but changes the report and renderer, showing the two output dimensions can vary separately.

## Trade-offs and failure modes

Every wrapper is another object to understand, construct, and test. A direct function that converts one dictionary may be better than a class called `LegacyAdapter` if the translation is tiny and has no meaningful lifecycle. Likewise, a facade that only renames one method can be unnecessary indirection.

Check the contracts at boundaries. This example assumes integer grams, integer cents, and a carrier response containing both expected keys. A real adapter should decide how to handle missing fields, malformed values, negative prices, timeouts, and carrier-specific errors. Do not silently invent fallback values: propagate a useful error or apply a documented business rule.

The proxy’s `1..30000` limit is a teaching constraint, not a universal shipping rule. Production limits should come from the carrier contract or product requirements. Consider whether invalid input should be rejected before any child source is called, and whether one failing carrier should prevent quotes from other sources. Those are policy decisions, not automatic properties of a composite.

A bridge does not guarantee fewer classes. It pays off when both sides genuinely vary. If there is one report and one format that will not change, a simple formatting function can be easier to maintain. Similarly, a composite is valuable when callers need the same operation on leaves and groups; it is not a reason to force unrelated objects into an artificial tree.

```json
{
  "title": "Report and renderer vary independently",
  "frames": [
    {"step": 1, "caption": "A report holds a renderer contract."},
    {"step": 2, "caption": "The detailed report supplies its title and fields."},
    {"step": 3, "caption": "The renderer produces text or JSON without changing the report."}
  ]
}
```

## Common mistakes

- **Calling every wrapper a decorator.** Name the intent. Translation suggests an adapter; access control suggests a proxy; added behavior suggests a decorator.
- **Making the facade absorb every rule.** Keep integration translation, validation, selection, and presentation in clear places.
- **Treating a composite as a performance feature.** It organizes uniform operations; it does not inherently make calls faster or safer.
- **Confusing bridge and strategy.** They can resemble each other. State which independent dimensions the design is intended to let you change.
- **Ignoring composition order.** Logging, validation, retries, and caching may behave differently depending on which wrapper is outside another.
- **Assuming all child failures are equivalent.** Decide whether to fail the whole operation, skip a failed source, or return partial results.

## In an interview

Start with the changing or incompatible parts of the problem. Explain the contract the client needs, then show where translation belongs. If several components must be coordinated, describe the facade API and the responsibilities it deliberately hides.

When comparing wrapper patterns, state both their shared structure and their different intent. For a composite, identify the common operation available on a leaf and a group. For a bridge, name the two axes that should vary independently and explain why composition is preferable to a cross-product of subclasses.

Close with a simpler alternative and a trade-off. For example: “A function is enough while there is one stable carrier. I would introduce a source interface and composite once callers need

## Practice

1. Explain adapter and facade and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply adapter and facade with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [Refactoring Guru Design Patterns](https://refactoring.guru/design-patterns)
- [GoF Design Patterns Reference](https://refactoring.guru/design-patterns/catalog)
- [Martin Fowler: Dependency Injection](https://martinfowler.com/articles/injection.html)
