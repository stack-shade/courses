---
title: "Advanced TypeScript: Build Types from Types"
slug: "03-advanced-type-system"
number: 3
module: "advanced-type-system"
summary: "Use TypeScript's type operators, mapped types, conditional types, and template literal types to build a small reusable utility library."
objectives:
  - "Derive keys and property types with keyof, typeof, and indexed access."
  - "Transform object types with mapped and utility types."
  - "Use conditional and template literal types to express reusable relationships."
  - "Combine these techniques in a typed settings utility and recognize their limits."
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

Imagine a settings page with fields named `theme`, `retries`, and `endpoint`. A component reads these settings, a form submits partial updates, and another part of the application emits events such as `themeChanged`. If each part repeats its own string unions and property types, a rename can leave stale types behind. A misspelled key may only fail later, or not at all.

Type operators let us derive types from the objects and declarations that already exist. Mapped types transform a type property by property. Conditional and template literal types express rules such as “if this type has a `data` property, extract its type” or “for each key, create a matching event name.”

These are compile-time tools. They help TypeScript check relationships in your program, but they do not validate data received from a server or change JavaScript runtime behavior. The goal is not to make every type clever. It is to describe a useful relationship once, so that changes stay connected.

## Mental model

Think of advanced types as a small type-level language. It reads existing types, selects or transforms their parts, and produces another type. The expressions run during type checking; they do not create runtime values.

For example, `keyof T` produces a union of keys, while `T[K]` looks up the type associated with a key. Together, they can describe a safe property accessor:

```ts
function get<T, K extends keyof T>(object: T, key: K): T[K] {
  return object[key];
}
```

Here, `K` is constrained to keys of `T`. The return type depends on the particular key passed in, rather than widening to a union of every property type.

```mermaid
flowchart LR
  A["Existing object type T"] --> B["keyof T: key union"]
  B --> C["K extends keyof T"]
  A --> D["T[K]: property type"]
  C --> D
  D --> E["Key-safe function result"]
```

A useful habit is to start with a concrete object or type, then ask which relationship you need to preserve. If a type expression becomes hard to explain in one sentence, consider using a named alias or a simpler public API.

## Type operators: `keyof`, `typeof`, and indexed access

`keyof T` produces a union of the keys TypeScript knows about on `T`. For an object type with `theme` and `retries`, the result is `"theme" | "retries"`. `typeof` in a type position captures the type of a value declared in your program. Indexed access, written `T[K]`, looks up one or more property types.

```ts
const defaults = {
  theme: "light",
  retries: 3,
  endpoint: "/api",
};

type Settings = typeof defaults;
type SettingKey = keyof Settings;
type Theme = Settings["theme"];
type SettingValue = Settings[SettingKey];
```

In this example, `SettingKey` is `"theme" | "retries" | "endpoint"`. `Theme` is `string`, because the object’s `theme` property was inferred as a mutable string rather than the literal type `"light"`. `SettingValue` is `string | number`. If you need the literal values preserved, `as const` can narrow them, but it also makes the object’s properties readonly in its inferred type.

| Expression | Reads from | Example result |
|---|---|---|
| `keyof Settings` | An object type | `"theme" \| "retries" \| "endpoint"` |
| `typeof defaults` | A value declaration | The inferred object type |
| `Settings["theme"]` | A key and object type | `string` |
| `Settings[keyof Settings]` | All keys of an object type | `string \| number` |

An indexed access can use a union of keys, producing a union of the corresponding value types. A key that is not known to exist is an error when the type is specific. Index signatures change that picture: for example, a string index signature allows arbitrary string keys and makes `keyof` broader. Arrays also have keys such as `number`, and `keyof` may include methods inherited through their type. Avoid assuming that every `keyof` result is a tidy set of literal strings.

## Mapped types and utility types

A mapped type iterates over a union of keys and creates a property for each key. The familiar `Partial<T>` utility type is conceptually a mapped type: it keeps the property names and value types but makes each property optional.

```ts
type Optional<T> = {
  [K in keyof T]?: T[K];
};

type SettingsPatch = Optional<Settings>;
```

The expression `K in keyof T` supplies each key in turn. Within the mapping, `T[K]` retrieves that key’s original value type. Mapped types can also add or remove modifiers. For instance, `-readonly` removes readonly, while `-?` removes optionality. A type can be transformed without writing a separate property declaration for every field.

The built-in utility types are common, named transformations. `Partial<T>` makes properties optional; `Required<T>` makes them required; `Readonly<T>` makes them readonly; and `Pick<T, K>` and `Omit<T, K>` select or exclude keys. `Record<K, V>` describes an object with keys from `K` and values of type `V`.

