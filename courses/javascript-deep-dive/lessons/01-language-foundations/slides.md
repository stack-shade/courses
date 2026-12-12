<!-- layout: title -->
# How JavaScript Runs
## Scope, closures, and objects

**JavaScript Deep Dive · Lesson 1**  
Trace execution, resolve names, retain bindings, and find properties.

???
We will build practical models for following function calls, resolving variables, and looking up object properties. These models help explain common bugs without requiring assumptions about how an engine physically stores data.

---

<!-- layout: statement -->
# Trace the synchronous flow

```mermaid
flowchart TD
  A["Evaluate script or module"] --> B["Run current statement"]
  B --> C{"Call a function?"}
  C -- "Yes" --> D["Enter function context"]
  D --> E["Run function synchronously"]
  E --> F["Return to caller"]
  F --> B
  C -- "No" --> B


A function call runs its synchronous work before the caller continues. A useful tracing model is: enter a context, run the function, return to the caller.

```
???
Use this model to follow nested calls one step at a time. Asynchronous scheduling adds rules beyond this synchronous call-flow model and is covered later.

---

<!-- layout: statement -->
# Scope follows where code is written

| Binding | Usual scope | Before initialization |
|---|---|---|
| `var` | Function or script | `undefined` after its binding is created |
| `let` | Enclosing block | Temporal dead zone (TDZ) |
| `const` | Enclosing block | Temporal dead zone (TDZ) |
| Function declaration | Enclosing scope | Often callable earlier in that scope |

```javascript
const label = "page";
function render() {
  const label = "button"; // shadows the outer binding
  return label;           // "button"
}


```
???
Lexical scope is determined by the code’s structure, not by the place from which a function is called. An inner declaration can shadow an outer one, so identify the nearest binding when tracing a name.

---

<!-- layout: statement -->
# Hoisting is not text moving

```javascript
function demo() {
  console.log(legacy); // undefined
  var legacy = "ready";

  try {
    console.log(typeof later); // throws ReferenceError in the TDZ
  } catch (error) {
    console.log(error.name);
  }
  let later = "ready";
}

demo();
console.log(typeof missing); // "undefined"


**Key distinction:** a `var` binding is initialized to `undefined`; a `let` or `const` binding cannot be accessed before initialization. Even `typeof` throws for a lexical binding in its TDZ.

```
???
The word “hoisting” is shorthand for declaration and initialization behavior, not a claim that source text is physically moved. Compare the binding type and scope before diagnosing an early read.

---

<!-- layout: statement -->
# One `var` binding, three callbacks

```javascript
const callbacks = [];
for (var i = 0; i < 3; i++) {
  callbacks.push(() => i);
}
console.log(callbacks.map((fn) => fn())); // [3, 3, 3]

const perIteration = [];
for (let j = 0; j < 3; j++) {
  perIteration.push(() => j);
}
console.log(perIteration.map((fn) => fn())); // [0, 1, 2]


The `var` callbacks all read the same function-scoped binding. A `let` loop declaration provides a separate binding for each iteration.

```
???
The callbacks do retain access to their surrounding scope; the surprise is that the `var` loop gives them one shared binding. Use `let` when each callback should retain that iteration’s value.

---

<!-- layout: statement -->
# A closure retains access to bindings

```javascript
function makeCounter(start = 0) {
  let count = start;
  return () => ++count;
}

const first = makeCounter(0);
const second = makeCounter(10);
console.log(first(), second(), first()); // 1 11 2


1. Each factory call creates its own `count` binding.
2. The returned function can access and update that binding later.
3. A closure retains access to a binding—not necessarily a frozen snapshot of its value.

```
???
Closures are useful for private state and for callbacks configured with different values. If several functions share a mutable binding, their results can depend on call order, so make that sharing intentional.

---

<!-- layout: statement -->
# Property lookup follows the prototype chain

```mermaid
flowchart TD
  A["Evaluate child.name"] --> B{"Own property on child?"}
  B -- "Yes" --> C["Return own value"]
  B -- "No" --> D["Check child's prototype"]
  D --> E{"Property found?"}
  E -- "Yes" --> F["Return inherited value"]
  E -- "No" --> G["Continue up chain, or return undefined"]


- `Object.hasOwn(object, key)` checks the object itself.
- `key in object` checks the object and its prototype chain.

```
???
Variable scope and property lookup are different lookup systems. When a property is found, ask whether it belongs to the object itself or was found higher in its prototype chain.

---

<!-- layout: statement -->
# Worked example: closure and prototype lookup

```javascript
console.log(format(2)); // n=2
function format(value) {
  return `n=${value}`;
}

function makeCounter(label) {
  let count = 0;
  return { next() { count += 1; return `${label}#${count}`; } };
}
const first = makeCounter("A");
const second = makeCounter("B");
console.log(first.next(), first.next(), second.next()); // A#1 A#2 B#1

const base = { describe() { return `base:${this.name}`; } };
const child = Object.create(base);
child.name = "Ada";
console.log(child.describe()); // base:Ada
console.log(Object.hasOwn(child, "describe"), "describe" in child); // false true


```
???
The function declaration is available when the earlier `format` call runs. Each counter factory call has separate closed-over state, while `child.describe` is found on `base` and called with `child` as `this`.

---

<!-- layout: statement -->
# Edge cases: distinguish the mechanisms

- **Shadowing:** `child.describe = ...` creates an own property that takes precedence over the inherited method.
- **Detached methods:** saving `child.describe` and calling it without `child` can change `this`; lexical closures do not make ordinary-function `this` lexical.
- **Null prototype:** `Object.create(null)` has no inherited methods such as `toString`.
- **Declaration timing:** an early `var` read can produce `undefined`; an early `let` or `const` read throws `ReferenceError`.

???
Method lookup and the value of `this` are related but distinct: lookup finds a function, and the call expression supplies its receiver. Check the exact declaration and call form when behavior differs from your expectation.

---

<!-- layout: statement -->
# Choose a model—and a debugging path

| Question | Trace this | Useful check |
|---|---|---|
| Where does a variable name resolve? | Lexical scopes from inner to outer | Find the nearest declaration |
| What value does a callback retain? | The binding its closure can access | Check whether it is shared or updated |
| Where does a property come from? | Object, then prototype chain | Compare `Object.hasOwn` with `in` |

**Trade-offs:** closures make state private but shared mutation can hide call-order dependencies. Prototypes reuse behavior but can make a property’s origin less obvious; for arbitrary-key dictionaries, consider `Map` or a null-prototype object.

???
Write down the binding or lookup path before changing code; this makes a prediction testable. Prefer explicit ownership and mutation when shared state or inherited data could surprise a future reader.

---

<!-- layout: recap -->
# Recap

- **Execution contexts** help trace synchronous calls and returns.
- **Lexical scope** determines name resolution; declaration type determines initialization behavior.
- **Closures** preserve access to surrounding bindings, which may change over time.
- **Prototype lookup** searches own properties first, then inherited properties.
- Use `Object.hasOwn` for own properties and `in` for properties anywhere in the chain.

???
When debugging, first decide whether the question concerns a variable binding, a closure, a call’s `this`, or an object property. Tracing the correct mechanism is more reliable than treating them as one kind of lookup.
