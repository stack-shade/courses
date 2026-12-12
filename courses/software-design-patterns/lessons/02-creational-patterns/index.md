---
title: "Creational Patterns: Choosing How Objects Are Made"
slug: "02-creational-patterns"
number: 2
module: "creational-patterns"
summary: "Choose factories, builders, prototypes, singletons, or dependency injection when they make object creation clearer—not merely because a pattern exists."
objectives:
  - "Distinguish a simple factory, Factory Method, and Abstract Factory."
  - "Use a builder for complex construction and a prototype for copying configured objects."
  - "Explain why singletons can create hidden coupling and identify safer alternatives."
  - "Use dependency injection to make required collaborators explicit."
  - "Compare a creational pattern with a simpler design and describe its trade-offs."
prerequisites: []
estimatedMinutes: 25
status: "draft"
sources:
  - title: "Java Language Specification: Enum Types"
    url: "https://docs.oracle.com/javase/specs/jls/se21/html/jls-8.html#jls-8.9"
  - title: "Java SE 21 API: Cloneable"
    url: "https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/lang/Cloneable.html"
  - title: "Java SE 21 API: ServiceLoader"
    url: "https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/util/ServiceLoader.html"
  - title: "Spring Framework Reference: Dependencies"
    url: "https://docs.spring.io/spring-framework/reference/core/beans/dependencies/factory-collaborators.html"
  - title: "Java Language Specification: Initialization of Classes and Interfaces"
    url: "https://docs.oracle.com/javase/specs/jls/se21/html/jls-12.html#jls-12.4"
---


## Why this matters

Imagine a receipt application that supports several output formats and tax rules. The first version creates a text formatter and a tax calculator wherever it needs them. Later, a second format is added. Developers now have to find every construction site, keep related choices in sync, and work around code that is difficult to test without real dependencies.

Creational patterns address this kind of problem: they organize **where objects come from** and **how their construction rules are expressed**. They do not automatically make code more maintainable. A small application with one implementation may be clearer with a direct constructor call. A pattern earns its place when it makes a real choice explicit, prevents invalid construction, or reduces coupling that is already causing trouble.

This lesson covers factories and related product families, builders and prototypes, singleton risks, and dependency injection. The goal is not to memorize pattern names. It is to recognize the pressure in the design, choose the smallest useful response, and explain the costs.

## Mental model

Separate three questions that are often mixed together:

1. **What does the client need?** For example, a formatter that can render a receipt.
2. **Which concrete object should satisfy that need?** Perhaps a text or compact formatter.
3. **Who chooses and creates it?** The client, a factory, a framework, or a caller that injects it.

A creational design moves some construction responsibility away from business logic. The important boundary is not “all `new` calls must disappear.” It is “business rules should not need to know construction details that may vary.”

A factory is useful when choosing an implementation is a separate decision. A builder is useful when a valid object takes many optional or dependent settings. A prototype is useful when a configured instance is a practical starting point for another instance. A singleton constrains an object to one shared instance, but also makes access global if used as a global entry point. Dependency injection means supplying a collaborator from outside the object that uses it.

These ideas can work together, but they solve different problems:

```mermaid
flowchart LR
  Client -->|requests capability| CreationBoundary
  CreationBoundary -->|chooses implementation| ConcreteObject
  ConcreteObject -->|implements| Contract
  Client -->|uses| Contract
```

The client depends on a contract; the creation boundary handles selection. In a tiny program, the client may itself be the creation boundary. That is not a defect if the choice is stable and easy to change.

## Factory and abstract factory

A **simple factory** centralizes a choice: given an input or configuration, return an object behind an interface. It is often just a method, not a formally named GoF pattern. A **Factory Method** delegates the decision to a subclass or implementation, so different creators can produce different products. An **Abstract Factory** creates a *family* of related products without requiring the client to name their concrete classes.

For example, a receipt system might need a formatter and a tax policy that must match a jurisdiction. A factory family could expose both:

```java
interface ReceiptFamilyFactory {
    ReceiptFormatter formatter();
    TaxPolicy taxPolicy();
}
```

A `RegionAReceiptFactory` could return the compatible formatter and tax policy, while a different factory returns another pair. The client asks for a family rather than combining two unrelated choices itself. This is valuable when the products must vary together; it is unnecessary if only one product varies.

