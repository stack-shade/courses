---
title: "Shipping an LLM feature"
subtitle: "Module 6: Models, serving and shipping"
---

<!-- layout: title -->
# Shipping an LLM feature
A design review from targets to the post-launch loop.

???
This final lesson puts the course together. We review the design of a reply-drafting feature for support agents, write targets, build a launch checklist, roll it out in stages, and run the first post-launch review.

---

<!-- layout: bullets -->
# A hypothetical Friday launch
- On for **all 1,200 agents** at once
- A Thursday prompt tweak quotes an **old refund window**
- Cost runs at **3× the estimate** from regenerations
- No holdout, so **no proof** it helps

???
Picture a team that ships a good demo to everyone on a Friday. By Monday they have a policy error in sent replies, a cost overrun and no way to measure impact. Every fix is something from this course. What was missing was putting them together before launch.

---

<!-- layout: diagram -->
# Launch as locked doors
```mermaid
flowchart LR
    D["Design with targets"] --> OE["Offline evals"]
    OE --> SH["Shadow"]
    SH --> C["Canary 5%"]
    C --> R["Ramp to 100%"]
    R --> L["Review loop"]
    L --> OE
    R -.-> K["Kill switch"]
```
Each door opens only on evidence you defined in advance.

???
Each stage exposes the feature to more people, and each door opens only when the evidence meets a bar written at design time. A kill switch can always send everyone back. And every later change loops back through the same doors.

---

<!-- layout: compare -->
# Problem, users, non-goals
## In scope
- Draft replies for 1,200 support agents
- Grounded in help centre and policies
- Agent edits and sends every reply
## Non-goals
- Sending without a human
- Refunds or account changes
- Languages other than English, at first

???
Non-goals are as important as goals. Saying a human sends every reply removes a whole class of risk and makes a first version shippable. Refunds and account changes stay out until the feature has earned trust.

---

<!-- layout: numbers -->
# Targets with numbers
- **90%** rubric pass on 400 cases; **0** critical red-team failures
- **1.5 s** p95 time to first token
- **$0.005** per draft, **$10,000** monthly budget (hypothetical)
- **40%** drafts sent with minor edits by week 4

???
Every target has a number and a measurement. Quality and safety come from offline evals. Latency comes from traces. Cost comes from token counts. Adoption comes from comparing drafts with what agents actually sent. Impact on handle time is measured against a holdout group.

---

<!-- layout: code -->
# Estimates
```text
tickets per day         60,000
drafts per ticket       1.3 (guess; measure in canary)
tokens per draft        2,500 in, 250 out
cost per draft          2,500 × $1/1M + 250 × $4/1M = $0.0035
per day                 78,000 × $0.0035 = $273
per month               about $8,200
```

???
The regeneration factor is a guess, so the design says how the canary will measure it and what happens if it is much higher: a per-ticket cap. Prices are hypothetical. Estimates like this turn a cost surprise into a gate you can check.

---

<!-- layout: diagram -->
# Architecture
```mermaid
flowchart LR
    T["Ticket"] --> CB["Context builder"]
    CB --> RT["Retrieval"]
    RT --> GW["Gateway and model"]
    GW --> OC["Output checks"]
    OC --> UI["Agent sees draft"]
    UI --> FB["Edits logged"]
```
Checks sit after the model and before the agent.

???
Each box is an earlier lesson. Retrieval supplies policies with IDs. The gateway handles limits, retries, fallback and cost tracking. Output checks catch personal data and unsupported policy claims; a failed check shows "No suggestion". Feedback logging links the draft, the sent text and the trace.

---

<!-- layout: bullets -->
# Evals before anyone sees a draft
- **Quality set:** 400 real tickets, rubric, calibrated grader
- **Red-team set:** 60 tickets built to break it
- **Regression rule:** drop over 2 points blocks the change
- Any **new critical failure** blocks the change

