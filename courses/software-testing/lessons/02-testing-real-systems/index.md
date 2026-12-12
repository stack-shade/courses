---
title: "Testing Real Systems: Databases, APIs, and Browsers"
slug: "02-testing-real-systems"
number: 2
module: "testing-real-systems"
summary: "Choose practical integration, contract, component, and browser tests for software that uses real databases and user interfaces."
objectives:
  - "Distinguish database integration, API contract, component, and browser tests."
  - "Use an isolated database to test an API's real persistence behavior."
  - "Check an API's documented interface as well as its responses."
  - "Write a browser test using accessible Playwright locators."
  - "Recognize the limits of test doubles and mismatched test environments."
prerequisites: []
estimatedMinutes: 35
status: "draft"
sources:
  - title: "pytest Documentation"
    url: "https://docs.pytest.org/en/stable/"
  - title: "Vitest Guide"
    url: "https://vitest.dev/guide/"
  - title: "Playwright Documentation"
    url: "https://playwright.dev/docs/intro"
---


## Why this matters

Imagine a task API whose unit tests pass. The route returns a task-shaped object, but the database query uses the wrong column name. In production, creating a task fails. A second bug is less obvious: the API works, but the form in the browser gives no indication that the task was saved.

These are different failures at different boundaries. A unit test can check a small function, but it may not exercise SQL, HTTP serialization, or a real browser. Testing a whole system end to end can find boundary problems, but it is slower to diagnose and more dependent on setup.

The goal is not to make every test use every part of the system. It is to choose a test boundary that gives useful confidence for a specific risk. Database tests should exercise real persistence. API tests should check what callers can rely on. Browser tests should check important user-visible journeys.

## Mental model

Think of a request moving through layers. Each layer has a contract with the next one: the browser sends an HTTP request, the API validates it, application code performs a database operation, and the response travels back to the browser.

```mermaid
flowchart LR
    User --> Browser
    Browser -->|HTTP request| API
    API -->|SQL| Database
    Database -->|rows| API
    API -->|HTTP response| Browser
    Browser --> User
```

A test can enter this flow at different points. A component test might enter through the API route and use a real database. A browser test enters through the page and follows the visible user journey. The wider the boundary, the more interactions the test covers—but the more places a failure could come from.

| Test level | What it exercises | Useful question |
|---|---|---|
| Database integration | Application code and a real database engine | Does saving and reading data work together? |
| API component | One service boundary, often with a real database | Does this endpoint validate, persist, and respond correctly? |
| Contract | The agreed request and response shape | Can a consumer rely on the documented interface? |
| Browser | A user journey through a real browser | Can a person complete this important task? |

A test double can help focus a test, but it cannot prove the real database accepts the SQL or that a browser can use the interface. Conversely, a browser test is usually a poor place to check every edge case in a validation function. Put checks at the narrowest boundary that still covers the risk.

```json
{
  "kind": "sequence",
  "frames": [
    {"label": "Browser sends a request", "focus": "HTTP boundary", "durationMs": 700},
    {"label": "API performs a database operation", "focus": "SQL boundary", "durationMs": 700},
    {"label": "Response returns to the user", "focus": "visible result", "durationMs": 700}
  ]
}
```

## Integration tests and databases

A database integration test uses the database engine to exercise actual queries and persistence. It can catch mistakes a mocked repository will miss: invalid SQL, incorrect column names, transaction errors, or a query that does not return the expected row.

Isolation matters. Give each test a disposable database or a uniquely managed schema. A test should not depend on data left by another run, and it must not point at production data. The example below uses SQLite and a temporary file created by pytest. Python's `sqlite3` module provides the database connection; pytest's `tmp_path` fixture provides a fresh directory for the test.

SQLite is convenient for a small example, but it is not interchangeable with every production database. Differences in SQL features, types, collation, locking, or transaction behavior can matter. If production uses another engine, run a smaller set of integration tests against that engine as well. Keep test data representative, and test both the successful path and important failure paths, such as looking up a missing record.

## API contract and component tests

A component test exercises a service component through a boundary such as an HTTP route, while keeping unrelated services out of scope. In the example, the API runs in-process through FastAPI's test client and writes to a real SQLite database. This is broader than a unit test but does not require a deployed server.

A contract test checks an agreement between a provider and its consumers. The contract includes details callers rely on: paths, methods, request fields, response fields, and status codes. FastAPI can generate an OpenAPI description from route definitions; a test can check that important parts are present. That check is useful, but it is not by itself proof that a separate consumer can use the service. Consumer-driven contract tools, such as Pact, can record and verify expectations from both sides.

Test behavior and contract separately when they answer different questions. A route can return the right status for one example while its published schema omits a request field. Equally, a valid schema does not guarantee that the endpoint actually saves data.

```mermaid
sequenceDiagram
    participant Test
    participant API as API component
    participant DB as Test database
    Test->>API: POST /tasks with title
    API->>DB: INSERT task
    DB-->>API: new task ID
    API-->>Test: 201 response with task
    Test->>API: GET /tasks/{id}
    API->>DB: SELECT task
    DB-->>API: stored row
    API-->>Test: task response
```

## Browser automation and Playwright

A browser test drives an actual browser engine through actions a person could take. Playwright can navigate to a page, locate controls, enter text, click buttons, and assert what becomes visible. This checks interactions across the frontend and backend, not just an isolated function.

Prefer accessible locators such as labels and roles. They describe how a user encounters a control and are usually less brittle than selectors tied to layout or styling. A browser test should focus on a small number of high-value journeys, such as creating a task and seeing confirmation. Keep detailed input validation and database edge cases in faster tests closer to those behaviors.

