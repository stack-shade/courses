---
title: "Shipping TypeScript: From Compiler Settings to Safe Boundaries"
slug: "04-shipping-typescript"
number: 4
module: "shipping-typescript"
summary: "Configure TypeScript for a maintainable application, type its dependencies, validate external data, and refactor incrementally."
objectives:
  - "Choose compiler options that make application code easier to check and change."
  - "Find or write declarations for JavaScript libraries without confusing types with runtime guarantees."
  - "Validate external values before using them as trusted application data."
  - "Refactor a small application in steps and verify it with the compiler."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "TypeScript TSConfig Reference"
    url: "https://www.typescriptlang.org/tsconfig/"
  - title: "TypeScript Strictness Options"
    url: "https://www.typescriptlang.org/tsconfig/strict.html"
  - title: "TypeScript Declaration Files"
    url: "https://www.typescriptlang.org/docs/handbook/declaration-files/introduction.html"
  - title: "TypeScript Narrowing"
    url: "https://www.typescriptlang.org/docs/handbook/2/narrowing.html"
---


## Why this matters

Your application fetches a list of tasks. The API normally returns objects with an `id`, `title`, and `status`. One day, a deployment changes `status` from `"open"` to `"pending"`. This JavaScript code still compiles—and may fail only after a user opens the page:

```js
const tasks = await response.json();
const openTasks = tasks.filter(task => task.status === "open");
render(openTasks);
```

TypeScript can catch mistakes in your own code, but it cannot make an untrusted network response true to a type annotation. Safe delivery depends on using the compiler to check your application and validating values when they cross into it.

Shipping TypeScript therefore involves more than adding annotations. You need compiler settings that surface useful mistakes, a plan for dependencies written in JavaScript, and runtime checks at boundaries such as HTTP responses, local storage, and user input. You also need a refactoring method that lets a team improve an existing application without stopping all feature work.

This lesson follows one task-list application from configuration to a validated response. The goal is not to turn every possible problem into a type. It is to make assumptions visible and fail in a controlled way when reality disagrees.

## Mental model

Think of TypeScript as a checker for relationships in source code, not as a runtime guard. During compilation, the checker asks whether your expressions fit the types it knows. The emitted JavaScript does not automatically inspect API responses, and type annotations are not a substitute for validating data.

A useful application flow looks like this:

```mermaid
flowchart LR
  A[Source code] --> B[TypeScript checker]
  B -->|diagnostics| C[Fix or review]
  B -->|JavaScript output| D[Runtime]
  D --> E[External data]
  E --> F[Runtime validation]
  F --> G[Trusted application values]
```

The checker is most helpful when it can see the code clearly. Strict options reduce the number of implicit assumptions. Declarations describe the shape of JavaScript libraries so the checker can reason about their APIs. Runtime validation establishes whether outside values actually match the shapes your application expects.

A type at a boundary should represent a claim you have checked, not a claim you hope is true. A value received from a network is best treated as `unknown` until code has narrowed or validated it.

## Configure the compiler deliberately

A `tsconfig.json` records how the project is checked. The `strict` option enables a family of strict checks, including checks that help with nullable values and implicit `any`. It is a strong foundation, but it does not enable every useful compiler option. The reference documents the options and their effects; teams should review their own settings rather than copying an unexplained configuration.

For example, a frontend or Node application might consider:

| Option | What it helps catch | Consideration |
|---|---|---|
| `strict` | Several classes of unsafe assumptions | Existing JavaScript migrations may need gradual adoption. |
| `noUncheckedIndexedAccess` | Reads from arrays and index signatures that may be absent | Callers must handle a possibly missing element. |
| `exactOptionalPropertyTypes` | Treating an omitted optional property as interchangeable with a property set to `undefined` | Can expose assumptions in existing object updates. |
| `noFallthroughCasesInSwitch` | Accidental fallthrough in `switch` statements | Review intentional fallthrough rather than relying on it. |
| `skipLibCheck` | Time spent checking dependency declaration files | Can hide errors inside declarations; it does not skip checking your application files. |

