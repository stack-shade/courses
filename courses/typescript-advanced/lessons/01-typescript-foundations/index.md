---
title: "TypeScript Foundations: Types, Inference, and Safer Data"
slug: "01-typescript-foundations"
number: 1
module: "typescript-foundations"
summary: "Build a practical foundation in TypeScript by modeling everyday data, understanding inference, and using narrowing to make code safer to change."
objectives:
  - "Explain how static checks help catch mistakes before code runs."
  - "Read inferred types and annotate primitives, objects, and function contracts."
  - "Model alternatives with unions and combine requirements with intersections."
  - "Narrow union values with checks and discriminant properties."
  - "Use tuples and readonly types to express fixed-shape and non-mutating APIs."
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

Imagine a shop checkout function that expects a price in cents but receives a string such as `"2500"`. JavaScript may let that value travel through several functions before arithmetic or formatting produces a confusing result. The eventual fix might be small; finding which layer accepted the wrong shape can be the expensive part.

TypeScript lets you describe important expectations in code. A checker can then report incompatible assignments and calls before you run the program. That feedback is especially useful as a project grows: a changed field or function signature can reveal other places that need attention.

Types do not prove that a program has no bugs, and they do not automatically check data arriving from a network or a user. They are a tool for making assumptions visible and catching certain mistakes during development. You still need runtime checks for values that enter from outside the typed program.

A useful way to picture the development loop is:

```mermaid
flowchart LR
  A[Write JavaScript-shaped code] --> B[Describe expectations with types]
  B --> C[Run the TypeScript checker]
  C --> D{Type errors?}
  D -- Yes --> E[Review and fix the mismatch]
  E --> C
  D -- No --> F[Run and test the program]
```

## Mental model

TypeScript is a static checker for JavaScript. It analyzes source code and reports places where the types it can determine do not fit together. Depending on your tools, a separate build step may also produce JavaScript; the type annotations themselves are not runtime checks.

A type is best thought of as a set of values that can be used in a particular way. If a function accepts `number`, passing a string is a mismatch. If a value has a union type, it may be one of several alternatives, so code must establish which alternative it has before using alternative-specific fields.

TypeScript mostly uses structural typing: compatibility is based on the members a value has, rather than on a named declaration having a particular identity. This is convenient for JavaScript objects, but it means a type is not an exact schema or a security boundary.

```mermaid
flowchart TD
  A[Value has a type] --> B{Does code need a particular member?}
  B -- Yes --> C[Check the member is available]
  B -- No --> D[Use the value within its known type]
  C --> E[Use an appropriate guard or contract]
```

The examples in this lesson assume you are checking TypeScript source in a project where TypeScript is installed. Exact compiler options vary by project; the command in the worked example explicitly selects strict checking.

```json
{
  "animation": "From value to checked use",
  "frames": [
    {"label": "Value", "description": "A value enters the program with a known or declared type."},
    {"label": "Check", "description": "The checker compares the value with the operation being attempted."},
    {"label": "Use", "description": "Code uses the value after the required type relationship is established."}
  ]
}
```

## Why static types help at scale

Without shared contracts, a field can be renamed in one file while callers continue to use its old name. A checker can identify affected calls when the relevant code is part of the checked program. That makes types useful as a coordination tool: they describe what one piece of code expects from another.

A type annotation is not automatically better than inference. An annotation is most useful when it clarifies a boundary: a function’s input and output, a public API, or a value whose intended type is not obvious. Repeating a type that the compiler already infers can add noise and can make later changes more laborious.

Consider this contract:

```ts
function centsToDollars(cents: number): number {
  return cents / 100;
}
```

The annotations state what callers should provide and what they receive. They do not establish that `cents` is non-negative, an integer, or a valid price. Those are additional business rules and may require runtime checks.

Static checking also has a boundary. JavaScript files, unchecked dependencies, unsafe assertions, and values typed as `any` can all reduce what the checker can tell you. A clean type-check is useful evidence about checked code—not proof that every runtime value is valid.

## Inference, primitives, and object types

TypeScript often infers types from initial values and surrounding context. For example:

