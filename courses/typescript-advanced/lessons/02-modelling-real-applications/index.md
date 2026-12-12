---
title: "Modelling Real Applications with TypeScript"
slug: "02-modelling-real-applications"
number: 2
module: "modelling-real-applications"
summary: "Compose useful types, constrain generic APIs, and model application data and UI state safely."
objectives:
  - "Choose interfaces and type aliases to describe related application data."
  - "Use generic parameters and constraints to preserve useful relationships between values."
  - "Model state with discriminated unions and check every case."
  - "Treat form and API data as untrusted until it has been validated."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "TypeScript Handbook"
    url: "https://www.typescriptlang.org/docs/handbook/intro.html"
  - title: "TypeScript TSConfig Reference"
    url: "https://www.typescriptlang.org/tsconfig/"
  - title: "TypeScript Utility Types"
    url: "https://www.typescriptlang.org/docs/handbook/utility-types.html"
---


## Why this matters

Imagine a checkout page that accepts an email address, submits an order, and displays either a confirmation or an error. A loose JavaScript implementation might represent every outcome with one object:

```js
{ loading: false, orderId: "ord-104", error: "Network error" }
```

This object is contradictory: did the order succeed or fail? If every field is optional, the compiler cannot tell you which fields belong together. A change to the API can leave the page displaying stale data or trying to render a missing order ID.

TypeScript helps when its types describe the rules of the application, not just the shapes of isolated variables. You can represent valid states, compose related data, and require callers to respect the relationship between an input and its output. That makes changes easier to review and incorrect combinations harder to express.

The goal is not to encode every business rule in the type system. It is to make important assumptions visible, then validate anything TypeScript cannot know—especially data arriving from a browser or network.

## Mental model

A TypeScript type is a description checked during development and compilation. It does not, by itself, inspect or change values at runtime. If a server sends malformed JSON, a type annotation cannot repair it. Treat external values as `unknown`, check them, and only then use them as a trusted application type.

Types also work compositionally. A small type can describe an identifier, another can describe a product, and a third can add display-only information. Union types describe alternatives; intersections combine requirements. Generics let one operation preserve relationships across different types.

For example, a function that returns its input should say that the output has the same type as the input. A function that handles a loading state should distinguish it from success and failure. The compiler can then narrow a union as code checks its discriminant.

```mermaid
flowchart LR
  A["External JSON"] --> B["unknown"]
  B --> C["Runtime validation"]
  C --> D["Trusted application type"]
  D --> E["UI state and rendering"]
```

The flow matters: static types help after validation, while runtime checks establish whether external values meet the description.

## Describe and compose data

Use an `interface` or a `type` alias to give a meaningful name to a shape. Both can describe object structures and both participate in TypeScript’s structural type system: a value is compatible when it has the required members, regardless of whether it was declared with that exact name.

An interface is often a clear choice for an object contract that may be extended or implemented. An alias is needed for unions, primitives, tuples, and many other type expressions. The choice is not a runtime distinction; neither creates a JavaScript object or validator.

| Need | Useful form | Example |
|---|---|---|
| Describe a named object contract | `interface` | `interface Product { id: string }` |
| Name a union of alternatives | `type` | `type Result = Success \| Failure` |
| Combine existing requirements | `&` or `extends` | `type PricedProduct = Product & Price` |

Composition helps avoid repeating fields, but should reflect the domain rather than merely reduce line count:

```ts
interface Identified {
  id: string;
}

interface Product extends Identified {
  title: string;
  priceCents: number;
}

type ProductCard = Product & {
  priceLabel: string;
};
```

`ProductCard` requires all of `Product` and `priceLabel`. Intersections combine requirements; they do not mean “either shape.” If two intersected types give the same property incompatible types, the result can be difficult or impossible to use. Prefer a clear shared base or a union when values are alternatives.

An object property can be optional with `?`, but optional means that the property may be absent. It does not mean “present but empty,” nor does it express a relationship such as “this field exists only on success.” Use a union for that relationship.

## Reuse behavior with generics and constraints

A generic type parameter lets a function or type describe a relationship without choosing one concrete type in advance. Consider an identity function: whatever type goes in should be the type that comes out.

```ts
function identity<T>(value: T): T {
  return value;
}
```

When called with a string, `T` is inferred as `string`; when called with a product, it is inferred as that product type. The caller normally does not need to supply the type argument.

A constraint limits which types are accepted while preserving the specific type information. Suppose a helper reads an identifier. It can accept any value with an `id` while returning the exact input type:

```ts
function withId<T extends { id: string }>(value: T): T {
  return value;
}
```

`T extends { id: string }` means that `T` must satisfy at least that shape. It does not replace `T` with the smaller shape. The return type remains `T`, so extra fields are retained in the type.

Use a generic when an operation genuinely relates types—for example, mapping values while preserving a collection’s element type, or returning the same object type it receives. Do not add a type parameter just to make a function look reusable. If it does not appear in a useful relationship between inputs and outputs, it may add complexity without helping callers.

A constraint is also not runtime validation. It checks code that TypeScript can see; it cannot prove that an `unknown` object from a server has an `id`. Validate that object before passing it to a constrained function.

