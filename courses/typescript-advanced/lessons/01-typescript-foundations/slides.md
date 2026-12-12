<!-- layout: title -->
# TypeScript foundations
## Types, inference, and safer data

**Module 1 · 35 minutes**

From JavaScript expectations to safer changes

???
We will model everyday data and make assumptions visible to TypeScript’s checker. We will also see where static types stop and runtime validation begins.

---

<!-- layout: statement -->
# Types are checked expectations

- TypeScript checks source code and reports mismatches it can determine before the program runs.
- Type annotations are erased; they are not runtime validation.
- Structural compatibility is based on members a value has.
- A clean check is evidence about checked code, not proof that every runtime value is valid.

???
Think of a type as a description of how code expects to use a value. External data still needs runtime checks before the program can trust its shape.

---

<!-- layout: statement -->
# Let inference do routine work

- `const attempts = 3` and `let remaining = 3` can have different inferred types.
- Annotate useful boundaries, such as function inputs, outputs, and public APIs.
- Object types describe named fields; `email?` means the property may be absent.
- Use `unknown` for a value whose shape is not established; `any` disables many checks.
- `const` prevents rebinding, not mutation of an object’s properties.

???
Inference often supplies clear types without extra annotations. Add annotations where they communicate a contract or clarify intent, and account for optional values when reading them.

---

<!-- layout: statement -->
# Union or intersection?

| Form | Meaning | Example |
|---|---|---|
| Union `A \| B` | One of several alternatives | `string \| number` |
| Intersection `A & B` | Requirements from both types | `{ id: string } & { createdAt: Date }` |

- A union needs narrowing before using members specific to one alternative.
- An intersection requires the combined members; incompatible shared properties can make it impossible to satisfy.

???
A union describes alternatives, while an intersection combines requirements. Keep that distinction in mind when modeling data and choosing checks.

---

<!-- layout: statement -->
# Narrow alternatives with a discriminant

```mermaid
flowchart TD
  A[Delivery: pickup or courier] --> B{Inspect kind}
  B -- pickup --> C[Use location]
  B -- courier --> D[Use address and trackingCode]
  C --> E[Return branch result]
  D --> E


A shared literal property such as `kind` lets a `switch` identify the available fields in each branch.

???
Before the check, the delivery could be either variant. Inspecting its discriminant narrows the type, so each branch can use only the fields supported by that variant.
```

---

<!-- layout: statement -->
# Functions, tuples, and readonly data

- Function signatures describe inputs and return values; inference can often supply the return type.
- A tuple expresses a fixed sequence, such as `readonly [latitude: number, longitude: number]`.
- `readonly CartLine[]` prevents mutation through that typed reference.
- Readonly is a compile-time restriction, not runtime freezing or automatic deep immutability.
- Choose an object instead of a tuple when named fields make the data clearer.

???
Function contracts make expectations clearer at boundaries. Tuples and readonly types add useful shape and mutation constraints, but neither validates or freezes runtime values.

---

<!-- layout: statement -->
# Worked example: checkout total

```typescript
type Payment =
  | { kind: 'card'; last4: string }
  | { kind: 'cash' };

type Line = Readonly<{ priceCents: number; quantity: number }>;
type Result =
  | { ok: true; totalCents: number; payment: Payment }
  | { ok: false; reason: 'empty' | 'invalid-line' | 'amount-too-large' };

function checkout(lines: readonly Line[], payment: Payment): Result {
  if (lines.length === 0) return { ok: false, reason: 'empty' };
  let totalCents = 0;
  for (const line of lines) {
    if (!Number.isSafeInteger(line.priceCents) || line.priceCents < 0 ||
        !Number.isSafeInteger(line.quantity) || line.quantity <= 0) {
      return { ok: false, reason: 'invalid-line' };
    }
    const next = totalCents + line.priceCents * line.quantity;
    if (!Number.isSafeInteger(next)) return { ok: false, reason: 'amount-too-large' };
    totalCents = next;
  }
  return { ok: true, totalCents, payment };
}

const result = checkout([{ priceCents: 1250, quantity: 2 }], { kind: 'cash' });
if (result.ok) console.log(result.totalCents);


Run: `npx tsc --strict --target ES2020 --module commonjs lesson.ts && node lesson.js` → `2500`

???
This compact example checks numeric business rules at runtime while types describe the accepted data and result shapes. Save it as `lesson.ts` and run the command to type-check, compile, and execute it.
```

---

<!-- layout: statement -->
# Follow the contracts through the example

- `Payment` is a discriminated union; checking `kind` identifies its variant.
- `Result` narrows on `ok`, so the success branch can read `totalCents`.
- An intersection such as `ReceiptFields & AuditFields` requires both sets of members.
- Runtime checks enforce safe integer prices and positive quantities; types alone do not.
- An exhaustive `switch` with an `assertNever` check can flag a newly added, unhandled variant.

???
The types describe valid shapes and alternatives, while the checkout checks values that a type cannot constrain, such as numeric ranges. In the fuller lesson example, an exhaustive switch helps keep every payment variant handled as the union evolves.

---

<!-- layout: statement -->
# Limits, mistakes, and practice

- A type assertion does not inspect data; validate external input before trusting it.
- Prefer `unknown` to `any` at an untrusted boundary, then narrow or validate.
- Do not confuse union with intersection, or `const` with deep immutability.
- Practise: add an `online` payment variant and update the exhaustive handler.
- Practise: accept `unknown` and check whether it is a two-number Coordinates tuple.
- Test an empty cart, zero quantity, negative price, and an unsafe total.

???
Static types can be valuable without being a guarantee about runtime data. Try the practice tasks, then run the checker and test the edge cases to see which rules come from types and which require runtime checks.

---

<!-- layout: recap -->
# Recap: describe, narrow, validate

- Inference supplies many types; annotations clarify important contracts.
- Object types model fields; unions model alternatives; intersections combine requirements.
- Narrowing establishes which union variant is available.
- Tuples and readonly references express shape and mutation constraints.
- Validate external data and domain rules at runtime.

???
Types help make assumptions visible and catch certain mismatches during development. They complement runtime validation; they do not replace it.