A factory boundary also makes the selection rule visible and gives one place to validate unsupported options. The drawback is that adding a new product type can require changing a central switch or adding a new factory implementation. If third parties must add implementations without editing application code, a plugin mechanism such as Java’s `ServiceLoader` may fit better than a growing hard-coded list. It adds discovery and deployment concerns, so use it only when extensibility is a real requirement.

```mermaid
flowchart TD
  Client --> Factory
  Factory -->|text choice| TextFormatter
  Factory -->|compact choice| CompactFormatter
  TextFormatter --> FormatterContract
  CompactFormatter --> FormatterContract
  Client --> FormatterContract
```

The diagram shows one product family member being chosen. With Abstract Factory, the factory would return several related contracts rather than one formatter.

The following animation uses a `title` and an ordered `frames` array; each frame has a `label` and `state`.

```json
{
  "title": "Factory selection",
  "frames": [
    {
      "label": "Input",
      "state": "The caller requests the text format."
    },
    {
      "label": "Decision",
      "state": "The factory maps the request to a concrete formatter."
    },
    {
      "label": "Use",
      "state": "The caller receives and uses the formatter contract."
    }
  ]
}
```

Factory inputs need explicit rules. Decide whether names are case-sensitive, whether aliases are supported, and what happens for unknown values. Throwing a clear exception is often safer than silently returning a default that hides a configuration mistake. If selection depends on runtime data, consider whether that data belongs in the factory or in a higher-level policy.

## Builder and prototype

A **builder** separates the steps for configuring an object from the final object it creates. It helps when a constructor would have many parameters, when optional values are easy to confuse, or when some combinations are invalid. A fluent API such as `builder.currency("USD").includeTax(true).build()` can be easier to read than a long positional argument list.

A builder is not automatically better than a constructor. For two required values and no optional settings, a constructor is usually simpler. Builders also need a policy for defaults and validation. Those defaults belong to the application, not to the pattern. Validate at `build()` when the complete combination is known; reject invalid input early in a setter when that gives a better error.

A **prototype** creates a new object by copying a configured example. It can be useful when setup is expensive or when users start from editable templates. The key question is what “copy” means. A shallow copy duplicates the outer object but shares references inside it. If those referenced values are mutable, editing one copy can unexpectedly affect another. Prefer an explicit copy method or copy constructor when the required depth and shared values should be obvious. Java’s `Cloneable` and `Object.clone()` have particular API semantics; implementing the marker interface alone does not provide a convenient public cloning method.

```mermaid
flowchart LR
  A[Factory and abstract factory] --> B
  B[Builder and prototype] --> C
  C[Singleton risks and alternatives] --> D
  D[Dependency injection]
```

A prototype should make ownership clear. If a template contains an immutable string and a mutable list, a safe copy can reuse the string and allocate a new list. If the list contains mutable objects, copying only the list still shares those objects. Deep copying every value is not always correct either: some references, such as a connection pool or shared cache, are meant to remain shared. Define the copy contract rather than assuming “clone” means independent.

## Singleton: risks and alternatives

A **singleton** restricts a type to one instance, usually with a global access point. It can be appropriate for a value that genuinely has one application-wide identity and lifecycle, such as a carefully designed immutable registry in a small program. Java enum constants are one option for implementing a singleton-like value, with language-defined enum behavior.

The main risk is not the instance count by itself; it is hidden global access. If `ReportService` reaches for `GlobalSettings.instance()` internally, its dependency is absent from the constructor. Tests may need to alter shared state, order can affect results, and parallel tests can interfere. A singleton can also make it harder to run two differently configured instances in one process.

Prefer a normal object supplied by a composition root when the goal is to share one instance. The composition root can create it once and pass it to every consumer. This retains a single shared instance without forcing consumers to find it globally. Do not use a singleton just to avoid passing a dependency, and do not assume that “one instance” means one instance across every class loader or process.

```json
{
  "title": "Replace hidden global access",
  "frames": [
    {
      "label": "Hidden dependency",
      "state": "A service looks up a global singleton inside its method."
    },
    {
      "label": "Explicit dependency",
      "state": "The service receives the collaborator through its constructor."
    },
    {
      "label": "Testable use",
      "state": "A test can pass a controlled implementation without changing global state."
    }
  ]
}
```

