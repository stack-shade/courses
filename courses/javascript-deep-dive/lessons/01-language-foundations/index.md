---
title: "How JavaScript Runs: Scope, Closures, and Objects"
slug: "01-language-foundations"
number: 1
module: "language-foundations"
summary: "Build a practical model of JavaScript execution, lexical scope, closures, and prototype-based property lookup."
objectives:
  - "Trace how execution contexts and function calls relate to a program’s flow."
  - "Distinguish scope, hoisting, and the temporal dead zone."
  - "Explain how closures retain access to lexical bindings."
  - "Predict whether an object property is own or inherited."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "ECMAScript specification: execution contexts"
    url: "https://tc39.es/ecma262/#sec-execution-contexts"
  - title: "MDN: JavaScript execution model"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Execution_model"
  - title: "MDN: Closures"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Closures"
  - title: "MDN: Hoisting"
    url: "https://developer.mozilla.org/en-US/docs/Glossary/Hoisting"
  - title: "MDN: Inheritance and the prototype chain"
    url: "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Inheritance_and_the_prototype_chain"
---


## Why this matters

A button handler works in a small demo, but after a refactor every button shows the same label. One familiar cause is this loop:

`for (var i = 0; i < 3; i++) callbacks.push(() => i);`

Calling the saved callbacks later produces `[3, 3, 3]`, not `[0, 1, 2]`. The issue is not that JavaScript forgot each function. The functions can still access their surrounding scope; in this case, they all access the same `var` binding, whose final value is `3`.

Understanding execution, scope, closures, and objects gives you a way to reason through this kind of surprise instead of relying on a framework workaround. These ideas also help when debugging shared state, reading unfamiliar code, and explaining why a property or variable is available at a particular point.

## Mental model

Treat a JavaScript program as a sequence of statements running in an environment. As code runs, the engine maintains execution contexts: a useful model for tracking the current code, its bindings, and the surrounding environment. A function call creates a new context; returning from the call resumes the caller.

Names are resolved through lexical scope: the scopes determined by where code is written. A closure lets a function continue using bindings from that surrounding scope. Objects have a separate lookup path: if a property is not on the object itself, JavaScript can look up its prototype chain.

These are reasoning models, not diagrams of guaranteed physical memory or engine implementation. Optimizing engines may represent things differently while preserving observable language behavior.

## How JavaScript executes a program

When JavaScript runs a script or module, it evaluates statements in order, with details shaped by the host environment. A browser supplies browser APIs; Node.js supplies its own host APIs. Neither changes the basic idea that synchronous statements run in sequence. When a function is called, its work runs before the caller continues, unless that function starts asynchronous work and returns.

The specification describes execution contexts and a stack of active contexts. You can use that model to trace nested calls: enter a function, do its synchronous work, return to its caller. Avoid treating “the call stack” as a full explanation of asynchronous behavior: callbacks and promises involve additional scheduling rules, covered in a later lesson.

```mermaid
flowchart TD
  A["Evaluate script or module"] --> B["Run current statement"]
  B --> C{"Call a function?"}
  C -- "No" --> B
  C -- "Yes" --> D["Enter function context"]
  D --> E["Run function synchronously"]
  E --> F["Return to caller"]
  F --> B
```

At a high level, a context gives the engine information needed to evaluate the current code and resolve its names. The formal specification distinguishes internal structures that ordinary JavaScript code cannot inspect directly. Think of “entering a context” as a tracing aid rather than a promise about a particular engine’s memory layout.

## Scope, lexical environments, and hoisting

Scope answers a practical question: where can a name be used? JavaScript’s lexical scopes follow code structure. A function can use names declared in scopes surrounding its definition, whether or not those scopes are active in the call stack when the function later runs. A nested block can introduce another scope with `let` and `const`.

The declaration keyword matters:

| Declaration | Usual scope | Before its declaration is reached |
|---|---|---|
| `var` | Function, or script-level scope | Binding exists with value `undefined` |
| `let` | Enclosing block | Binding exists but is uninitialized |
| `const` | Enclosing block | Binding exists but is uninitialized |
| Function declaration | Enclosing function or scope, subject to language rules | Often callable earlier in that scope |

“Hoisting” is a shorthand for how declarations are handled, not text being physically moved. A `let` or `const` binding cannot be accessed before initialization: that interval is the temporal dead zone (TDZ). Even `typeof` throws when applied to a lexical binding in its TDZ. By contrast, `typeof` on an undeclared name returns `"undefined"` in ordinary code. These cases look similar but are not equivalent.

