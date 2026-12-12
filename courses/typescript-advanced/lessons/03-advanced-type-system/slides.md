<!-- layout: title -->
# Advanced TypeScript: Build Types from Types
## Derive, transform, and connect types for a typed settings utility

TypeScript from Zero to Advanced · Module 3 · 35 minutes

???
Advanced types let us describe relationships between types that already exist in a program. We will use those relationships to build a small settings utility and examine where compile-time types stop helping.

---

<!-- layout: statement -->
# Think in relationships

- **Start with a type you already have.** Select keys, look up their values, or transform their properties.
- **Type expressions run during checking.** They do not create runtime values or validate data.
- **Keep the relationship explainable.** Prefer a focused alias or function over a clever type that is hard to maintain.

???
Treat advanced types as a small type-level language that reads and transforms existing types. Start from a concrete need, then choose the simplest expression that preserves the relationship you care about.

---

<!-- layout: statement -->
# From object type to key-safe result

```mermaid
flowchart LR
  A[Existing object type T] --> B[keyof T: key union]
  B --> C[K extends keyof T]
  A --> D[T[K]: property type]
  C --> D
  D --> E[Key-safe function result]


???
`keyof T` produces the keys TypeScript knows about, and `T[K]` looks up the property type for a selected key. Constraining `K` to `keyof T` connects the argument to the return type.
```

---

<!-- layout: statement -->
# Read types from values

```typescript
const defaults = {
  theme: 'light',
  retries: 3,
  endpoint: '/api',
};

type Settings = typeof defaults;
type SettingKey = keyof Settings;
type Theme = Settings['theme'];
type SettingValue = Settings[SettingKey];


- `SettingKey` → `'theme' | 'retries' | 'endpoint'`
- `Theme` → `string`; `SettingValue` → `string | number`
- `as const` preserves literal values and makes inferred properties readonly.

???
In a type position, `typeof defaults` captures the value’s inferred type. Here the mutable `theme` property widens to `string`; use `as const` when a narrow, readonly view is useful.
```

---

<!-- layout: statement -->
# Transform properties with mapped types

```typescript
type Optional<T> = {
  [K in keyof T]?: T[K];
};


- `K in keyof T` visits each key; `T[K]` retrieves its original value type.
- `Partial<T>`, `Required<T>`, and `Readonly<T>` are common transformations.
- `Pick<T, K>`, `Omit<T, K>`, and `Record<K, V>` select or describe properties.
- Mapped types can change modifiers or remap keys; filter to string keys before string operations.

???
A mapped type constructs a new object type by visiting keys and optionally changing their modifiers or names. Named utility types make common transformations easier to recognize and reuse.
```

---

<!-- layout: statement -->
# Branch on types; build string types

```typescript
type DataOf<T> = T extends { data: infer Value } ? Value : never;
type ChangedEvent<T> = `${Extract<keyof T, string>}Changed`;

type SettingsEvent = ChangedEvent<Settings>;
// 'themeChanged' | 'retriesChanged' | 'endpointChanged'


- A conditional type chooses a result based on assignability; `infer` can extract a nested type.
- A conditional on a naked type parameter distributes over union members.
- Use `[T] extends [U]` to test a union as a whole instead.
- `EventValue` can infer a key from an event name, then return `T[Key]` or `never`.

???
Template literal types combine string literals and unions to derive names such as setting events. Conditional types can extract relationships from those names, but they describe types only and do not implement an event emitter.
```

---

<!-- layout: statement -->
# Worked example: a focused settings utility

```typescript
interface Settings {
  theme: 'light' | 'dark';
  retries: number;
  endpoint?: string;
}

type PatchFor<T, K extends keyof T> = Partial<Pick<T, K>>;
type SettingsPatch = PatchFor<Settings, 'theme' | 'retries'>;

function get<T, K extends keyof T>(object: T, key: K): T[K] {
  return object[key];
}

function updateSettings(current: Settings, patch: SettingsPatch): Settings {
  return { ...current, ...patch };
}

const defaults: Settings = { theme: 'light', retries: 3, endpoint: '/api' };
const current = updateSettings(defaults, { retries: 5 });
console.log(get(current, 'theme'));
console.log(current.retries);


sh
npx tsc --strict --target ES2020 --module commonjs utility.ts && node utility.js


Expected output: `light` then `5`.

???
`PatchFor` selects the allowed keys and makes those properties optional, while `get` returns the type associated with its selected key. Save the example as `utility.ts` and run the command to check and execute it.
```

---

<!-- layout: statement -->
# Compile-time types have limits

| Types help describe | Types do not do |
|---|---|
| Which keys a helper accepts | Validate JSON received from a server |
| How a selected key determines a result | Change emitted JavaScript behavior |
| Which fields a shallow patch may include | Recursively merge nested objects |

Use runtime validation for untrusted data. Under strict null checking, an optional property may be `undefined`.

???
TypeScript erases types from emitted JavaScript, so a value annotated as `Settings` can still contain unexpected external data. The example’s object spread is shallow, and an optional property may be absent at runtime.

---

<!-- layout: statement -->
# Avoid these mistakes; practise the patterns

- `typeof` in a type position captures a declared value’s type; in an expression it is a JavaScript operator.
- `keyof` can include numeric or symbol keys; use `Extract<keyof T, string>` for string operations.
- Conditional types may distribute over unions; tuple wrapping suppresses that behavior.
- A type assertion or template literal type does not validate an arbitrary runtime string.
- Practise: add `region`, adjust allowed patch keys, and write an array-element conditional type.
- Check type-level answers with `tsc --strict --noEmit` and targeted `@ts-expect-error` tests.

???
These patterns are most useful when they keep related declarations in sync, not when they try to anticipate every possible case. Try each practice task with a type-level test and keep the resulting aliases easy to explain.

---

<!-- layout: recap -->
# Recap: derive, transform, connect

- `typeof` derives a type from a value; `keyof` obtains keys; `T[K]` looks up property types.
- Mapped and utility types transform object properties.
- Conditional and template literal types express reusable relationships.
- Keep types focused, and validate untrusted values at runtime.

???
A small, clear utility is usually more useful than a type that handles every possible case. The key habit is to describe a useful relationship once while remembering that compile-time types do not validate runtime data.