???
The quality set samples real tickets across categories. The red-team set asks for other customers' data, hides instructions in ticket text, and asks about retired policies. Every prompt, model or retrieval change re-runs both sets before it can ship.

---

<!-- layout: code -->
# Gates as code
```python
# excerpt: Gate and check() are defined in the article
GATES = [
    Gate("rubric_pass_rate", 0.90),
    Gate("critical_failures", 0, higher_is_better=False),
    Gate("p95_first_token_s", 1.5, higher_is_better=False),
    Gate("cost_per_draft_usd", 0.005, higher_is_better=False),
]

check("25%", {"rubric_pass_rate": 0.91, "critical_failures": 3,
              "p95_first_token_s": 1.3, "cost_per_draft_usd": 0.0035})
# critical_failures 3 FAIL -> decision: hold or roll back
```

???
Writing gates as code makes them hard to argue with on launch day. Online, the rubric score comes from grading a daily sample of production drafts, and critical failures come from output-check flags and agent reports.

---

<!-- layout: bullets -->
# Launch checklist, every row with evidence
- Targets signed off; eval and red-team runs pass
- Guardrails fail closed to "No suggestion"
- Injection tests pass; logs redact personal data
- Traces, cost alerts and a regeneration cap
- Feature flag, **tested kill switch**, holdout assigned
- On-call owner, runbook, weekly review booked

???
This is the condensed checklist from the article. The rule is that each row needs evidence: an eval run ID, a test, a dashboard, a flag flipped in staging. A promise to add monitoring later is not a checked box.

---

<!-- layout: anim -->
# Staged rollout
```anim
{
  "type": "graph",
  "title": "Staged rollout with gates",
  "nodes": [
    { "id": "off", "label": "Offline evals", "col": 0, "row": 1 },
    { "id": "sh", "label": "Shadow", "col": 1, "row": 1 },
    { "id": "df", "label": "Dogfood", "col": 2, "row": 1 },
    { "id": "c5", "label": "Canary 5%", "col": 3, "row": 1 },
    { "id": "r25", "label": "Ramp 25%", "col": 4, "row": 1 },
    { "id": "all", "label": "All agents", "col": 5, "row": 1 },
    { "id": "ks", "label": "Kill switch", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "off", "to": "sh" },
    { "from": "sh", "to": "df" },
    { "from": "df", "to": "c5" },
    { "from": "c5", "to": "r25" },
    { "from": "r25", "to": "all" },
    { "from": "r25", "to": "ks", "label": "gate fails" },
    { "from": "ks", "to": "c5", "label": "fix, retry" }
  ],
  "frames": [
    { "active": ["off"], "status": { "off": "92% pass" }, "caption": "The release candidate passes offline quality and red-team sets." },
    { "active": ["sh"], "edges": [["off", "sh"]], "status": { "sh": "no users" }, "caption": "Shadow mode runs on real tickets, shown to nobody." },
    { "active": ["df"], "edges": [["sh", "df"]], "status": { "df": "20 agents" }, "caption": "Twenty pilot agents use it and report problems." },
    { "active": ["c5"], "edges": [["df", "c5"]], "status": { "c5": "gates pass" }, "caption": "Canary at 5% of agents meets every gate for a week." },
    { "active": ["r25"], "edges": [["c5", "r25"]], "status": { "r25": "3 critical" }, "caption": "At 25%, three drafts quote a retired policy: a gate fails." },
    { "active": ["ks", "c5"], "edges": [["r25", "ks"], ["ks", "c5"]], "status": { "ks": "flag off" }, "caption": "The flag drops back to the canary group while the index is fixed." },
    { "active": ["all"], "edges": [["c5", "r25"], ["r25", "all"]], "status": { "all": "live" }, "caption": "After the fix passes evals again, the ramp resumes to all agents." }
  ]
}
```
Rollback is a flag flip, not a deploy.