Scope also explains shadowing. An inner declaration can use the same name as an outer one; inside the inner scope, the inner binding wins. This can be useful, but accidental shadowing makes it harder to identify which value a line uses. In classic `var` loops, callbacks share the function-scoped loop binding. A `let` loop declaration provides a separate binding for each iteration, which is why changing `var` to `let` often fixes the opening example.

```mermaid
flowchart LR
  A["Outer scope: label = 'page'"] --> B["Function scope: render"]
  B --> C["Block scope: label = 'button'"]
  C --> D["Use label here resolves to 'button'"]
```

The scope chain is about name lookup, not property lookup. A variable named `user` and an object property named `user` are different things, even if they happen to contain the same value.

```json
{
  "type": "stackshade-animation",
  "version": 1,
  "title": "Resolving a lexical name",
  "frames": [
    {"label": "Inside the block", "state": {"currentScope": "block", "name": "label", "value": "button"}},
    {"label": "Leave the block", "state": {"currentScope": "function", "name": "label", "value": "page"}},
    {"label": "Leave the function", "state": {"currentScope": "outer", "name": "label", "value": "page"}}
  ]
}
```

## Functions, closures, and higher-order patterns

A function is a value that can be called. A higher-order function either accepts a function as an argument, returns a function, or both. Event handlers, array methods such as `map`, and small function factories are common examples.

A closure is a function together with access to the lexical environment in which it was created. For practical reasoning, say the function “remembers” the bindings it needs. It does not necessarily save a frozen copy of every value. If a closed-over binding changes, calls to the function can observe the changed value.

```mermaid
flowchart LR
  A["makeCounter call"] --> B["Private binding: count = 0"]
  B --> C["Return next function"]
  C --> D["Later call: count = count + 1"]
  D --> E["Return current count"]
```

Calling a factory twice creates separate calls to the factory, and therefore separate `count` bindings. Each returned function can update its own binding. This is useful for private state and for creating callbacks with different configuration. It can also surprise you if many callbacks intentionally or accidentally share one mutable binding.

Closures do not make a function’s `this` value lexical. Ordinary functions determine `this` from how they are called; arrow functions capture `this` from their surrounding context. Keep `this` separate from lexical name lookup when tracing a callback.

```json
{
  "type": "stackshade-animation",
  "version": 1,
  "title": "Two closures, two bindings",
  "frames": [
    {"label": "Create first", "state": {"closure": "first", "count": 0}},
    {"label": "Create second", "state": {"closure": "second", "count": 0}},
    {"label": "Call first", "state": {"firstCount": 1, "secondCount": 0}},
    {"label": "Call second", "state": {"firstCount": 1, "secondCount": 1}}
  ]
}
```

## Objects, prototypes, and property lookup

Objects store properties. A property may be an own property—stored directly on that object—or inherited through its prototype. When evaluating `object.name`, JavaScript first checks the object itself. If it does not find that property, it checks the prototype, then that prototype’s prototype, continuing until it finds the property or reaches the end of the chain.

The `in` operator checks for a property anywhere along the chain. `Object.hasOwn(object, name)` checks only the object itself. That distinction matters when iterating, validating input, or deciding whether a value was explicitly supplied. For example, an inherited method can be callable without being an own property.

```mermaid
flowchart TD
  A["child.name"] --> B{"Own property on child?"}
  B -- "Yes" --> C["Return own value"]
  B -- "No" --> D["Check child prototype"]
  D --> E{"Property found?"}
  E -- "Yes" --> F["Return inherited value"]
  E -- "No" --> G["Continue, or return undefined"]
```

An object can shadow an inherited property by defining an own property with the same name. In ordinary cases, assigning a value creates or updates an own property; accessors and non-writable properties can change the result, so do not assume every assignment behaves identically. `Object.create(null)` makes an object with no prototype, which can be appropriate for a plain key-value dictionary but means methods such as `toString` are not inherited.

JavaScript’s `class` syntax builds on prototypes. It provides familiar syntax for constructing objects and defining methods, but it does not replace the prototype-based property lookup model. When debugging an unfamiliar object, inspect both its own properties and its prototype rather than assuming every visible method lives directly on it.

## Worked example

This example combines a hoisted function declaration, a closure, and prototype lookup. It uses modern JavaScript, including `Object.hasOwn`, which is available in current ECMAScript implementations.

```js
console.log(format(2));

function format(value) {
  return `n=${value}`;
}

function makeCounter(label) {
  let count = 0;

  return {
    label,
    next() {
      count += 1;
      return `${label}#${count}`;
    },
  };
}

const first = makeCounter("A");
const second = makeCounter("B");

console.log(first.next());
console.log(first.next());
console.log(second.next());