Browser tests still need controlled data and a known starting point. Avoid depending on a shared account or an unpredictable live service. Use a test environment, make the test data unique where necessary, and clean up if the system does not reset itself. A test that passes only when run first is not reliable.

## Worked example

This example builds a small task API, tests its database behavior and published contract, and shows a Playwright test for a frontend that uses the API. The API tests are runnable as written. The browser test assumes your frontend runs locally and has a form labeled “Task,” an “Add task” button, and a list showing saved tasks. Those accessible names are part of the example's UI contract.

First, create a virtual environment and install the API test dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install fastapi uvicorn pytest httpx
```

On Windows, activate the environment with `.venv\Scripts\activate`. Save this as `app.py`:

```python
import os
import sqlite3
from contextlib import closing

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel


class TaskIn(BaseModel):
    title: str


def create_app(db_path: str) -> FastAPI:
    app = FastAPI()

    with closing(sqlite3.connect(db_path)) as db:
        with db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS tasks "
                "(id INTEGER PRIMARY KEY, title TEXT NOT NULL)"
            )

    @app.post("/tasks", status_code=201)
    def create_task(task: TaskIn):
        with closing(sqlite3.connect(db_path)) as db:
            with db:
                cursor = db.execute(
                    "INSERT INTO tasks (title) VALUES (?)", (task.title,)
                )
                task_id = cursor.lastrowid
        return {"id": task_id, "title": task.title}

    @app.get("/tasks/{task_id}")
    def get_task(task_id: int):
        with closing(sqlite3.connect(db_path)) as db:
            row = db.execute(
                "SELECT id, title FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return {"id": row[0], "title": row[1]}

    return app


app = create_app(os.environ.get("TASK_DB", "tasks.sqlite3"))
```

The SQL uses `?` parameters rather than joining user input into a query string. The factory accepts a database path so tests can choose their own file. The default path is for local running; never set it to a production database for tests.

Now save `test_app.py`. One test checks the round trip through the API and database. The other checks that the generated API description advertises the create operation's status and JSON request body.

```python
from fastapi.testclient import TestClient

from app import create_app


def test_task_round_trip(tmp_path):
    client = TestClient(create_app(str(tmp_path / "test.sqlite")))

    created = client.post("/tasks", json={"title": "Buy oat milk"})
    assert created.status_code == 201
    task = created.json()
    assert task == {"id": 1, "title": "Buy oat milk"}

    fetched = client.get(f"/tasks/{task['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == task


def test_openapi_describes_task_creation(tmp_path):
    app = create_app(str(tmp_path / "contract.sqlite"))
    operation = app.openapi()["paths"]["/tasks"]["post"]

    assert "201" in operation["responses"]
    assert "application/json" in operation["requestBody"]["content"]
```

Run the API tests:

```bash
pytest -q
```

Expected result:

```text
..                                                                       [100%]
2 passed
```

The first test verifies actual persistence: it creates a task, then reads it back using a separate request. The temporary database keeps the test independent of local application data. The contract test checks a small, intentional part of the generated schema rather than snapshotting the entire document, which could make unrelated schema changes noisy.

For the browser journey, install Playwright in the frontend project and install a browser:

```bash
npm install --save-dev @playwright/test
npx playwright install chromium
```

Save this test as `tests/task.spec.ts`:

```typescript
import { test, expect } from "@playwright/test";

test("a user can create a task", async ({ page }) => {
  await page.goto("http://127.0.0.1:3000");
  await page.getByLabel("Task").fill("Buy oat milk");
  await page.getByRole("button", { name: "Add task" }).click();

  await expect(
    page.getByRole("listitem", { name: "Buy oat milk" })
  ).toBeVisible();
});
```

Run it while your frontend and API are available at the expected local addresses:

```bash
npx playwright test
```

The expected result is one passing browser test. If your project uses another port or accessible name, update the test to match the real interface. In a team project, configure Playwright's `webServer` option to start the frontend automatically, so a developer or CI job does not need to start it by hand.

The test checks the user-visible result, not how the frontend implements its request. If it fails, use the browser's trace or logs to narrow down whether navigation, the form action, the API response, or the rendered list is responsible.

```json
{
  "kind": "sequence",
  "frames": [
    {"label": "Fill the labeled field", "focus": "user input", "durationMs": 700},
    {"label": "Submit the form", "focus": "browser action", "durationMs": 700},
    {"label": "Confirm the task appears", "focus": "visible outcome", "durationMs

```
## Trade-offs and failure modes

A simple solution is often easier to understand and test; a more flexible solution may add setup and operational cost. Choose the smallest design that meets the requirements. Check invalid inputs, missing data, repeated operations, timeouts, partial failures, and dependency changes. Make the expected behaviour explicit before implementation.

## Common mistakes

- Applying integration tests and databases without checking its assumptions.
- Testing only the happy path.
- Adding abstraction before a real requirement needs it.
- Leaving errors difficult to inspect or recover from.

## In an interview

Restate the problem and constraints first. Explain a simple baseline, then show how the module's main technique improves correctness, clarity, or reliability. Trace a small example and discuss boundary cases. Finish by explaining the trade-off you would monitor in production.

## Practice

1. Explain integration tests and databases and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply integration tests and databases with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [pytest Documentation](https://docs.pytest.org/en/stable/)
- [Vitest Guide](https://vitest.dev/guide/)
- [Playwright Documentation](https://playwright.dev/docs/intro)