```ts
const attempts = 3;       // inferred as a numeric literal type in some contexts
let remaining = 3;        // generally widened to number
const label = "Ready";    // generally inferred as the literal "Ready"
```

The important distinction is not that `const` always makes an entire value immutable. It prevents reassignment of that binding. An object stored in a `const` can still have mutable properties unless its type says otherwise.

Common primitive types include `string`, `number`, `boolean`, `bigint`, `symbol`, `null`, and `undefined`. Use lowercase primitive names such as `string` and `number` for ordinary annotations. `unknown` represents a value whose type you do not yet know; you must narrow it before using it as a more specific type. `any` disables many checks and should be used deliberately.

Object types describe members and their types:

```ts
type User = {
  id: string;
  displayName: string;
  email?: string;
};
```

Here, `email?` means the property may be absent. When reading it, code must account for the possibility that its value is `undefined`. This is different from saying every object has an `email` whose value is always a string.

| Type form | What it expresses | Example |
|---|---|---|
| Primitive | A basic value category | `number` |
| Object | A set of named properties | `{ id: string }` |
| Optional property | A property that may be absent | `{ email?: string }` |
| Union | One of several alternatives | `string \| number` |
| Tuple | A fixed sequence of positions | `[number, string]` |

## Unions, intersections, and narrowing

A union uses `|` to say that a value may be one of several types. The code that receives it must be safe for all alternatives until it narrows the value.

```ts
function showId(id: string | number): string {
  if (typeof id === "string") {
    return id.toUpperCase();
  }
  return id.toFixed(0);
}
```

The `typeof` check narrows `id` inside each branch. Other useful narrowing tools include `in`, equality checks, truthiness checks, and a `switch` on a shared literal property.

For object alternatives, a discriminated union is often clear and reliable. Each variant has a common property—often called a discriminant—with a different literal value:

```ts
type Delivery =
  | { kind: "pickup"; location: string }
  | { kind: "courier"; address: string; trackingCode: string };
```

Checking `delivery.kind` tells the checker which fields are available in that branch. A good discriminant also makes invalid combinations harder to express: a pickup delivery does not accidentally carry courier-only fields as required data.

An intersection uses `&` to combine requirements. A value of type `A & B` must satisfy both `A` and `B`. For instance, a receipt might combine receipt fields with audit fields:

```ts
type ReceiptFields = { id: string; totalCents: number };
type AuditFields = { createdAt: Date };
type AuditedReceipt = ReceiptFields & AuditFields;
```

An intersection is not the same as a union: a union permits either alternative, while an intersection requires the combined members. Intersections can become confusing when the combined types contain incompatible properties. If two requirements give the same property incompatible types, the resulting type may be impossible to satisfy.

This diagram shows the narrowing idea for a discriminated union:

```mermaid
flowchart TD
  A[Delivery union] --> B{Inspect kind}
  B -- pickup --> C[Use location]
  B -- courier --> D[Use address and trackingCode]
  C --> E[Return branch result]
  D --> E
```

```json
{
  "animation": "Narrow a delivery union",
  "frames": [
    {"label": "Before check", "description": "The value may represent pickup or courier delivery."},
    {"label": "Inspect discriminant", "description": "Read the shared kind property."},
    {"label": "Inside branch", "description": "Use only the fields supported by the selected variant."}
  ]
}
```

## Functions, tuples, and readonly data

A function type describes inputs and a return value. An explicit return type is helpful when it communicates a contract or when you want the checker to catch an accidental change in what the function returns. Otherwise, TypeScript can often infer the return type from the body.

Optional parameters and optional object properties both require callers or implementations to account for missing values. A default parameter supplies a value when an argument is omitted or `undefined`, but it does not validate arbitrary runtime input. A function that accepts external data still needs a validation strategy.

A tuple is an array type with a known position and type for each element. It is useful for small fixed-shape sequences:

```ts
type Coordinates = readonly [latitude: number, longitude: number];

function formatCoordinates([latitude, longitude]: Coordinates): string {
  return `${latitude}, ${longitude}`;
}
```