## Dependency injection

**Dependency injection (DI)** is the practice of supplying an object’s collaborators from outside rather than having the object construct or locate them itself. Constructor injection makes required dependencies visible and lets an object be created only when those dependencies are available. Setter injection can suit optional or changeable dependencies, but it can leave an object temporarily incomplete. Field injection hides dependencies from ordinary construction and makes isolated tests less direct, so it is often a poor default.

DI does not require a framework. A few constructor calls in a `main` method can be the composition root. A container becomes useful when the application has many components, lifetimes, or environment-specific choices. Framework configuration should still be understandable: a container can move complexity, not remove it.

```mermaid
flowchart LR
  CompositionRoot -->|constructs and supplies| ReceiptService
  CompositionRoot --> Formatter
  CompositionRoot --> TaxPolicy
  ReceiptService --> Formatter
  ReceiptService --> TaxPolicy
  Test -->|supplies test doubles| ReceiptService
```

The service knows the contracts it needs, not how the concrete instances are found. That makes substitution straightforward, but adding an interface for every class can create unnecessary indirection. Use an abstraction when it marks a meaningful boundary, likely variation, or useful test seam.

## Worked example

We will build a small receipt renderer. The service should not choose its formatter or tax policy. A simple factory selects a formatter from configuration; a builder creates options; constructor injection supplies all three collaborators. This sample uses Java 17. It treats currency as a non-empty display label, uses integer cents, assumes non-negative subtotals, and rounds the demonstration tax with `Math.round`. Real tax rules can depend on jurisdiction, exemptions, line items, and legally specified rounding; this example does not model those rules.

Save as `Main.java`, then run `javac Main.java && java Main`:

```java
interface ReceiptFormatter {
    String format(String customer, String currency,
                  int subtotalCents, int taxCents, boolean includeTax);
}

final class TextFormatter implements ReceiptFormatter {
    public String format(String customer, String currency,
                         int subtotalCents, int taxCents, boolean includeTax) {
        int total = subtotalCents + (includeTax ? taxCents : 0);
        String result = "Receipt for " + customer
                + "\nSubtotal: " + currency + " " + money(subtotalCents);
        if (includeTax) {
            result += "\nTax: " + currency + " " + money(taxCents);
        }
        return result + "\nTotal: " + currency + " " + money(total);
    }

    private String money(int cents) {
        return String.format("%d.%02d", cents / 100, cents % 100);
    }
}

final class CompactFormatter implements ReceiptFormatter {
    public String format(String customer, String currency,
                         int subtotalCents, int taxCents, boolean includeTax) {
        int total = subtotalCents + (includeTax ? taxCents : 0);
        return customer + ": " + currency + " " + total / 100
                + "." + String.format("%02d", total % 100);
    }
}

final class FormatterFactory {
    static ReceiptFormatter create(String name) {
        return switch (name) {
            case "text" -> new TextFormatter();
            case "compact" -> new CompactFormatter();
            default -> throw new IllegalArgumentException(
                    "Unsupported format: " + name);
        };
    }
}

final class ReceiptOptions {
    final String currency;
    final boolean includeTax;

    private ReceiptOptions(String currency, boolean includeTax) {
        this.currency = currency;
        this.includeTax = includeTax;
    }

    static Builder builder() {
        return new Builder();
    }

    static final class Builder {
        private String currency = "USD";
        private boolean includeTax = true;

        Builder currency(String value) {
            if (value == null || value.isBlank()) {
                throw new IllegalArgumentException("Currency label is required");
            }
            currency = value;
            return this;
        }

        Builder includeTax(boolean value) {
            includeTax = value;
            return this;
        }

        ReceiptOptions build() {
            return new ReceiptOptions(currency, includeTax);
        }
    }
}

interface TaxPolicy {
    int taxFor(int subtotalCents);
}

final class FlatRateTaxPolicy implements TaxPolicy {
    private final int basisPoints;

    FlatRateTaxPolicy(int basisPoints) {
        if (basisPoints < 0) {
            throw new IllegalArgumentException("Rate cannot be negative");
        }
        this.basisPoints = basisPoints;
    }

    public int taxFor(int subtotalCents) {
        return (int) Math.round(subtotalCents * basisPoints / 10_000.0);
    }
}

final class ReceiptService {
    private final ReceiptFormatter formatter;
    private final TaxPolicy taxPolicy;
    private final ReceiptOptions options;

    ReceiptService(ReceiptFormatter formatter, TaxPolicy taxPolicy,
                   ReceiptOptions options) {
        this.formatter = formatter;
        this.taxPolicy = taxPolicy;
        this.options = options;
    }

    String render(String customer, int subtotalCents) {
        if (subtotalCents < 0) {
            throw new IllegalArgumentException("Subtotal cannot be negative");
        }
        int tax = options.includeTax ? taxPolicy.taxFor(subtotalCents) : 0;
        return formatter.format(customer, options.currency, subtotalCents,
                tax, options.includeTax);
    }
}

public class Main {
    public static void main(String[] args) {
        ReceiptOptions options = ReceiptOptions.builder()
                .currency("USD")
                .includeTax(true)
                .build();

        ReceiptService service = new ReceiptService(
                FormatterFactory.create("text"),
                new FlatRateTaxPolicy(800),
                options);

        System.out.println(service.render("Ada", 10_000));
    }
}
```

