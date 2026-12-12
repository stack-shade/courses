<!-- layout: title -->
# Testing real systems
## Databases, APIs, and browsers

Choose the right test boundary for persistence, service interfaces, and user journeys.

- Database integration · API component · contract · browser
- Goal: confidence at the boundary that matters

???
Unit tests can pass while a database query or browser interaction still fails. In this lesson, we’ll match tests to the risks they are meant to cover.

---

<!-- layout: statement -->
# Follow the request through the system

```mermaid
flowchart LR
    User --> Browser
    Browser -->|HTTP request| API
    API -->|SQL| Database
    Database -->|rows| API
    API -->|HTTP response| Browser
    Browser --> User


A wider test boundary covers more interactions, but a failure may be harder to locate.

???
A request crosses several boundaries: browser, HTTP, API code, and database. Tests can enter the flow at different points, so choose the narrowest boundary that still covers the risk.
```

---

<!-- layout: statement -->
# Match the test to the question

| Test level | Exercises | Useful question |
|---|---|---|
| Database integration | Application code + real database | Does saving and reading data work together? |
| API component | A service boundary, often with a real database | Does this endpoint validate, persist, and respond? |
| Contract | Agreed request and response shape | Can a consumer rely on the documented interface? |
| Browser | A user journey in a real browser | Can someone complete this important task? |

???
These levels answer different questions rather than replacing one another. Put detailed checks close to the behavior, and use broader tests for important interactions across boundaries.

---

<!-- layout: statement -->
# Test real persistence in isolation

- Use a real database engine to exercise actual queries.
- Give each test a disposable database or uniquely managed schema.
- Keep test data independent; never point tests at production data.
- Check successful paths and important failures, such as a missing record.
- SQLite is convenient, but may differ from the production database.

???
A mocked repository cannot prove that SQL runs or that data can be read back. A temporary database helps make the test repeatable and separate from local application data.

---

<!-- layout: statement -->
# Test API behavior and its contract

| Component behavior | Published contract |
|---|---|
| Call a route through an in-process test client. | Check paths, methods, request fields, response fields, and status codes. |
| Use a real test database to verify persistence. | Inspect the generated OpenAPI description for important details. |
| Example: create a task, then fetch it. | Consumer-driven tools such as Pact can record and verify expectations from both sides. |

A valid schema does not prove the endpoint saves data. A successful example response does not prove the published schema is complete.

???
The component test and contract check answer related but separate questions. Keep each assertion focused on what callers rely on, rather than snapshotting an entire schema when a small check will do.

---

<!-- layout: statement -->
# Worked example: verify the round trip

```python
from fastapi.testclient import TestClient
from app import create_app


def test_task_round_trip(tmp_path):
    client = TestClient(create_app(str(tmp_path / 'test.sqlite')))

    created = client.post('/tasks', json={'title': 'Buy oat milk'})
    assert created.status_code == 201
    task = created.json()
    assert task == {'id': 1, 'title': 'Buy oat milk'}

    fetched = client.get(f"/tasks/{task['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == task


Run from the project directory:

bash
pytest -q


???
The test creates a task through the API and reads it back through a separate request. The temporary SQLite file lets the test exercise real persistence without relying on local application data.
```

---

<!-- layout: statement -->
# Check a user-visible journey

typescript
import { test, expect } from '@playwright/test';

test('a user can create a task', async ({ page }) => {
  await page.goto('http://127.0.0.1:3000');
  await page.getByLabel('Task').fill('Buy oat milk');
  await page.getByRole('button', { name: 'Add task' }).click();

  await expect(
    page.getByRole('listitem', { name: 'Buy oat milk' })
  ).toBeVisible();
});


Run while the frontend and API are available:

```bash
npx playwright test


???
This browser test checks that a person can enter a task and see it appear. Accessible labels and roles describe how users encounter controls and are generally less brittle than selectors tied to styling or layout.
```

---

<!-- layout: statement -->
# Know what each test cannot prove

A test double can focus a test, but it cannot prove the real database accepts the SQL or the browser can use the interface.

A browser test covers more interactions, but it is slower to diagnose and depends on controlled setup.

SQLite may not match production database features or behavior. If production uses another engine, run a smaller set of integration tests against it too.

???
No single test boundary gives confidence about every part of a system. Use test doubles when they help answer a focused question, and use real dependencies where their behavior is the risk.

---

<!-- layout: statement -->
# Make failures reproducible

- Don’t share unpredictable data or depend on a test running first.
- Use a known starting state, unique test data where needed, and cleanup when the system does not reset itself.
- Don’t treat a valid OpenAPI schema as proof of working persistence.
- Don’t use a browser test for every validation edge case.
- If a browser test fails, use its trace or logs to narrow down navigation, form action, API response, or rendering.

???
Isolation and scope make failures easier to reproduce and diagnose. Start with the boundary most likely to expose the risk, then use browser traces or logs to narrow a broader failure.

---

<!-- layout: recap -->
# Choose a boundary. Verify a behavior.

- **Database integration:** real queries and persistence in an isolated database.
- **API component:** endpoint behavior through a service boundary.
- **Contract:** the interface consumers can rely on.
- **Browser:** an important, visible user journey.

**Practise:** run the round-trip and OpenAPI tests, then run the Playwright task journey against your local app.

???
Reliable testing combines focused checks at several boundaries. Practise by running the examples, then confirm your test data is isolated and your browser test uses the interface’s real accessible names.
