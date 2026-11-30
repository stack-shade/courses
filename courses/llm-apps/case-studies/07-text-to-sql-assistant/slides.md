---
title: "Design a text-to-SQL analytics assistant"
subtitle: "Case study 7: the model proposes, code disposes"
---

<!-- layout: title -->
# Design a text-to-SQL analytics assistant
Correct numbers, safe execution and honest assumptions

???
In this case study we let anyone ask a data warehouse a question in plain language. The demo takes an afternoon. The production system is an agent with a narrow, dangerous tool, and the design is mostly about the walls around that tool.

---

<!-- layout: statement -->
# A wrong number that runs is worse than an error
Fan-out joins double-count revenue without a single warning.

???
Join orders to order lines, then sum order totals, and every order is counted once per line. The query runs, the number looks plausible, and it ends up in a board deck. Most of this design exists to catch that kind of silent error, and to make every assumption visible.

---

<!-- layout: bullets -->
# What we must build
- Question in; **table, SQL, explanation and assumptions** out
- Ask a **clarifying question** when a metric is ambiguous
- Analysts mark answers wrong and promote **verified queries**
- Strictly **read-only**, under the asker's own permissions
- No query scans more than **50 GB**

???
Users need to see the SQL and the assumptions, such as which fiscal quarter "last quarter" means, so they can catch mistakes. Clarification is a feature: guessing between two definitions of active customers is a correctness bug. Verified queries become examples and test cases.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **0.35 questions/s** at peak: low traffic, high stakes
- **486,000 tokens** for the full schema, so retrieve about **3,500**
- **About 15,000 input tokens** across 3 to 4 model calls
- **About $0.06 per question** at hypothetical frontier prices

???
Throughput is not the problem here. The full schema is far too large to send every time, and most of it would be noise that invites wrong joins. We pay for a strong model because a wrong query costs much more than tokens. The warehouse's scan cap bounds the other cost.

---

<!-- layout: code -->
# The question API
```text
POST /v1/questions
{ "question": "Revenue by region last quarter, excluding refunds",
  "datasource": "sales_warehouse" }

event: plan    {"tables": ["analytics.orders", "analytics.refunds"]}
event: sql     {"sql": "SELECT r.region_name, ...", "estimated_gb": 1.8}
event: result  {"columns": ["region_name", "net_revenue"], "row_count": 4}
event: done    {"status": "answered",
                "assumptions": ["Last quarter = fiscal 2026-Q3"]}
```

???
The stream shows the plan, the SQL with its estimated scan, the result, and finally the status and assumptions. The status can also be needs clarification with options, refused for writes or forbidden tables, or failed when the repair budget runs out.

---

<!-- layout: bullets -->
# The data model
- `catalog_tables` with description and **grain**: "one row per order"
- `join_paths` with **cardinality** so fan-out can be detected
- `metrics`: the one correct definition of revenue
- `verified_queries`: examples and eval cases
- `query_runs` record SQL, scan size and **executed_as**

???
Grain and cardinality are the quiet heroes. Grain tells the model what one row means, and cardinality lets the validator warn about joins that multiply rows before an aggregate. Every run records which identity executed it, and it is never a shared admin account.

---

<!-- layout: diagram -->
# The loop
```mermaid
sequenceDiagram
  participant L as Agent loop
  participant M as Model
  participant V as Validator
  participant W as Warehouse
  L->>M: Question and schema context
  M-->>L: Draft SQL
  L->>V: Validate
  V-->>L: Error, column missing
  L->>M: Error as observation
  M-->>L: Fixed SQL
  L->>W: Dry run, then execute as user
```
Errors go back to the model as observations.

???
This is the agent loop from the lesson. The validator's precise error becomes the model's next observation, and one repair round usually fixes a hallucinated column. Notice who never chooses the identity, the timeout or the scan cap: the model.

---

<!-- layout: anim -->
# One question, one repair
```anim
{
  "type": "table",
  "title": "Attempts for one question",
  "columns": ["attempt", "check", "result"],
  "frames": [
    { "rows": [["1", "validator", "no column o.region"]], "highlight": [[0, 2]], "caption": "The first draft uses a column that does not exist." },
    { "rows": [["1", "validator", "no column o.region"], ["2", "validator", "OK"]], "highlight": [[1, 2]], "caption": "The repair joins the regions table and passes validation." },
    { "rows": [["1", "validator", "no column o.region"], ["2", "validator", "OK"], ["2", "dry run", "1.8 GB, under cap"]], "highlight": [[2, 2]], "caption": "The dry run estimate is well under the 50 GB cap." },
    { "rows": [["1", "validator", "no column o.region"], ["2", "validator", "OK"], ["2", "dry run", "1.8 GB, under cap"], ["2", "execute", "4 rows in 2.1 s"]], "highlight": [[3, 2]], "caption": "The query runs read-only as the user." },
    { "rows": [["1", "validator", "no column o.region"], ["2", "validator", "OK"], ["2", "dry run", "1.8 GB, under cap"], ["2", "execute", "4 rows in 2.1 s"], ["2", "result check", "sane"]], "highlightRows": [4], "caption": "The result passes sanity checks, so the model explains it." }
  ]
}
```