Expected output:

```text
Receipt for Ada
Subtotal: USD 100.00
Tax: USD 8.00
Total: USD 108.00
```

Follow the construction path. First, the composition root chooses `"text"` and asks the factory for an implementation. Next, the builder creates options with a currency label and tax display choice. Then the root supplies those objects and a tax policy to `ReceiptService`. The service applies its business rule—calculate tax when requested—and delegates formatting through the interface.

The factory rejects an unknown name instead of silently choosing a format. The builder rejects a blank label, while the service rejects a negative subtotal. These are example policies, not pattern-mandated defaults. Notice also what we did **not** add: the service does not need a factory interface just to receive a formatter, and the options object does not need a builder if its settings remain this small.

## Trade-offs and failure modes

| Choice | Helps when | Costs or risks |
|---|---|---|
| Simple factory | Several implementations are selected by one clear rule | Central selection code can grow as options multiply |
| Abstract Factory | Related products must vary as a compatible family | More interfaces and concrete factory types |
| Builder | Construction has meaningful optional settings or validation | Extra code and a second API to maintain |
| Prototype | A configured example is a natural starting point | Copy depth and shared mutable state need careful definition |
| Singleton | One shared identity is a true domain requirement | Global access hides coupling and complicates tests |
| Dependency injection | Collaborators vary or should be replaceable | Overuse can create interfaces and wiring without value |

A pattern can also fail because it is introduced too early. If there is one formatter and no credible need for another, direct construction may be the clearest choice. If there are many choices, a long switch may become hard to maintain; a registry or plugin system may be justified, but brings its own operational complexity. Revisit the design when the variation appears rather than predicting every possible future.

## Common mistakes

- **Calling every factory a Factory Method.** A helper that switches on a string is a simple factory. Factory Method specifically delegates creation to creator implementations.
- **Using Abstract Factory for one changing object.** It is most useful when multiple products vary together.
- **Building a builder for a simple object.** A short constructor with clearly named parameters is often enough.
- **Assuming a prototype copy is independent.** Check nested mutable fields and document which resources remain shared.
- **Treating a singleton as a dependency-management strategy.** Share an instance through composition and injection when global access is not required.
- **Adding interfaces without a boundary.** An interface is valuable when it represents meaningful variation or a useful seam, not merely because a pattern diagram contains one.
- **Hiding configuration errors with a fallback.** A silent fallback can make the application run with the wrong behavior. Choose and document an explicit failure or fallback policy.

## In an interview

Start with the construction problem, not a pattern name. Explain what varies, who currently makes the choice, and what consequence that has for callers or tests. Then propose the smallest change that isolates the variation.

For example: “The receipt service should not know which output format is configured. I would inject a formatter contract and use a small factory at the configuration boundary. If the jurisdiction also determines a compatible tax policy, I would consider Abstract Factory for that family. I would not introduce it

## Practice

1. Explain factory and abstract factory and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply factory and abstract factory with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [Refactoring Guru Design Patterns](https://refactoring.guru/design-patterns)
- [GoF Design Patterns Reference](https://refactoring.guru/design-patterns/catalog)
- [Martin Fowler: Dependency Injection](https://martinfowler.com/articles/injection.html)
