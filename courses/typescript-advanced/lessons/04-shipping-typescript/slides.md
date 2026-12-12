<!-- layout: title -->
# Shipping TypeScript
## From compiler settings to safe boundaries

**Configure deliberately · Describe dependencies · Validate external data · Refactor incrementally**

???
This lesson follows a task-list application from compiler configuration to safe handling of an API response. The goal is to make assumptions visible and handle mismatches in a controlled way.

---

<!-- layout: statement -->
# The checker is not a runtime guard

```mermaid
flowchart LR
  A[Source code] --> B[TypeScript checker]
  B -->|diagnostics| C[Fix or review]
  B -->|JavaScript output| D[Runtime]
  D --> E[External data]
  E --> F[Runtime validation]
  F --> G[Trusted application values]


**Types describe what the checker can reason about. Validation checks what actually arrived.**

???
TypeScript checks relationships in source code; emitted JavaScript does not automatically inspect API responses. Treat outside values as untrusted until runtime checks establish the shape your application needs.
```

---

<!-- layout: statement -->
# Configure the checks you want

- `strict` enables a family of useful checks, including checks for nullable values and implicit `any`.
- Consider `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, and `noFallthroughCasesInSwitch` for additional checks.
- `skipLibCheck` can save time checking dependency declarations, but it does not skip checking application files.
- Confirm the configuration includes the code you care about—and that build and test commands use it.

???
No one compiler setting covers every useful assumption, so review options deliberately. A strict configuration gives little protection if it silently excludes the application files you meant to check.

---

<!-- layout: statement -->
# Type the library; verify the promise

| Source of types | What to check |
|---|---|
| Types bundled with a package | Do they match the installed package version? |
| Community declarations such as `@types/...` | Do they describe the API you actually use? |
| Project-owned declaration | Verify it against the JavaScript implementation. |
| Existing JavaScript files | `allowJs` includes them; `checkJs` asks TypeScript to report certain errors. |

**A declaration helps the checker; it does not add or verify runtime behavior.**

???
Declarations are descriptions that TypeScript trusts, so inaccurate declarations can make incorrect assumptions look safe. Keep declarations narrow and review them when dependencies change.

---

<!-- layout: statement -->
# Validate at system boundaries

**HTTP responses · Local storage · Environment variables · Forms · Messages from other services**

1. Parse the incoming value.
2. Treat it as `unknown`.
3. Check the fields and values your application depends on.
4. Return a trusted application type—or report a controlled error.

???
JSON parsing produces a JavaScript value, not proof that the value matches an application type. Put validation close to the boundary so unchecked values do not spread through the rest of the application.

---

<!-- layout: statement -->
# Worked example: validate task data

```typescript
type Task = { id: string; title: string; status: "open" | "done" };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseTasks(value: unknown): Task[] {
  if (!Array.isArray(value)) throw new TypeError("Expected an array of tasks");
  const items: unknown[] = value;
  return items.map((item, index) => {
    if (!isRecord(item)) throw new TypeError(`Task ${index} must be an object`);
    const { id, title, status } = item;
    if (typeof id !== "string" || typeof title !== "string" ||
        (status !== "open" && status !== "done")) {
      throw new TypeError(`Task ${index} has invalid fields`);
    }
    return { id, title, status };
  });
}

const payload: unknown = JSON.parse('[{"id":"a1","title":"Write notes","status":"open"}]');
console.log(parseTasks(payload));


Run the file with `npx tsx src/main.ts`; check the project with `npx tsc --noEmit`.

???
The parser checks the outer array and every item before returning `Task[]`. This example accepts extra fields and empty titles, and rejects the entire response if any item is invalid.
```

---

<!-- layout: statement -->
# Put validation around the request

```typescript
async function loadTasks(fetcher: typeof fetch = fetch): Promise<Task[]> {
  const response = await fetcher("/api/tasks");
  if (!response.ok) throw new Error(`Request failed: ${response.status}`);
  const payload: unknown = await response.json();
  return parseTasks(payload);
}


- Check HTTP success separately from the response body’s shape.
- Choose an explicit policy: reject all, skip invalid items, or report them separately.
- Decide whether extra fields are accepted and whether empty values are valid.

???
`response.json()` parses JSON, but it does not validate the task contract. The parser makes the application’s assumptions explicit and prevents malformed values from reaching rendering code as trusted tasks.
```

---

<!-- layout: statement -->
# Refactor in small, verifiable steps

1. Inventory project files and build, test, and start commands.
2. Configure checking and confirm the right files are included.
3. Type internal functions; group diagnostics such as nullable values or missing declarations.
4. Mark external input as `unknown` and add runtime validation.
5. Run the compiler and existing tests after meaningful changes.

???
Small steps help distinguish a type mismatch from a behavior change or a mistaken assumption. Keep runtime behavior stable during a types-focused migration and record deliberate exceptions.

---

<!-- layout: statement -->
# Trade-offs and common traps

| Safer practice | Common mistake |
|---|---|
| Validate parsed JSON before trusting it | Assert that JSON already has an application type |
| Review a declaration against the installed library | Add a declaration just to silence an error |
| Choose strict options and migrate incrementally | Turn off strictness globally to clear diagnostics |
| Define how invalid records are handled | Validate only the outer array |
| Use a focused parser or a reviewed schema | Let `any` spread from a boundary |

**Validation has a maintenance cost; declarations can be wrong; a clean compile is not proof of correctness.**

???
A handwritten parser is explicit but can become repetitive, while a validation library can help with complex schemas. In either case, the schema and the policy for failures must match the service contract and product needs.

---

<!-- layout: statement -->
# Practise the boundary decisions

- Add an optional `assignee`; decide whether omission and explicit `undefined` are equivalent.
- Add a `blocked` status and update code that summarizes statuses.
- Decide whether a blank title is valid; add a check and test the empty-string case if not.
- Change the parser to collect valid tasks and report invalid items; decide how the UI presents partial results.
- Inspect a JavaScript package’s declarations and compare them with its installed version.

???
These exercises connect compiler diagnostics with runtime contract decisions. For each change, consider both what the type checker can establish and what must be checked at runtime.

---

<!-- layout: recap -->
# Ship visible assumptions

- Choose compiler options deliberately and check that the right files are included.
- Use declarations to describe JavaScript libraries, not to claim runtime guarantees.
- Treat external data as `unknown`; validate it before returning trusted application types.
- Refactor incrementally and run the compiler and tests as part of delivery.

**Types help you change code safely when their assumptions are checked at the right boundary.**

???
TypeScript checks your source against the types it knows, while runtime validation checks whether external values match your expectations. Keep those roles distinct, make failure policies explicit, and improve existing applications in manageable steps.
