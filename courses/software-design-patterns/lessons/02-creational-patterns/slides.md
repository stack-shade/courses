<!-- layout: title -->
# Creational Patterns
## Choosing how objects are made

Choose a factory, builder, prototype, singleton, or dependency injection when it clarifies a real construction problem—not just because a pattern has a name.

**Goal:** make object creation and variation clear without adding unnecessary abstraction.

???
Creational patterns organize where objects come from and how their construction rules are expressed. A pattern earns its place when it clarifies a changing choice, protects valid construction, or reduces coupling that is already causing trouble.

---

<!-- layout: statement -->
# Three questions to separate

- **What does the client need?** For example, a formatter that renders a receipt.
- **Which concrete object should provide it?** Such as a text or compact formatter.
- **Who chooses and creates it?** The client, a factory, a framework, or a caller that injects it.

**Design boundary:** move construction details out of business logic when those details may vary. Direct construction is fine when the choice is stable and easy to change.

???
Keeping these questions separate helps identify the actual pressure in a design. The goal is not to remove every `new` call, but to avoid making business rules own construction choices that need to vary.

---

<!-- layout: statement -->
# Factory choices

| Approach | What it does | Useful when |
|---|---|---|
| Simple factory | Centralizes a selection rule | One product has several implementations |
| Factory Method | Delegates creation to creator implementations | Different creators need different products |
| Abstract Factory | Creates a family of related products | Products must vary together and remain compatible |

A formatter and its jurisdiction-specific tax policy may form a product family. If only one product varies, a simpler factory may be enough. Make unknown inputs fail clearly rather than silently selecting the wrong behavior.

???
A string-based switch that returns one implementation is commonly called a simple factory; it is not automatically Factory Method. Abstract Factory is useful when several related products must be selected as a compatible set. A growing hard-coded list may eventually justify a plugin mechanism, but that also brings discovery and deployment concerns.

---

<!-- layout: statement -->
# Builder and prototype

**Builder** separates configuration steps from the final object.
- Helpful with many optional or dependent settings, confusing parameter lists, or invalid combinations.
- Validate when the complete configuration is known; keep a short constructor for simple objects.

**Prototype** starts a new object by copying a configured example.
- Define whether nested mutable values are copied or shared.
- Use an explicit copy method or copy constructor when the copy contract should be clear.

???
A builder adds another API to maintain, so it is not automatically an improvement over a constructor. With prototypes, a shallow copy can share mutable nested objects; copying everything deeply can also be wrong when some resources are intentionally shared.

---

<!-- layout: statement -->
# Singleton: one instance, hidden access?

A singleton restricts a type to one instance and often provides a global access point.

**Risk:** a service that looks up a global settings object hides a dependency. Tests can become order-dependent or interfere through shared state, and differently configured instances become harder to use.

**Alternative:** create one shared object in a composition root and pass it to consumers. Java enum constants are one option for a singleton-like value.

???
The instance count is not the only design concern; global access is what can hide coupling from callers and tests. A normally constructed object can still be shared by passing the same instance to multiple consumers, without requiring those consumers to locate it globally.

---

<!-- layout: statement -->
# Dependency injection makes collaborators explicit

- Supply dependencies from outside instead of constructing or locating them inside the object that uses them.
- Constructor injection makes required collaborators visible and available at creation time.
- Setter injection can suit optional or changeable dependencies, but may leave an object temporarily incomplete.
- Field injection hides dependencies from ordinary construction and can make isolated tests less direct.

DI does **not** require a framework: a few construction calls in `main` can be the composition root.

???
Injecting a formatter and tax policy lets a receipt service depend on the contracts it uses rather than on how concrete instances are found. A container can help with many components, lifetimes, or environment-specific choices, but it moves complexity rather than removing it.

---

<!-- layout: statement -->
# Put choices at the construction boundary

```mermaid
flowchart LR
  Config[Configuration] --> Root[Composition root]
  Root --> Factory[Formatter factory]
  Factory --> Formatter[Formatter implementation]
  Root --> Tax[Tax policy]
  Root --> Options[Receipt options]
  Formatter --> Service[Receipt service]
  Tax --> Service
  Options --> Service
  Service --> Client[Caller]


The service receives the collaborators it needs. The factory handles formatter selection; the composition root wires the objects together.

???
Follow the arrows from configuration to the composition root to see where implementation choices are made. The service receives its formatter, tax policy, and options, so its business logic does not need to know how those objects were selected or constructed.
```

---

<!-- layout: statement -->
# Worked example: factory + injection

Save as `Main.java`, then run:

```bash
javac Main.java && java Main


java
interface Formatter {
    String format(String customer);
}
final class TextFormatter implements Formatter {
    public String format(String customer) { return "Receipt for " + customer; }
}
final class CompactFormatter implements Formatter {
    public String format(String customer) { return customer; }
}
final class FormatterFactory {
    static Formatter create(String name) {
        return switch (name) {
            case "text" -> new TextFormatter();
            case "compact" -> new CompactFormatter();
            default -> throw new IllegalArgumentException("Unsupported format: " + name);
        };
    }
}
final class ReceiptService {
    private final Formatter formatter;
    ReceiptService(Formatter formatter) { this.formatter = formatter; }
    String render(String customer) { return formatter.format(customer); }
}
public class Main {
    public static void main(String[] args) {
        var service = new ReceiptService(FormatterFactory.create("text"));
        System.out.println(service.render("Ada"));
    }
}


Output: `Receipt for Ada`

???
This Java 17 example is a complete, runnable one-file program. The factory rejects an unsupported format explicitly, and the service receives a formatter through its constructor instead of choosing one internally.
```

---

<!-- layout: statement -->
# Trade-offs: choose the smallest useful tool

| Choice | Helps when | Cost or risk |
|---|---|---|
| Simple factory | One clear rule selects an implementation | Central selection code can grow |
| Abstract Factory | Related products vary as a family | More interfaces and factory types |
| Builder | Settings or validation make construction complex | More code and another API |
| Prototype | A configured example is a useful starting point | Copy depth and shared state need definition |
| Singleton | One shared identity is a true requirement | Global access hides coupling |
| Dependency injection | Collaborators should be replaceable | Wiring and abstractions can be overdone |

???
Compare the cost of a pattern with the pressure it relieves. For a single stable implementation, direct construction may be clearer; when variation appears, revisit the boundary rather than predicting every future need.

---

<!-- layout: statement -->
# Common mistakes and what to practise

- Don’t call every factory a Factory Method; don’t use Abstract Factory when only one object varies.
- Don’t build a builder for a simple object or assume a prototype copy is independent.
- Don’t use a singleton just to avoid passing a dependency; don’t add interfaces without a meaningful boundary.
- Don’t hide configuration errors behind an undocumented fallback.

**Practise:** identify what varies, who currently chooses it, and the smallest change that makes the choice explicit. Then explain the trade-off in a code review.

???
Try the receipt example with a second formatter and ask whether a tax policy must vary with it. Decide whether a factory, a family factory, or direct construction best matches that requirement, and explain why the alternatives add unnecessary cost or coupling.

---

<!-- layout: recap -->
# Creational patterns: the takeaway

- **Factory:** centralize a real implementation choice; use Abstract Factory for compatible product families.
- **Builder:** express complex configuration; **prototype:** define a clear copy contract.
- **Singleton:** question global access; share an instance through composition when that is all you need.
- **Dependency injection:** make required collaborators explicit.

Choose the simplest design that makes variation, construction, and trade-offs clear.

???
Start with the construction problem, not the pattern name. Explain what varies, where the decision belongs, and why the chosen design is simpler or safer than its alternatives.
