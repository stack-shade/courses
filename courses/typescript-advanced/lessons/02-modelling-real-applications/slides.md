<!-- layout: title -->
# Modelling Real Applications with TypeScript
### Module 2 · TypeScript from Zero to Advanced
Compose useful types, preserve relationships, and validate boundaries.

???
Today we will model application data and UI states so invalid combinations are harder to express. We will also separate compile-time guarantees from runtime validation.

---

<!-- layout: statement -->
# Lesson slide 2
## Types describe; checks establish

```mermaid
flowchart LR
  A["External JSON"] --> B["unknown"]
  B --> C["Runtime validation"]
  C --> D["Trusted application type"]
  D --> E["UI state and rendering"]


TypeScript checks your code; it does not inspect or repair incoming values.

```
???
External values should begin as `unknown`, not as a type you hope they match. Runtime checks establish whether they meet the requirements of your application. Static types then help you work with validated values.

---

<!-- layout: statement -->
# Lesson slide 3
## Name and compose domain shapes

- Use an `interface` for a named object contract; use a `type` alias for unions and other type expressions.
- Both describe shapes checked structurally, not runtime objects or validators.

```typescript
interface Identified { id: string }
interface Product extends Identified { title: string; priceCents: number }
type ProductCard = Product & { priceLabel: string }
type Result = { kind: 'ok' } | { kind: 'error'; message: string }


`&` requires both shapes; `|` represents alternatives.

```
???
Choose the form that makes the domain contract clear. An intersection adds requirements, while a union describes possible alternatives. Optional properties are appropriate when a field can truly be absent, not as a substitute for distinct states.

---

<!-- layout: statement -->
# Lesson slide 4
## Generics preserve useful relationships

```typescript
function identity<T>(value: T): T {
  return value;
}

function withId<T extends { id: string }>(value: T): T {
  return value;
}

const item = withId({ id: 'p-1', title: 'Lamp' });
// item retains both id and title


A constraint requires a capability while `T` preserves the specific input type.

```
???
Use a generic when an operation relates its input and output types. Here, `withId` accepts values with a string `id` and returns the same specific type, including extra fields. A constraint is a static requirement, not runtime validation.

---

<!-- layout: statement -->
# Lesson slide 5
## Discriminated unions make states explicit

```typescript
type LoadState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; products: string[] }
  | { status: 'error'; message: string };

function assertNever(value: never): never {
  throw new Error(`Unexpected value: ${value}`);
}


Switch on `status` to narrow the state, then pass the remaining case to `assertNever`.

```
???
The discriminant identifies the active case, so success-only and error-only fields are available in the right branches. An exhaustive check makes a newly added case visible when existing decision logic has not been updated. A union describes states, but does not by itself enforce every possible transition.

---

<!-- layout: statement -->
# Lesson slide 6
## Treat forms and APIs as boundaries

- Form controls provide strings: parse values and validate rules such as “positive integer.”
- JSON parsing establishes syntax, not that a response matches your application type.
- Start external data as `unknown`; check the fields you use before trusting it.
- An assertion such as `value as Product` tells the compiler to trust you—it checks nothing at runtime.

???
A number-looking form value is still text until your code parses and validates it. Likewise, a response from a server remains untrusted even if you annotate it as a TypeScript type. Keep server-side validation for requests that affect server data.

---

<!-- layout: statement -->
# Lesson slide 7
## Worked example: validate, then render

```typescript
type ApiResult =
  | { kind: 'accepted'; orderId: string }
  | { kind: 'rejected'; reason: 'invalid' | 'unavailable' };
type CheckoutState =
  | { status: 'idle' }
  | { status: 'submitting' }
  | { status: 'success'; orderId: string }
  | { status: 'error'; message: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}
function parseApiResult(value: unknown): ApiResult | null {
  if (!isRecord(value)) return null;
  if (value.kind === 'accepted' && typeof value.orderId === 'string')
    return { kind: 'accepted', orderId: value.orderId };
  if (value.kind === 'rejected' &&
      (value.reason === 'invalid' || value.reason === 'unavailable'))
    return { kind: 'rejected', reason: value.reason };
  return null;
}
function assertNever(value: never): never {
  throw new Error(`Unexpected value: ${value}`);
}
function toState(result: ApiResult): CheckoutState {
  switch (result.kind) {
    case 'accepted': return { status: 'success', orderId: result.orderId };
    case 'rejected': return { status: 'error', message: result.reason };
    default: return assertNever(result);
  }
}
function render(state: CheckoutState): string {
  switch (state.status) {
    case 'idle': return 'Ready to check out.';
    case 'submitting': return 'Submitting order...';
    case 'success': return `Order confirmed: ${state.orderId}`;
    case 'error': return `Checkout failed: ${state.message}`;
    default: return assertNever(state);
  }
}
const rawResponse: unknown = { kind: 'accepted', orderId: 'ord-104' };
const result = parseApiResult(rawResponse);
const state: CheckoutState = result
  ? toState(result)
  : { status: 'error', message: 'Unexpected server response.' };
console.log(render(state));


Run with `npx tsc --strict --target ES2022 --module commonjs --outDir dist lesson.ts && node dist/lesson.js` → `Order confirmed: ord-104`.

```
???
The parser checks the discriminant and the fields required for each API result. If validation fails, the program selects an error state instead of treating the response as a successful order. The renderer handles every UI state explicitly.

---

<!-- layout: statement -->
# Lesson slide 8
## Trade-offs and common mistakes

| Avoid | Prefer |
|---|---|
| Optional fields for unrelated outcomes | A discriminated union for distinct cases |
| `as Product` as a substitute for checking JSON | Validate `unknown` at the boundary |
| `A & B` when a value may be either shape | Use `A | B` for alternatives |
| Extra generics that preserve no useful relationship | The smallest type that communicates the contract |
| A catch-all default that hides new cases | An exhaustive `never` check where decisions are made |

???
Precise types reduce invalid combinations, but they do not eliminate runtime failures or validate external data. Optional fields are useful when absence is part of the domain; otherwise, they can create ambiguous combinations. Add generic parameters and constraints only when they help express a real relationship or capability.

---

<!-- layout: statement -->
# Lesson slide 9
## Practise the model

1. Add a `cancelled` checkout state and update the renderer until the exhaustive check passes.
2. Try `{ kind: 'accepted' }` as the response; confirm it is rejected and produces an error state.
3. Write a generic `getById` for values with string IDs, preserving the element type and choosing a “not found” result.
4. Sketch a form result union with parsed values for `valid` and field errors for `invalid`.

???
These exercises connect type design to changes you might make in a real application. Pay attention to what each case guarantees and what your code should do when validation fails. Use the compiler feedback to find decision points that need updating.

---

<!-- layout: recap -->
# Lesson slide 10
## Model the rules that matter

- Name and compose data with interfaces and aliases.
- Use generics to preserve useful input-output relationships.
- Represent alternatives with discriminated unions and check every case.
- Validate form and API values at runtime before trusting them.

???
Types communicate application assumptions and help make invalid combinations harder to express. Generics preserve relationships, while discriminated unions make alternatives explicit. Runtime validation remains essential at form and network boundaries.