A setting can make migrations harder without making it a bad setting. Turn on options that fit the project, examine the resulting errors, and decide whether to fix, isolate, or document each one. Avoid turning off strictness globally just to make a single dependency compile.

The compiler checks the project selected by the configuration. Confirm that application files are included and that build and test commands use the intended configuration. A configuration that is strict but silently excludes the code you care about does not provide the protection you expect.

## Give JavaScript libraries useful types

JavaScript packages can provide their own declarations, rely on a community declaration package such as `@types/...`, or have no usable types. Check the package’s documentation and declarations for the version you actually install. Types can become inaccurate when a library changes its API or when a declaration describes a different release.

A declaration file is a description for the checker; it does not add a runtime implementation. If a declaration says that a function accepts a string, TypeScript trusts the description. It does not verify that the JavaScript function really accepts one. Keep declarations narrow, review them when upgrading, and avoid using `any` to silence a mismatch without understanding it.

For a project-owned JavaScript file, `allowJs` lets TypeScript include JavaScript files in the project. `checkJs` asks it to report certain errors in those files. These options support gradual migration: you can include existing code and add checks over time rather than converting every file at once. They do not automatically give every untyped dependency an accurate API description.

If a package truly has no declarations, a small module declaration can document the API your application uses:

```ts
declare module "legacy-format" {
  export function format(value: string): string;
}
```

This is a promise made by your project. Verify it against the library’s implementation and add tests where appropriate. A broad declaration such as “this module is `any`” hides useful information and lets mistakes spread through callers.

## Validate data at system boundaries

JSON parsing gives you a JavaScript value, not proof that it has a particular application shape. Treat a response as `unknown`, check the properties you depend on, and only then return a typed value. A type guard can express the result of a check; a parser can also throw a descriptive error or return a result type.

```mermaid
flowchart LR
  A[HTTP response] --> B[Parse JSON]
  B --> C[unknown value]
  C --> D{Shape valid?}
  D -->|yes| E[Task values]
  D -->|no| F[Controlled error]
```

The same principle applies to environment variables, browser storage, form submissions, and messages from another service. Validation should be close to the boundary so unchecked values do not circulate through the rest of the application.

Be explicit about policy. Should one malformed item reject the entire response, be skipped, or be reported separately? Should unknown fields be accepted for forward compatibility, or rejected because the contract is closed? Should an empty title be valid? TypeScript cannot answer these product questions. The parser’s checks should reflect a documented decision.

## Refactor in small, verifiable steps

For an existing application, begin by identifying its boundaries and commands: how it builds, tests, and starts. Add a configuration that includes the relevant files, then address errors in small groups. Useful groups include missing types, nullable values, unsafe input, and mismatches with third-party declarations. Keep runtime behavior stable while adding checks, and run the existing tests after each meaningful change.

A practical sequence is:

```mermaid
flowchart TD
  A[Inventory files and commands] --> B[Configure checking]
  B --> C[Type internal functions]
  C --> D[Mark external input unknown]
  D --> E[Add runtime validation]
  E --> F[Run checks and tests]
  F -->|new errors| C
  F -->|clean result| G[Review boundary assumptions]
```

Avoid a large “types-only” rewrite that changes control flow at the same time. Small changes make it easier to tell whether a failure came from a type mismatch, a behavior change, or a mistaken assumption. Record deliberate exceptions and revisit them; otherwise, temporary escape hatches tend to become permanent.

## Worked example

We will build a small task-list boundary. Assumptions: the API returns a JSON array, each item has string `id` and `title` fields, and `status` is either `"open"` or `"done"`. Extra object properties are accepted. An empty string is accepted because this example does not define a non-empty-string rule. The parser rejects the whole response if any item is invalid.

First, create a minimal Node project. This example assumes Node 18 or later, where `fetch` and `Response` are available globally.