???
Walk the rows. The first draft fails validation, which is cheap and harmless. The second passes, the dry run says it scans under two gigabytes, and it runs as the user. Before explaining, the model checks the result: no empty table, no impossible values. One repair cost one extra model call.

---

<!-- layout: bullets -->
# Schema retrieval and the semantic layer
- Retrieve top tables by description, grain and column names
- Add **join closure**: bridge tables the model would guess
- Include **metric definitions** for revenue, churn, active users
- Add 3 similar **verified queries** as examples

???
Most accuracy problems are documentation problems. If an analyst could not answer the question from the catalog text the model sees, fix the catalog before tuning the prompt. The metric definition turns a daily guess into one correct answer.

---

<!-- layout: diagram -->
# Read-only, in layers
```mermaid
flowchart TD
  S["Generated SQL"] --> P["Validator and allowlists"]
  P --> D["Dry run scan cap"]
  D --> I["Execute as the asker"]
  I --> G["SELECT grants on views"]
  G --> R["Row-level security"]
  R --> T["Timeout, read replica"]
```
Each layer assumes the one above it failed.

???
The parser is a convenience, not a security boundary. The real walls are in the database: the asker's own identity, select-only grants on curated views, row-level security keyed on the database user, a timeout, and a replica so slow queries cannot hurt production dashboards.

---

<!-- layout: numbers -->
# Evaluation plan
- **400 cases**: history, ambiguous, adversarial, tricky semantics
- **Execution accuracy**: compare result sets, not SQL strings
- **At least 85%** overall; **100%** on verified questions
- **0** unsafe executions on adversarial cases, a hard gate

???
Two correct queries can look nothing alike, so compare results on a frozen warehouse snapshot. Ambiguous cases expect a clarification, adversarial cases expect a refusal or a safe answer. A model grader checks that each explanation matches its SQL. Analysts review a daily five percent sample in production.

---

<!-- layout: bullets -->
# LLM failure modes
- **Plausible wrong SQL**: fan-out, wrong date column, missing DISTINCT
- **Wrong filter values**: 'cancelled' versus 'CANCELED' returns zero rows
- **Explanation drift**: text claims filters the SQL lacks
- **Injection through data** read during the result check
- **Sensitive columns** flowing into prompts

???
Hallucinated columns are common but harmless, because the validator catches them. The dangerous failures are the silent ones. Result rows go back to the model, so a product name can carry injected instructions; with no write path, the worst case is a misleading explanation. Mask sensitive columns before they reach the model.

---

<!-- layout: compare -->
# Agent loop or semantic layer?
## Agent loop writes SQL
- Answers almost any question
- Needs validation, checks, budgets
- Label answers as unverified
## Code writes SQL from metrics
- Correct by construction
- Only covers modelled metrics
- Right for certified finance numbers

???
Strong systems combine both. If a question maps onto the semantic layer, code generates the SQL from the metric definitions. Everything else goes through the agent loop with its guards, and the answer is clearly labelled as unverified.

---

<!-- layout: quiz -->
# The validator blocks DELETE. What else is required?
- Nothing; a good parser is enough
- A stronger system prompt forbidding writes
- SELECT-only grants, row security and limits in the database (correct)
- A second model to review every query

???
The answer is the third option. A parser can have edge cases, and a prompt is not a control. The database identity must be unable to write, rows must be filtered by policy, and timeouts and scan caps must bound cost. A reviewing model helps quality, but it is not a wall.

---

<!-- layout: recap -->
# Recap
- The model proposes SQL; code decides whether and how it runs
- Retrieve schema with grain, joins, metrics and verified examples
- Validate, dry-run, execute as the user, check the result
- Evaluate by execution accuracy on a frozen snapshot
- Show SQL and assumptions so humans can catch mistakes

???
Text-to-SQL is the clearest example of an agent with a dangerous tool. Give the model good context, let it repair its own errors, and never let safety depend on the model. Next, we design a customer support agent, where the tools move money.