```json
{
  "type": "stackshade-animation",
  "title": "A generic preserves the input type",
  "frames": [
    { "caption": "A string enters", "code": "identity<string>(\"sku-7\")" },
    { "caption": "T is inferred as string", "code": "function identity<T>(value: T): T" },
    { "caption": "The result remains a string", "code": "const id: string = identity(\"sku-7\")" }
  ]
}
```

## Represent alternatives with discriminated unions

A union says that a value can be one of several types. Give each alternative a shared property with a distinct literal value, often called a discriminant:

```ts
type LoadState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "success"; products: Product[] }
  | { status: "error"; message: string };
```

The `status` field identifies the active case. After checking `state.status`, TypeScript narrows the value. In the success case, `products` is available; in the error case, `message` is available. A single object with optional `products` and `message` fields would permit combinations that make no sense.

An exhaustive check makes adding a new case visible at existing decision points:

```ts
function assertNever(value: never): never {
  throw new Error(`Unexpected value: ${value}`);
}

function describe(state: LoadState): string {
  switch (state.status) {
    case "idle":
      return "Ready";
    case "loading":
      return "Loading";
    case "success":
      return `${state.products.length} products`;
    case "error":
      return state.message;
    default:
      return assertNever(state);
  }
}
```

When every member is handled, `state` in the default branch is `never`. If you later add a `"cancelled"` case, the call to `assertNever` becomes a type error until you decide how to handle it. This is more reliable than silently falling through to a generic message.

```mermaid
stateDiagram-v2
  [*] --> idle
  idle --> loading
  loading --> success
  loading --> error
  error --> loading
```

The diagram describes possible transitions, but a union alone does not enforce every transition. If your application must prevent `idle` from moving directly to `success`, put that rule in the transition logic or model a more specific API. Types describe states; they do not automatically verify the entire history of a program.

```json
{
  "type": "stackshade-animation",
  "title": "Narrowing a UI state",
  "frames": [
    { "caption": "State may be loading or successful", "code": "LoadState" },
    { "caption": "Check the discriminant", "code": "if (state.status === \"success\")" },
    { "caption": "Use fields for that case", "code": "state.products.length" }
  ]
}
```

## Type APIs, forms, and UI state

A form is an input boundary. Browser form controls provide strings, even when a field represents a number. Convert and validate those strings before treating them as application data. For instance, a quantity field should be checked for a positive integer; calling `Number()` alone does not establish that rule.

An API response is another boundary. JSON parsing tells you that the response is syntactically JSON, not that it matches your expected TypeScript type. Prefer to begin with `unknown`, then validate the fields you need. A type assertion such as `value as Product` only tells the compiler to trust you; it does not check the value.

For UI state, use a discriminated union to keep mutually exclusive situations separate. For request inputs, use a named object type so the API contract can be reused by the form handler and request function. Keep server response types distinct from UI state when their responsibilities differ: the server might report a rejection code, while the UI needs a message suitable for a person.

```mermaid
flowchart TD
  A["Form strings"] --> B["Parse and validate"]
  B -->|valid| C["Typed request"]
  B -->|invalid| D["Field errors"]
  C --> E["API response as unknown"]
  E --> F["Validate response"]
  F --> G["Success or error UI state"]
```

Validation should match the requirements of the application. A simple check can reject obviously malformed input, but it should not be described as complete email or business-rule validation unless it actually implements those rules. Server-side validation remains necessary for requests that affect server data.

## Worked example

Build a small checkout flow. The form starts with strings, the response begins as untrusted data, and the UI renders a success or error state. The example uses a mock response so it runs without a server.

**Step 1: Define the API result and UI state.** These unions keep success and failure fields associated with the right case.

**Step 2: Validate the external response.** The parser accepts `unknown` and returns either a checked result or `null`.

**Step 3: Convert the result into UI state.** A switch handles every API result, and the renderer handles every UI state.

Save this as `lesson.ts`:

```ts
type ApiResult =
  | { kind: "accepted"; orderId: string }
  | { kind: "rejected"; reason: "invalid" | "unavailable" };

type CheckoutState =
  | { status: "idle" }
  | { status: "submitting" }
  | { status: "success"; orderId: string }
  | { status: "error"; message: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseApiResult(value: unknown): ApiResult | null {
  if (!isRecord(value)) return null;

  if (value.kind === "accepted" && typeof value.orderId === "string") {
    return { kind: "accepted", orderId: value.orderId };
  }

  if (
    value.kind === "rejected" &&
    (value.reason === "invalid" || value.reason === "unavailable")
  ) {
    return { kind: "rejected", reason: value.reason };
  }

  return null;
}

function assertNever(value: never): never {
  throw new Error(`Unexpected value: ${value}`);
}

function toState(result: ApiResult): CheckoutState {
  switch (result.kind) {
    case "accepted":
      return { status: "success", orderId: result.orderId };
    case "rejected":
      return {
        status: "error",
        message:
          result.reason === "invalid"
            ? "Check the checkout details."
            : "Checkout is temporarily unavailable.",
      };
    default:
      return assertNever(result);
  }
}

function render(state: CheckoutState): string {
  switch (state.status) {
    case "idle":
      return "Ready to check out.";
    case "submitting":
      return "Submitting order...";
    case "success":
      return `Order confirmed: ${state.orderId}`;
    case "error":
      return `Checkout failed: ${state.message}`;
    default:
      return assertNever(state);
  }
}

// A real application would obtain this value from an API response.
const rawResponse: unknown = { kind: "accepted", orderId: "ord-104" };
const result = parseApiResult(rawResponse);

const state: CheckoutState = result
  ? toState(result)
  : { status: "error", message: "The server returned an unexpected response." };

console.log(render(state));
```