```sh
npm init -y
npm pkg set type=module
npm install --save-dev typescript tsx @types/node
mkdir -p src
```

Use a configuration that checks the application without emitting JavaScript from `tsc`; `tsx` will run the example directly.

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "lib": ["ES2022", "DOM"],
    "types": ["node"],
    "strict": true,
    "noEmit": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": true,
    "noImplicitOverride": true,
    "noFallthroughCasesInSwitch": true,
    "useUnknownInCatchVariables": true,
    "forceConsistentCasingInFileNames": true,
    "skipLibCheck": true
  },
  "include": ["src/**/*.ts"]
}
```

Next, define the shape the rest of the application will use. The `isRecord` helper rules out `null` and arrays, which are both JavaScript objects in ways that can otherwise surprise a property check.

```ts
// src/main.ts
type Task = {
  id: string;
  title: string;
  status: "open" | "done";
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseTask(value: unknown, index: number): Task {
  if (!isRecord(value)) {
    throw new TypeError(`Task at index ${index} must be an object`);
  }

  const { id, title, status } = value;

  if (
    typeof id !== "string" ||
    typeof title !== "string" ||
    (status !== "open" && status !== "done")
  ) {
    throw new TypeError(
      `Task at index ${index} must have string id/title and a supported status`
    );
  }

  return { id, title, status };
}

function parseTasks(value: unknown): Task[] {
  if (!Array.isArray(value)) {
    throw new TypeError("Expected an array of tasks");
  }

  const items: unknown[] = value;
  return items.map((item, index) => parseTask(item, index));
}
```

Notice the order: the parser accepts `unknown`, checks the container, checks each item, and returns `Task[]` only after those checks succeed. `Array.isArray` narrows its argument to an array, but assigning it to `unknown[]` ensures each element is handled as an untrusted value rather than letting an implicit or library-provided `any` leak into the parser.

Now put the checks around the HTTP request. `response.json()` is a parsing step, not schema validation. The explicit `unknown` annotation contains its result until `parseTasks` has checked it.

```ts
async function loadTasks(fetcher: typeof fetch = fetch): Promise<Task[]> {
  const response = await fetcher("/api/tasks");

  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`);
  }

  const payload: unknown = await response.json();
  return parseTasks(payload);
}
```

Finally, run the same loading path with a local response. This makes the example repeatable without depending on a live server. It also shows that the fetch function can be supplied for tests or other environments.

```ts
async function main(): Promise<void> {
  const demoFetcher: typeof fetch = async () =>
    new Response(
      JSON.stringify([
        { id: "a1", title: "Write the release notes", status: "open" },
        { id: "b2", title: "Review the pull request", status: "done" }
      ]),
      { status: 200, headers: { "content-type": "application/json" } }
    );

  const tasks = await loadTasks(demoFetcher);
  const openCount = tasks.filter(task => task.status === "open").length;
  console.log(`${tasks.length} tasks; ${openCount} open`);

  try {
    parseTasks([{ id: 7, title: "Broken item", status: "open" }]);
  } catch (error: unknown) {
    if (error instanceof Error) {
      console.log(`Rejected invalid payload: ${error.message}`);
    } else {
      throw error;
    }
  }
}

void main();
```

Run the checker and the program:

```sh
npx tsc --noEmit
npx tsx src/main.ts
```

The checker should produce no output and exit successfully. The program prints:

```text
2 tasks; 1 open
Rejected invalid payload: Task at index 0 must have string id/title and a supported status
```

The path from outside data to application data is now visible:

```mermaid
sequenceDiagram
  participant App
  participant API
  App->>API: fetch("/api/tasks")
  API-->>App: HTTP response with JSON
  App->>App: assign parsed value to unknown
  App->>App: validate array and each task
  App-->>App: use Task[] after validation
```

In a real application, replace the demonstration response with the actual endpoint and decide how the UI should report network errors and invalid payloads. If an API adds an optional field, this parser ignores it. If it changes a required field or status, the parser rejects the response rather than passing malformed data to rendering code.

## Trade-offs and failure modes

Strict checking has a migration cost. Enabling multiple options at once may produce many diagnostics, especially in older JavaScript-heavy projects. Address the errors incrementally, and distinguish a real runtime risk from a deliberately chosen contract. A targeted suppression may be reasonable when documented; a broad `any` often just moves the problem elsewhere.

Runtime validation also has costs: code to maintain, errors to handle, and policy decisions about partially invalid data. For small stable internal values, a focused handwritten parser may be enough. For large or complicated schemas, a validation library can reduce repetitive code, but the schema still needs to match the service contract and its errors still need a handling policy.

Declarations can be wrong, and type-checking success does not prove a program is correct. `skipLibCheck` can be useful when dependency declaration checking blocks a project, but it should not be confused with validating those declarations. Likewise, marking a value as `Task` with a type assertion bypasses checking; it does not perform the parser’s work.

## Common mistakes

- **Typing parsed JSON directly as an application type.** Use `unknown` until the required structure has been checked.
- **Assuming `strict` means every useful option is enabled.** Review the TSConfig reference and make intentional choices.
- **Adding a declaration to silence an error without checking the package.** A declaration is a claim the compiler trusts; compare it with the installed runtime API.
- **Using `any` at a boundary.** It disables useful checks for every caller that receives the value.
- **Validating only the outer array.** An array can contain invalid elements. Check each element and its required fields.
- **Ignoring error policy.** Decide whether one invalid record fails the whole operation or is handled separately.
- **Changing behavior during a types-only migration.** Keep refactoring steps small and run the project’s existing checks.

## In an interview

If asked whether TypeScript validates an API response, explain the distinction: the compiler checks source code against known types, while network data needs runtime validation. Describe how you would represent the parsed value as `unknown`, check the fields the application depends on, and expose a typed result only after those checks pass.

If asked how you would migrate a JavaScript application, outline a gradual plan: identify build and test commands, configure included files, enable useful checks, type internal boundaries, and fix errors in manageable groups. Mention that declarations improve static knowledge of JavaScript libraries but do not change or verify their runtime behavior.

A strong answer also explains trade-offs. For example, strict options may create migration work; a handwritten parser is explicit but can grow repetitive; and rejecting an entire response is safer than using invalid values but may not fit every product. State which assumptions you would confirm with the team.

## Practice

1. Extend `Task` with an optional `assignee` string. Decide whether omission and an explicit `undefined` should mean the same thing, then check the behavior with `exactOptionalPropertyTypes`.
2. Add a `"blocked"` status. Update the parser and the code that summarizes statuses. What compiler diagnostics help you find incomplete handling?
3. Decide whether a blank task title is valid. Add the runtime check if it is not, and write a test for the empty-string case.
4. Change the parser policy so it collects valid tasks and reports invalid items instead of rejecting the whole array. Write down how the UI should present partial results.
5. Choose a JavaScript package in a project you know. Find whether its types are bundled or separately maintained, and compare the declaration’s API with the installed package version.

## Recap

- Compiler options determine which assumptions TypeScript checks; choose them deliberately and include the files that matter.
- JavaScript declarations help describe libraries to the checker but do not validate runtime behavior.
- Treat network and other external values as `unknown`, validate them at the boundary, and return trusted application types only after checks pass.
- Refactor incrementally, preserve behavior, and run the compiler and tests as part of the delivery process.

## Further reading

- [TSConfig Reference](https://www.typescriptlang.org/tsconfig/) — compiler options and project configuration.
- [TypeScript Strictness Options](https://www.typescriptlang.org/tsconfig/strict.html) — the checks enabled by `strict`.
- [Declaration Files: Introduction](https://www.typescriptlang.org/docs/handbook/declaration-files/introduction.html) — how declarations describe JavaScript APIs.
- [Narrowing](https://www.typescriptlang.org/docs/handbook/2/narrowing.html) — how guards and control flow refine types.