```mermaid
flowchart LR
  A["T and keyof T"] --> B["Visit each key K"]
  B --> C["Read T[K]"]
  C --> D["Apply modifiers or key remapping"]
  D --> E["Construct a new object type"]
```

Key remapping adds an `as` clause to the mapped type. This can generate new property names, or discard keys by remapping them to `never`. For example, a getter type could map `theme` to `getTheme`. Be cautious with that convenience: remapped names can collide, and template literal types generally need string keys. If a type includes symbol keys, filter to string keys before applying string operations.

```json
{
  "type": "stackshade-animation",
  "frames": [
    { "title": "Start with keys", "content": "keyof Settings" },
    { "title": "Visit a key", "content": "K in keyof Settings" },
    { "title": "Transform its value", "content": "Settings[K] becomes the mapped property type" }
  ]
}
```

## Conditional and template literal types

A conditional type has the form `A extends B ? X : Y`. It checks whether `A` is assignable to `B`, then chooses a result. `infer` can introduce a type variable inside the condition, often to extract a nested type:

```ts
type DataOf<T> = T extends { data: infer Value } ? Value : never;

type Response = { data: { id: string } };
type Payload = DataOf<Response>; // { id: string }
```

Conditional types distribute over a union when the checked type is a naked type parameter. Thus `DataOf<A | B>` evaluates each union member and combines the results. This is useful for filtering unions, but can surprise you if you expected to test the union as one whole. Wrapping the checked type in a tuple, as in `[T] extends [U]`, prevents that distribution.

Template literal types build string types from other types. Their substitutions can include unions, so combinations of keys and suffixes are expressible:

```ts
type ChangedEvent<T> = `${Extract<keyof T, string>}Changed`;
type SettingsEvent = ChangedEvent<Settings>;
// "themeChanged" | "retriesChanged" | "endpointChanged"
```

`Extract<keyof T, string>` keeps string keys and removes keys that cannot be used in a string template. A conditional type can then recover the value associated with an event name:

```ts
type EventValue<T, Event extends string> =
  Event extends `${infer Key}Changed`
    ? Key extends keyof T
      ? T[Key]
      : never
    : never;

type ThemeEventValue = EventValue<Settings, "themeChanged">; // string
```

This type describes a compile-time relationship; it does not implement an event emitter. Template literal types can also form many combinations from unions. Keep generated string unions focused and small enough to understand. For invalid or unmatched patterns, design a deliberate fallback such as `never`, rather than assuming every string matches.

```mermaid
flowchart TD
  A["Input type or event string"] --> B{"Matches condition?"}
  B -->|Yes| C["Infer or select a type"]
  B -->|No| D["Use fallback type"]
  C --> E["Conditional result"]
  D --> E
```

## Build a typed utility library

We can combine these ideas into a small settings utility. The assumptions are that `defaults` is application-owned data and that updates are shallow. This code does not parse untrusted JSON, merge nested objects, or check runtime event strings.

```ts
interface Settings {
  theme: "light" | "dark";
  retries: number;
  endpoint?: string;
}

const defaults: Settings = {
  theme: "light",
  retries: 3,
  endpoint: "/api",
};

type SettingsKey = keyof Settings;
type SettingsValue = Settings[SettingsKey];
type SettingsEvent = `${Extract<SettingsKey, string>}Changed`;

type PatchFor<T, K extends keyof T> = Partial<Pick<T, K>>;
type SettingsPatch = PatchFor<Settings, "theme" | "retries">;

type EventValue<T, Event extends string> =
  Event extends `${infer Key}Changed`
    ? Key extends keyof T
      ? T[Key]
      : never
    : never;

function get<T, K extends keyof T>(object: T, key: K): T[K] {
  return object[key];
}

function updateSettings(
  current: Settings,
  patch: SettingsPatch,
): Settings {
  return { ...current, ...patch };
}

const current = updateSettings(defaults, { retries: 5 });

console.log(get(current, "theme"));
console.log(current.retries);

type ThemeEventValue = EventValue<Settings, "themeChanged">;

// @ts-expect-error "missing" is not a key of Settings
get(current, "missing");

// @ts-expect-error "endpoint" is intentionally not patchable here
updateSettings(current, { endpoint: "/v2" });
```

The helper `PatchFor` composes `Pick` and `Partial`: it selects allowed keys and makes only those keys optional. `SettingsPatch` therefore accepts an optional `theme` or `retries`, but not `endpoint`. The return type of `get` follows the selected key. `SettingsEvent` derives event names from the current key union, so adding a key to `Settings` updates the union as well.

The `@ts-expect-error` comments are checked by the compiler: compilation fails if the following line stops producing an error. Run this in a file named `utility.ts` with TypeScript installed:

```sh
npx tsc --strict --target ES2020 --module commonjs utility.ts && node utility.js
```

Expected output:

```text
light
5
```