To run it in an npm project, install TypeScript and compile the file:

```sh
npm install --save-dev typescript
npx tsc --strict --target ES2022 --module commonjs --outDir dist lesson.ts
node dist/lesson.js
```

Expected output:

```text
Order confirmed: ord-104
```

The parser checks the discriminant and the fields used by each case. A response such as `{ kind: "accepted" }` fails validation because it lacks a string `orderId`; it becomes the UI’s unexpected-response error instead of being treated as a successful order. This parser only validates the fields in this small example. A real API may require checks for more fields, ranges, or relationships.

When using `fetch`, keep the same boundary: parse the response body, treat it as `unknown`, and pass it through an appropriate validator. Do not rely on a compile-time annotation to establish what the server actually sent.

## Trade-offs and failure modes

More precise types can prevent invalid combinations, but they do not eliminate runtime failures. A server can change, a browser can provide unexpected input, and a programmer can use an assertion to bypass checking. Decide which boundaries need validation and make those checks part of the executable program.

Avoid making every field optional in the name of flexibility. Optional fields are appropriate when absence is a real part of the domain, but they can make consumers check for many unrelated combinations. If fields belong to distinct cases, a union often says more with less ambiguity.

Generics are useful when they preserve a relationship. Too many generic parameters can make errors hard to read and callers hard to use. Start with the smallest type that communicates the contract. Add a constraint when the implementation needs a capability, not just because a type parameter exists.

Finally, exhaustive checks make code respond to changes, but they need to be placed where decisions are made. A union declaration does not force every function in the application to handle every case if a function never examines that union.

## Common mistakes

- **Using an assertion as validation.** `JSON.parse(text) as Product` does not check product fields. Parse into `unknown` and inspect the data.
- **Using optional fields for alternatives.** `{ loading?: boolean; error?: string; data?: Product[] }` permits contradictory combinations. Model the states as a union.
- **Forgetting that a union needs narrowing.** A value of type `Success | Failure` does not expose properties unique to `Success` until you check which case it is.
- **Assuming a generic constraint changes runtime values.** `T extends { id: string }` is a static requirement. It does not add an `id` property to an object.
- **Overusing intersections.** `A & B` requires both shapes. Use `A | B` when a value may be one shape or the other.
- **Treating browser input as already converted.** A numeric-looking form value is still text until your code parses it and checks the result.
- **Skipping the default exhaustive check.** A plain `default` branch can conceal a newly added union member. Passing the remaining value to a `never` helper lets the compiler catch that omission.

## In an interview

If asked how you would model request state, explain why a union is safer than one object with several optional fields. Show that each case has a discriminant and only the fields it needs. Then describe how a `switch` narrows the value and how an exhaustive check helps when another case is added.

If asked about generics, give a relationship rather than a slogan: “This function accepts an item with an ID and returns the same specific item type, including any additional fields.” Explain that the constraint supports the implementation without discarding that additional information.

For API data, make the static/runtime distinction explicit. A declared interface is not proof that JSON matches it. Describe where you validate, what you check, and what your code does when validation fails. A concise, honest boundary is stronger than claiming that TypeScript makes external data safe automatically.

## Practice

1. Add a `"cancelled"` state to `CheckoutState`. Update `render` so the compiler accepts the change. Decide what message the UI should display.
2. Change `rawResponse` to `{ kind: "accepted" }`. Confirm that the parser rejects it and the UI displays the unexpected-response message.
3. Add a generic `getById` function for an array of values with string IDs. Preserve the element type in its return value, and decide how to represent “not found.”
4. Sketch a form result union with separate `"valid"` and `"invalid"` cases. Keep parsed values on the valid case and field errors on the invalid case.

## Recap

Use interfaces and aliases to name application concepts, and compose them where the domain has shared structure. Use generics when a reusable operation preserves a relationship between types; constrain them only as needed. Use discriminated unions to represent alternatives and exhaustive checks to reveal missing cases. Treat form and API values as untrusted until runtime validation establishes that they meet your application’s requirements.

## Further reading

- [Object Types](https://www.typescriptlang.org/docs/handbook/2/objects.html) — interfaces, type aliases, and object composition.
- [Everyday Types](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html) — unions and common type forms.
- [Generics](https://www.typescriptlang.org/docs/handbook/2/generics.html) — type parameters and constraints.
- [Narrowing](https://www.typescriptlang.org/docs/handbook/2/narrowing.html) — control-flow analysis and discriminated unions.