const base = {
  describe() {
    return `base:${this.name}`;
  },
};

const child = Object.create(base);
child.name = "Ada";

console.log(child.describe());
console.log(Object.hasOwn(child, "describe"));
console.log("describe" in child);
```

Expected output:

```text
n=2
A#1
A#2
B#1
base:Ada
false
true
```

Trace the program in order:

1. `format(2)` runs before the function declaration’s text appears. A function declaration is available in its scope before ordinary statement-by-statement evaluation reaches that line. The call returns `n=2`.
2. Each call to `makeCounter` creates a local `count` binding initialized to `0`. The returned object’s `next` method closes over that call’s `count` and the `label` parameter.
3. `first.next()` increments the first counter’s binding to `1`; its next call increments that same binding to `2`. `second` came from a separate factory call, so its first call returns `B#1`.
4. `Object.create(base)` creates `child` with `base` as its prototype. Setting `child.name` creates an own property. Calling `child.describe()` finds `describe` on `base`, then calls it with `child` as `this`; it reads the child’s `name`.
5. `Object.hasOwn` is false because `describe` is inherited. The `in` operator is true because it searches the prototype chain.

This example assumes `base.describe` is called as `child.describe()`. Saving the method and calling it without an object can change `this`; method lookup and function-call `this` are related but distinct mechanisms.

## Trade-offs and failure modes

Closures are a clear way to retain small pieces of state, but shared mutable state can make behavior depend on call order. Before introducing a closure, ask who can call it and whether multiple functions share the same binding. A useful design makes ownership and mutation easy to see.

Prototype inheritance avoids duplicating shared methods, but it can make a property’s origin less obvious. Use own-property checks when you need to distinguish explicitly stored data from inherited behavior. For dictionaries with arbitrary keys, consider a `Map` or a null-prototype object rather than relying on an ordinary object’s inherited properties.

Hoisting rules also create different failure modes: `var` may yield an unexpected `undefined`, whereas a TDZ access throws a `ReferenceError`. Neither behavior means the declaration was moved in the source text. Check the binding type and its scope before changing statement order.

## Common mistakes

- Saying “JavaScript moves all declarations to the top.” That hides the different behavior of `var`, lexical declarations, and functions.
- Treating a closure as a snapshot. A closure can observe later changes to its captured binding.
- Assuming a function’s caller determines which lexical variables it can access. Lexical scope comes from where the function was defined.
- Treating `in` and `Object.hasOwn` as interchangeable. One includes inherited properties; the other does not.
- Assuming every method found on an object is an own property.
- Confusing an object’s prototype chain with a variable’s lexical scope chain.

## In an interview

When asked why callbacks in a `var` loop return the same value, state the key fact first: each callback closes over the same function-scoped binding, which has its final value when the callbacks run. Then offer a fix: use `let` for per-iteration bindings, or create a separate function scope for each callback.

For a prototype question, trace lookup in order: own property, prototype, next prototype, then no match. Say whether you mean “exists anywhere” (`in`) or “stored directly here” (`Object.hasOwn`). A precise distinction is stronger than saying an object “inherits everything” from another object.

For a hoisting question, avoid the blanket answer that variables are moved. Explain the binding and initialization behavior of the specific declaration in the specific scope.

## Practice

1. Replace `var` with `let` in the opening loop. Predict the output before running it. Explain which binding each callback reads.
2. Add `child.describe = () => "own"` to the worked example. Predict the result of the call and both property checks.
3. Change `makeCounter` so it accepts an initial count. What should two calls with different initial values return?
4. Predict what happens if a block reads a `const` before its declaration. Compare that with reading a `var` before its declaration.
5. Create an object with `Object.create(null)`. Check a key with `Object.hasOwn` and compare its inherited methods with an ordinary object.

For each exercise, write down the binding or lookup path before executing the code. That habit makes your prediction testable.

## Recap

Execution contexts help you trace calls. Lexical scope determines where names resolve; declaration type determines initialization behavior. Closures preserve access to surrounding bindings, not necessarily frozen values. Objects resolve properties through their prototype chains, so own and inherited properties must be distinguished.

## Further reading

- [ECMAScript specification: execution contexts](https://tc39.es/ecma262/#sec-execution-contexts) defines the language’s formal execution-context model.
- [MDN: JavaScript execution model](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Execution_model) explains contexts and the call stack in practical terms.
- [MDN: Hoisting](https://developer.mozilla.org/en-US/docs/Glossary/Hoisting) describes declaration behavior and the TDZ.
- [MDN: Closures](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Closures) and [MDN: the prototype chain](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide/Inheritance_and_the_prototype_chain) provide further examples.