???
Shadow mode tests real traffic with zero user risk. Dogfood gets direct reports. The canary at five percent is about thirty-nine hundred drafts a day, enough to measure acceptance within about a point and a half. At twenty-five percent a gate fails, the flag drops exposure back, the fix goes through the gates, and the ramp resumes.

---

<!-- layout: bullets -->
# Rollout rules
- Hold each stage for a **full weekly cycle**
- Roll back on any critical failure, **no meeting needed**
- **Change one thing** per stage
- Keep a **random holdout** until impact is measured

???
Ticket types vary by day of the week, so short stages miss them. Rollback decisions are agreed in advance, so nobody debates them during an incident. One change per stage means you know what moved the metric, and the holdout gives you an honest comparison.

---

<!-- layout: anim -->
# The first post-launch review
```anim
{
  "type": "table",
  "title": "Post-launch review against targets",
  "columns": ["metric", "target", "week 4", "week 5"],
  "frames": [
    { "rows": [["rubric pass", "90%", "91%", "-"], ["p95 first token", "1.5 s", "1.3 s", "-"], ["drafts per ticket", "1.3", "1.9", "-"], ["cost per month", "$10,000", "$12,000", "-"], ["acceptance", "40%", "37%", "-"]], "highlight": [[2, 2], [3, 2], [4, 2]], "caption": "Week 4: quality and latency pass; cost and acceptance miss." },
    { "rows": [["rubric pass", "90%", "91%", "92%"], ["p95 first token", "1.5 s", "1.3 s", "1.3 s"], ["drafts per ticket", "1.3", "1.9", "1.4"], ["cost per month", "$10,000", "$12,000", "$8,800"], ["acceptance", "40%", "37%", "42%"]], "highlight": [[2, 3], [3, 3], [4, 3]], "caption": "Week 5: better retrieval cuts regenerations, cost and misses." }
  ]
}
```
Illustrative numbers.

???
In week four, quality and latency pass, but agents regenerate nearly twice per ticket, pushing cost over budget, and acceptance is below target. Traces show weak retrieval in billing and shipping tickets. Those tickets become eighty new eval cases, the retrieval fix ships through the gates, and week five meets every target.

---

<!-- layout: statement -->
# Production failures become eval cases
Every fix ships through the same gates as the launch.

???
This is the loop that keeps a feature healthy. Traces show where it fails, those cases join the eval set, the fix is tested against old and new cases, and it ships through shadow and canary again. Launch is the start of this loop, not the end.

---

<!-- layout: bullets -->
# Failure modes after launch
- **Silent drift:** sample-grade production daily
- **Cost creep:** alert per feature and per action
- **Automation bias:** watch zero-edit sends
- **Feedback loops:** review before reusing agent edits

???
Quality drifts with model updates, index changes and ticket mix. Cost creeps with regenerations and longer threads. Agents may start sending drafts unread. And if accepted errors flow back into eval data, they become the new normal. Each one needs a metric and an owner.

---

<!-- layout: quiz -->
# Handle time fell 12% after launch. What do you need to credit the feature?
- Nothing more; the drop is large enough
- A comparison with a random holdout group over the same period (correct)
- A higher rubric pass rate
- A survey of agents

???
Ticket volume and mix change all the time, so a before-and-after drop could have many causes. A randomly assigned holdout over the same period is the honest comparison. Rubric scores and surveys are useful, but they do not measure impact.

---

<!-- layout: recap -->
# Recap
- Write targets with numbers before you build
- Estimate tokens and cost, including regenerations
- Gate every stage on evidence; keep a tested kill switch
- Shadow, dogfood, canary, ramp, with a holdout
- Every checklist row needs evidence
- Turn production failures into eval cases

???
Shipping an LLM feature is a process, not an event. Write the targets, build on retrieval, a gateway, checks and tracing, roll out through gates, measure against a holdout, and keep reviewing. That closes the course: you now have every piece needed to ship and run one.