This is more informative than `number[]`, which says only that the elements are numbers and does not express the two named positions. Tuples can still be misused if values are supplied in the wrong order, so use an object when named fields make the data easier to understand.

`readonly` expresses a restriction on mutation through a particular typed reference. A parameter typed as `readonly CartLine[]` cannot be changed with operations such as `push` inside the function. A `readonly` property similarly prevents assignment through that typed reference. These are compile-time restrictions, not runtime freezing: another reference may still mutate the underlying object, and nested objects are not made deeply readonly automatically.

## Worked example

The checkout example combines object types, unions, intersections, function contracts, a tuple, and readonly data. Its assumptions are explicit: prices are integer cents, quantities are positive safe integers, and the computed total must remain a safe integer. It does not attempt to validate the shape of raw network data; that must happen before values are treated as `CartLine`.

Save this as `lesson.ts`:

```ts
type Product = Readonly<{
  sku: string;
  priceCents: number;
}>;

type CartLine = Readonly<{
  product: Product;
  quantity: number;
}>;

type Payment =
  | { kind: "card"; last4: string }
  | { kind: "cash" };

type Receipt = {
  kind: "receipt";
  id: string;
  totalCents: number;
  payment: Payment;
} & {
  createdAt: Date;
};

type CheckoutResult =
  | { ok: true; receipt: Receipt }
  | {
      ok: false;
      reason: "empty" | "invalid-line" | "amount-too-large";
    };

function assertNever(value: never): never {
  throw new Error(`Unexpected value: ${String(value)}`);
}

function paymentLabel(payment: Payment): string {
  switch (payment.kind) {
    case "card":
      return `card ending ${payment.last4}`;
    case "cash":
      return "cash";
    default:
      return assertNever(payment);
  }
}

function checkout(
  lines: readonly CartLine[],
  payment: Payment
): CheckoutResult {
  if (lines.length === 0) {
    return { ok: false, reason: "empty" };
  }

  let totalCents = 0;

  for (const line of lines) {
    const { priceCents } = line.product;
    const { quantity } = line;

    if (
      !Number.isSafeInteger(priceCents) ||
      priceCents < 0 ||
      !Number.isSafeInteger(quantity) ||
      quantity <= 0
    ) {
      return { ok: false, reason: "invalid-line" };
    }

    const lineTotal = priceCents * quantity;
    const nextTotal = totalCents + lineTotal;

    if (
      !Number.isSafeInteger(lineTotal) ||
      !Number.isSafeInteger(nextTotal)
    ) {
      return { ok: false, reason: "amount-too-large" };
    }

    totalCents = nextTotal;
  }

  return {
    ok: true,
    receipt: {
      kind: "receipt",
      id: "R-100",
      totalCents,
      payment,
      createdAt: new Date("2025-01-01T00:00:00.000Z")
    }
  };
}

type Coordinates = readonly [latitude: number, longitude: number];

function formatCoordinates([latitude, longitude]: Coordinates): string {
  return `${latitude}, ${longitude}`;
}

const lines: readonly CartLine[] = [
  { product: { sku: "MUG-1", priceCents: 1250 }, quantity: 2 }
];

const result = checkout(lines, { kind: "card", last4: "4242" });

if (result.ok) {
  console.log(
    `Total: ${result.receipt.totalCents} cents; pay by ${paymentLabel(
      result.receipt.payment
    )}`
  );
}

const store: Coordinates = [51.5, -0.12];
console.log(`Location: ${formatCoordinates(store)}`);
```

The flow is deliberate:

1. `Payment` lists two possible payment methods. `paymentLabel` narrows on `kind`, so the card branch can read `last4` and the cash branch does not need it.
2. `Receipt` uses an intersection to require both receipt data and `createdAt`.
3. `CheckoutResult` is a discriminated union. Checking `result.ok` narrows to success or failure; the success branch can safely read `receipt`.
4. `checkout` accepts a readonly array and does not mutate it. Its runtime checks enforce numeric rules that the types alone cannot express.
5. `assertNever` makes the payment switch exhaustive: if another variant is added, the switch needs to handle it before the function type-checks.

With TypeScript installed in your project, run:

```sh
npx tsc --strict --target ES2020 --module commonjs lesson.ts
node lesson.js
```

Expected output:

```text
Total: 2500 cents; pay by card ending 4242
Location: 51.5, -0.12
```

The explicit compiler flags make this example’s checking and output target clear. In a real project, configure and review the project’s compiler settings rather than assuming these flags match its requirements.

## Trade-offs and failure modes

Types add useful information, but they also create work. A type that mirrors every internal detail can make a small refactor touch many files. Prefer contracts that communicate meaningful expectations rather than annotations on every local variable.

Static types also have limits. TypeScript types are erased from emitted JavaScript, so a type declaration does not check a JSON response at runtime. A type assertion such as `value as User` tells the checker to trust the programmer; it does not inspect the value. For external input, begin with a safe boundary—often `unknown`—and validate the shape before treating it as a trusted domain value.

A further limit is JavaScript’s numeric model. `number` includes fractional values and values outside the safe integer range. If your domain needs whole cents or bounded quantities, check those requirements at runtime, as the example does. For very large or precise financial values, choose a representation and arithmetic strategy suited to the domain.

## Common mistakes

- **Assuming annotations validate input.** `const user: User = JSON.parse(text)` does not prove the parsed data matches `User`. Parse, validate, then use the validated value.
- **Using `any` to quiet errors.** It can make follow-on operations unchecked. Prefer `unknown` when a value’s shape is not yet established.
- **Confusing `|` and `&`.** A union means one alternative; an intersection means all combined requirements.
- **Treating `const` as deep immutability.** It stops rebinding the variable, not mutation of its object’s properties.
- **Overusing type assertions.** Assertions remove a complaint without changing runtime data. Look for a missing guard or a weak boundary instead.
- **Forgetting optional values.** An optional property may be absent, so code should handle `undefined` before relying on it.
- **Writing a broad union without narrowing.** If a field is available only on one variant, check a discriminant or another reliable condition first.

## In an interview

**When are union types useful?** They represent values that can be one of several alternatives. If the alternatives have a discriminant, a `switch` can make the cases explicit and support exhaustive handling.

**How do union and intersection types differ?** A union accepts values matching at least one alternative. An intersection combines requirements, so a value must meet both sides.

**Does TypeScript validate a server response?** No. TypeScript checks code using its static information. A response arrives at runtime, so the application needs runtime validation before trusting its shape.

**Why use `readonly`?** It documents and checks that a function should not mutate data through a given reference. It does not freeze the value at runtime or guarantee deep immutability.

## Practice

1. Add an `"online"` payment variant with a `provider` field. Update `paymentLabel` to handle it, and confirm the exhaustive check points to the missing case before you add the branch.
2. Add a `discountCents` field to `Product`. Decide whether it is required or optional, then update the checkout calculation. State the rule for discounts greater than the price.
3. Write a function that accepts `unknown` and returns whether a value is a valid `Coordinates` tuple. Check that it has exactly two numeric entries, then consider whether your application also needs bounds for latitude and longitude.
4. Change the checkout parameter to a mutable `CartLine[]`. Compare the contract with the readonly version. Which one better communicates what the function actually does?

For each change, run the checker and test edge cases such as an empty cart, a zero quantity, a negative price, and a total that exceeds the safe integer range.

## Recap

Types describe expectations that the checker can use; inference often supplies those types without extra annotations. Object types model named fields, unions model alternatives, and intersections combine requirements. Narrowing establishes which union alternative is present. Function signatures, tuples, and readonly references make contracts clearer, but none of these constructs validates external data or freezes values at runtime.

## Further reading

- [Everyday Types](https://www.typescriptlang.org/docs/handbook/2/everyday-types.html) — primitive, object, and common type forms.
- [Narrowing](https://www.typescriptlang.org/docs/handbook/2/narrowing.html) — control-flow analysis and type guards.
- [Object Types](https://www.typescriptlang.org/docs/handbook/2/objects.html) — optional properties, readonly properties, and related object features.
- [TSConfig: `strict`](https://www.typescriptlang.org/tsconfig#strict) — the compiler option controlling the strict family of checks.