The generic `get` is typed, but it is not a runtime validator. The `updateSettings` spread is shallow: if a setting were a nested object, a patch would replace that property rather than recursively merge it. The optional `endpoint` can also be absent at runtime, so reading it still produces a possibly undefined value under strict null checking.

```json
{
  "type": "stackshade-animation",
  "frames": [
    { "title": "Choose a key", "content": "get(current, key)" },
    { "title": "Constrain it", "content": "key extends keyof Settings" },
    { "title": "Return the matching type", "content": "Settings[key]" },
    { "title": "Reject unknown keys", "content": "get(current, \"missing\") is a type error" }
  ]
}
```

## Worked example

Start with a small case involving Mapped and conditional types, keyof, typeof and indexed access. State the input and the expected outcome. Apply the main idea one step at a time, recording each intermediate result. Check the final outcome against the original requirement and explain why the steps are correct.

## Trade-offs and failure modes

Advanced types can improve consistency, but they also become an interface that other developers must read and maintain. Prefer a direct alias or ordinary function signature when it communicates the relationship clearly. A short mapped type is often easier to maintain than a large conditional type with several nested branches.

Types are erased from emitted JavaScript. A value typed as `Settings` may still come from a network response with missing fields or unexpected values. Parse external data with runtime validation before treating it as `Settings`. Type annotations express what the program expects; they do not prove that an external source kept its promise.

Watch for broad types such as `any`, which can bypass useful checks, and `never`, which often appears when a conditional has no matching cases or a union has been fully excluded. `unknown` is safer for unvalidated data because it requires a check before use. Optional properties also need care: `T[K]` describes the declared property type, but reading an optional property may produce `undefined`. Compiler options and the surrounding type affect how these cases are checked.

## Common mistakes

- **Using `typeof` in the wrong context.** In an expression, `typeof value` is a JavaScript runtime operator. In a type position, `typeof value` refers to the declared value’s type.
- **Expecting `keyof` to mean only string keys.** It can include numeric or symbol keys. Filter with `Extract<keyof T, string>` when you need string operations.
- **Assuming `as const` is only about literals.** It also makes object properties readonly in the inferred type. Choose it when that readonly, narrow view is useful.
- **Forgetting conditional distribution.** A conditional on a type parameter may run separately for each union member. Use `[T] extends [U]` when you need a whole-union check.
- **Confusing a type with validation.** A template literal type can restrict a variable’s compile-time spelling, but it cannot check an arbitrary string received at runtime.
- **Overgeneralizing a utility too early.** A helper that supports every possible key, object, and nesting rule may be harder to use than a focused type for one clear task.

## In an interview

Be ready to explain how `keyof T`, `T[K]`, and `K extends keyof T` work together in a generic getter. Then describe a mapped type as iterating over keys to produce a new object type, and a conditional type as choosing a result based on assignability.

A strong answer includes limits: these types are erased at runtime, optional properties may include `undefined`, conditional types can distribute over unions, and a type assertion does not validate external data. If asked to design a utility, state its assumptions first. For example, say whether updates are shallow, which keys can be changed, and how unknown event names should behave.

## Practice

1. Add a `region` setting and confirm that `SettingsKey` and `SettingsEvent` include it.
2. Change `SettingsPatch` to allow `endpoint`, while keeping `theme` required whenever a patch is supplied. What type expresses that shape?
3. Define a conditional type that extracts the element type of an array and returns the original type for non-arrays. Test it with an array, a string, and a union.
4. Explain why `EventValue<Settings, "unknownChanged">` becomes `never`, and decide whether that is the right fallback for your API.

Check each answer with `tsc --strict --noEmit`. For a type-level test, assign a value of the expected type to a variable, or use `@ts-expect-error` to ensure an invalid assignment stays invalid.

## Recap

Use `typeof` to derive a type from a value, `keyof` to obtain keys, and indexed access to look up property types. Mapped types transform properties; utility types provide common transformations. Conditional types branch on assignability, and template literal types derive string unions from other types.

Start from a concrete relationship, keep generated types understandable, and remember that compile-time descriptions do not validate runtime data. A small, focused utility is usually more useful than a type that tries to handle every possible case.

## Further reading

- [TypeScript: Indexed Access Types](https://www.typescriptlang.org/docs/handbook/2/indexed-access-types.html)
- [TypeScript: Mapped Types](https://www.typescriptlang.org/docs/handbook/2/mapped-types.html)
- [TypeScript: Conditional Types](https://www.typescriptlang.org/docs/handbook/2/conditional-types.html)
- [TypeScript: Template Literal Types](https://www.typescriptlang.org/docs/handbook/2/template-literal-types.html)
- [TypeScript: Utility Types](https://www.typescriptlang.org/docs/handbook/utility-types.html)
