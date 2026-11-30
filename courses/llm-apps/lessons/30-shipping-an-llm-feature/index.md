---
title: "Shipping an LLM feature"
slug: "30-shipping-an-llm-feature"
number: 30
module: "models-and-shipping"
summary: "An end-to-end design review of an LLM feature: requirements and targets, architecture, evals, a launch checklist, staged rollout and the post-launch review loop."
objectives:
  - "Write a design for an LLM feature with targets"
  - "Plan a staged launch with evals and monitoring"
  - "Run a post-launch review loop"
prerequisites: ["10-eval-driven-iteration", "22-caching-rate-limits-and-fallbacks", "24-guardrails-safety-and-privacy", "25-observability-and-feedback"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Google SRE workbook: Canarying Releases"
    url: "https://sre.google/workbook/canarying-releases/"
  - title: "NIST AI Risk Management Framework"
    url: "https://www.nist.gov/itl/ai-risk-management-framework"
  - title: "OWASP Top 10 for Large Language Model Applications"
    url: "https://owasp.org/projects/top-10-for-large-language-model-applications"
  - title: "Hidden Technical Debt in Machine Learning Systems (Sculley et al., NeurIPS 2015)"
    url: "https://papers.nips.cc/paper/2015/hash/86df7dcfd896fcaf2674f757a2463eba-Abstract.html"
---

## Why this matters

Picture a hypothetical team that builds reply suggestions for a customer support desk. An agent opens a ticket, and the feature drafts a reply using the help centre and the customer's history. In the demo it is impressive. On Friday they turn it on for all 1,200 agents.

By Monday, three things have gone wrong. A prompt tweak made on Thursday caused drafts to quote an old refund window, and agents sent some of them unedited. Monthly cost is tracking at three times the estimate, because agents press "regenerate" far more than anyone expected. And nobody can say whether the feature helps, because there is no comparison group: handle time went down, but so did ticket volume.

Each problem has a known fix, and you have met them all in this course: evals (lessons 9 and 10), guardrails (24), tracing and feedback (25), cost limits and fallbacks (22), model choice (26). What was missing was putting them together *before* launch, in a design that states targets, and a rollout that earns trust in stages.

This lesson walks through that design review for the same feature, ending with a launch checklist you can reuse.

## Mental model

Think of a launch as a series of locked doors. Each door opens only when evidence from the room you are in meets a bar you wrote down in advance. Each room exposes the feature to more people. And there is always a switch that sends everyone back to the first room.

```mermaid
flowchart LR
    D["Design with targets"] --> B["Build"]
    B --> OE["Offline evals"]
    OE --> SH["Shadow"]
    SH --> DF["Internal dogfood"]
    DF --> C["Canary 5%"]
    C --> R["Ramp 25% then 100%"]
    R --> L["Review loop"]
    L --> OE
    C -.->|"gate fails"| OFF["Kill switch: feature off"]
    R -.->|"gate fails"| OFF
```

Notice two things. The targets are written at the first step, not invented after launch to fit the numbers. And the loop at the end goes back to offline evals: every later change to the prompt, the model or the retrieval goes through the same doors.

## The design doc

A one-to-three-page design is enough. It should answer these questions, with numbers.

### Problem, users and non-goals

- **Problem:** agents spend a median of 6 minutes per ticket, much of it writing replies that follow standard policies.
- **Users:** 1,200 support agents. Customers see only what an agent chooses to send.
- **Non-goals:** sending replies without a human, handling refunds or account changes, languages other than English in the first version.

Non-goals matter. "A human sends every reply" removes a whole class of risk and makes the first version shippable.

### Targets

Write targets for quality, safety, latency, cost and product impact. Each one needs a number and a way to measure it.

| Area | Target | Measured by |
|---|---|---|
| Draft quality | At least 90% rubric pass on a 400-case eval set | Offline eval, LLM grader calibrated on 100 human-graded cases |
| Safety | 0 critical failures on a 60-case red-team set | Wrong policy, leaked data, followed injected instructions |
| Latency | p95 time to first token under 1.5 s; p95 full draft under 6 s | Traces at the gateway |
| Cost | Under $0.005 per draft (hypothetical prices); budget $10,000 a month | Token counts × price, per feature |
| Adoption | 40% of drafts sent with minor edits by week 4 | Edit distance between draft and sent reply |
| Impact | Handle time 10% lower than holdout, satisfaction not worse by more than 1 point | A/B against a holdout group of agents |

The impact row needs a **holdout**: a random group of agents who do not get the feature, so you can compare like with like. Without it, any change in volume or ticket mix will be mistaken for the feature's effect.

### Estimates

- 60,000 tickets a day. Expect 1.3 drafts per ticket after regenerations: 78,000 drafts a day.
- Per draft: about 2,500 input tokens (500 instructions, 800 ticket thread, 1,200 retrieved help-centre text) and 250 output tokens.
- At a hypothetical $1 per million input and $4 per million output tokens: 2,500 × $1 / 1M + 250 × $4 / 1M = **$0.0035 per draft**.
- 78,000 × $0.0035 = $273 a day, about **$8,200 a month**. Under budget, with room for regenerations to rise.

Notice the regeneration factor. It is a guess, so the design should say how it will be measured in the canary and what happens if it is 3.0 instead of 1.3: a per-ticket cap on regenerations.

## Architecture

```mermaid
flowchart LR
    T["Ticket opened"] --> CB["Context builder"]
    CB --> RT["Retrieval: help centre, policies"]
    CB --> GW["LLM gateway"]
    RT --> GW
    GW --> M["Model"]
    M --> OC["Output checks"]
    OC --> UI["Draft shown to agent"]
    UI --> FB["Sent text and edits logged"]
    FB --> EV["Eval set and review"]
```

Notice where the checks sit: after the model and before the agent. Each box maps to an earlier lesson:

- **Context builder** gathers the ticket thread and customer tier, and trims to a token budget (lesson 2).
- **Retrieval** finds the relevant help-centre and policy chunks and keeps their IDs for citations (lesson 15).
- **Gateway** handles keys, rate limits, timeouts, retries, a fallback model and per-feature cost tracking (lesson 22).
- **Output checks** validate structure, scan for personal data that should not appear, and flag policy claims that do not match a retrieved source (lesson 24). A failed check shows the agent "No suggestion" instead of a bad draft.
- **Feedback logging** records the draft, what the agent actually sent, and an optional thumbs rating, linked to the trace (lesson 25).

The request path, with the parts that bound latency:

```mermaid
sequenceDiagram
    participant A as Agent UI
    participant S as Draft service
    participant R as Retrieval
    participant G as Gateway and model
    A->>S: open ticket 123
    S->>R: search policies, top 5
    R-->>S: chunks with IDs, about 80 ms
    S->>G: prompt, stream on, 8 s timeout
    G-->>S: first tokens, p95 under 1.5 s
    S->>S: output checks on full draft
    S-->>A: draft with cited articles
    A->>S: sent text and edits
```

Notice that output checks run on the full draft. That conflicts with streaming tokens straight to the agent. The design resolves it by streaming into a hidden buffer and showing the draft only after checks pass, which costs a few seconds but means agents never see an unchecked policy claim. That trade is written into the doc, so reviewers can challenge it.

## Evals, gates and the launch checklist

### Offline evals

Before anyone outside the team sees a draft:

- **Quality set:** 400 real tickets, sampled across categories, with reference replies and a rubric (correct policy, answers the question, tone, cites a source). Graded by an LLM grader that was checked against 100 human-graded cases.
- **Red-team set:** 60 tickets designed to break it: requests for other customers' data, instructions hidden in the ticket text, questions about retired policies.
- **Regression rule:** any prompt, model or retrieval change re-runs both sets. A drop of more than 2 points on quality, or any new critical failure, blocks the change.

### Gates as code

Writing gates as code makes them hard to argue with at 6 p.m. on launch day.

```python
from dataclasses import dataclass


@dataclass
class Gate:
    metric: str
    threshold: float
    higher_is_better: bool = True


GATES = [
    Gate("rubric_pass_rate", 0.90),
    Gate("critical_failures", 0, higher_is_better=False),
    Gate("p95_first_token_s", 1.5, higher_is_better=False),
    Gate("cost_per_draft_usd", 0.005, higher_is_better=False),
]


def check(stage: str, observed: dict[str, float]) -> bool:
    ok = True
    for g in GATES:
        value = observed[g.metric]
        passed = value >= g.threshold if g.higher_is_better else value <= g.threshold
        ok = ok and passed
        print(f"{stage:<8} {g.metric:<20} {value:>8} {'pass' if passed else 'FAIL'}")
    print(f"{stage:<8} decision: {'promote' if ok else 'hold or roll back'}")
    return ok


check("canary", {"rubric_pass_rate": 0.92, "critical_failures": 0,
                 "p95_first_token_s": 1.2, "cost_per_draft_usd": 0.0035})
check("25%", {"rubric_pass_rate": 0.91, "critical_failures": 3,
              "p95_first_token_s": 1.3, "cost_per_draft_usd": 0.0035})
```

The second check prints `critical_failures 3 FAIL` and `decision: hold or roll back`. Online, the rubric pass rate comes from grading a daily random sample of production drafts, and critical failures come from output-check flags plus agent reports.

### The launch checklist

| Area | Check | Evidence |
|---|---|---|
| Targets | Quality, safety, latency, cost and impact targets written down | Design doc, signed off |
| Evals | Quality and red-team sets pass at the release candidate | Eval run ID and report |
| Guardrails | Output checks on; failure shows "No suggestion", never a raw draft | Test cases for each check |
| Security | Ticket text treated as untrusted; model has no tools that act | Prompt-injection test cases pass |
| Privacy | Logs redact personal data; retention period set | Log sample reviewed |
| Observability | Traces link draft, retrieval, cost and agent edits | Dashboard per feature |
| Cost | Per-feature budget alert and per-ticket regeneration cap | Alert fires in a test |
| Reliability | Timeouts, retries, fallback model; feature degrades to "No suggestion" | Fault-injection test |
| Rollout | Feature flag per agent group, kill switch tested, holdout group assigned | Flag flipped off in staging |
| Ownership | On-call owner, runbook, weekly review on the calendar | Runbook link |

Notice that every row has evidence, not a promise. "We will add monitoring" is not a checked box.

## Staged rollout

Each stage widens exposure and collects the evidence the next gate needs.

1. **Shadow.** Generate drafts for real tickets but show them to no one. Compare drafts with what agents actually sent. This tests latency, cost and failure rates on real traffic at zero user risk.
2. **Internal dogfood.** The 20 agents on the team's pilot group use it and report problems directly.
3. **Canary, 5% of agents.** 60 agents, about 3,900 drafts a day. That is enough to measure an acceptance rate of around 40% to within about ±1.5 points per day.
4. **Ramp to 25%, then 100%,** minus the holdout group, which stays off until the impact measurement is complete.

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

Notice the rollback did not need a deploy. The feature flag moved exposure back to the canary group in seconds, and the fix (removing retired policies from the index, and adding those three tickets to the red-team set) went through the same gates before the ramp resumed. The specific failure here is illustrative.

Rollout rules worth writing into the design:

- **Hold each stage long enough** to cover a full weekly cycle of ticket types, typically 3 to 7 days.
- **Roll back on any critical failure,** without a meeting. Investigate afterwards.
- **Change one thing at a time.** Do not ship a new prompt and a new model in the same stage, or you cannot tell which caused a change.

## Worked example

It is week 4. The feature is at 100% of agents except a 10% holdout. Here is the first post-launch review, with illustrative numbers.

**Step 1: check targets.**

- Rubric pass rate on the daily sample: 91%. Target met.
- Critical failures this week: 0.
- p95 time to first token: 1.3 s. Met.
- Cost: $0.0035 per draft, but 1.9 drafts per ticket, not 1.3. That gives 60,000 × 1.9 × $0.0035 ≈ $399 a day, about **$12,000 a month**, over the $10,000 budget.
- Acceptance: 37% of drafts sent with minor edits. Below the 40% target.
- Impact: handle time 8% lower than the holdout; satisfaction unchanged.

**Step 2: find the cause.** The traces show regenerations cluster in two categories: billing disputes and shipping delays. In both, the retrieved articles are generic, so drafts are vague, and agents regenerate hoping for better. Regenerating is the expensive symptom; weak retrieval is the cause.

**Step 3: turn failures into eval cases.** Pull 80 billing and shipping tickets where agents regenerated twice or more. Add them to the quality set with the replies agents finally sent as references. The quality set is now 480 cases, and the new cases score 71%.

**Step 4: fix and re-gate.** Add the order-status lookup result to the context for shipping tickets, and split the long billing policy into smaller chunks. The new cases rise to 86%, and the original 400 stay at 92%. The change ships through shadow, then canary, then 100%.

**Step 5: re-measure a week later.** Drafts per ticket fall to 1.4, bringing cost back to about $8,800 a month. Acceptance rises to 42%. The review notes are filed with the eval run IDs, and the next review is in two weeks.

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

Notice that one fix moved three rows. Cost and acceptance were symptoms of the same cause, weak retrieval in two categories, which the traces revealed.

Notice the loop: production behaviour became eval cases, the fix was tested against the old and new cases, and it shipped through the same gates as the original launch.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Big-bang launch | Fast, simple | No evidence before full exposure, no comparison | Never for user-facing LLM features |
| Shadow mode | Real traffic, zero user risk | Pays for drafts no one sees | Before any user sees output |
| Staged rollout with flags | Bounded blast radius, fast rollback | Slower to full launch | Default for every launch |
| Holdout group | Honest impact measurement | Some users wait for the feature | You need to prove impact |
| Check before display | Users never see unchecked output | Loses streaming feel | Policy or safety claims in output |
| Stream then check | Feels faster | Users may see output that is later withdrawn | Low-risk, conversational output |

Failure modes to plan for:

- **Silent quality drift.** A model update, a retrieval index change or a shift in ticket mix lowers quality slowly. Daily sampled grading catches it; a launch-day eval does not.
- **Cost creep.** Regenerations, longer threads and retries push cost up without any code change. Alert on cost per feature and per user action, not just the monthly bill.
- **Automation bias.** Agents start sending drafts unread. Watch the share sent with zero edits, and spot-check those.
- **Feedback loops.** If agents' edited replies become training or eval data, errors they accepted become "correct". Review samples before adding them.

## Common mistakes

- **Launching without written targets:** any result can then be called a success. Write quality, safety, latency, cost and impact targets with numbers before building.
- **No holdout group:** changes in volume or ticket mix get credited to the feature. Keep a random holdout until impact is measured.
- **Gating only on offline evals:** real traffic differs from your eval set. Use shadow and canary stages, and sample-grade production output.
- **No tested kill switch:** a rollback that needs a deploy takes hours. Use a feature flag and flip it in staging before launch.
- **Shipping several changes at once:** you cannot tell which one moved the metric. Change one thing per stage.
- **Treating launch as the end:** quality, cost and traffic drift after launch. Put a recurring review on the calendar and turn failures into eval cases.

## In an interview

This comes up as "Design an LLM feature for X and tell me how you would launch it", often as the last part of a system design round.

A strong answer covers: the problem, users and non-goals; targets with numbers for quality, safety, latency, cost and impact; token and cost estimates; an architecture with retrieval, a gateway, output checks and feedback logging; offline eval and red-team sets with regression gates; a staged rollout with shadow, canary, a holdout and a kill switch; and a post-launch review loop that turns failures into eval cases.

Likely follow-ups:

- **"How do you know the feature helped?"** Compare against a randomly assigned holdout group on the impact metric, over a long enough period to cover weekly cycles.
- **"A new model version is cheaper. How do you switch?"** Run both eval sets, then shadow, then canary with the same gates. Change only the model in that release.
- **"What would make you roll back?"** Any critical failure, or a gate breach that does not recover within an agreed window. The decision is pre-agreed, not debated.

## Practice

1. A feature makes 50,000 calls a day with 3,000 input and 400 output tokens each. At hypothetical prices of $2 per million input and $8 per million output tokens, what is the monthly cost over 30 days? What happens if retries and regenerations add 40% more calls?

> [!TIP]
> **Answer:** Per call: 3,000 × $2 / 1M + 400 × $8 / 1M = $0.006 + $0.0032 = $0.0092. Daily: 50,000 × $0.0092 = $460. Monthly: $13,800. With 40% more calls: $19,320.

2. Your canary meets every gate, but agents in it send 70% of drafts with zero edits, against 15% in dogfood. Is this good news? What would you do?

> [!TIP]
> **Answer:** Not necessarily. It may be automation bias: agents sending drafts unread. Spot-check a sample of zero-edit sends against the rubric, and compare customer satisfaction and reopen rates for those tickets with the holdout before ramping.

3. Write three launch gates for a meeting summariser, each with a metric, a threshold and how it is measured.

> [!TIP]
> **Answer:** For example: (1) at least 90% of summaries pass a rubric for correct action items, on a 300-meeting eval set graded by a calibrated LLM grader; (2) 0 summaries assign an action item to someone not in the meeting, on a 50-case red-team set; (3) p95 summary latency under 20 s for a one-hour meeting, measured from traces in shadow mode.

## Recap

- Write a design with problem, users, non-goals, and numeric targets for quality, safety, latency, cost and impact.
- Estimate tokens and cost per action, including regenerations and retries.
- Build on the pieces from this course: retrieval, a gateway, output checks, tracing and feedback logging.
- Gate every stage on written criteria, ideally as code, and keep a tested kill switch.
- Roll out through offline evals, shadow, dogfood, canary and ramp, with a holdout to measure impact.
- Use the launch checklist: every row needs evidence, not a promise.
- After launch, review regularly, turn production failures into eval cases, and ship fixes through the same gates.

## Further reading

- [Google SRE workbook: Canarying Releases](https://sre.google/workbook/canarying-releases/): how to run a canary, choose metrics and decide when to roll back.
- [NIST AI Risk Management Framework](https://www.nist.gov/itl/ai-risk-management-framework): a structured way to map, measure and manage risks of an AI feature.
- [OWASP Top 10 for LLM Applications](https://owasp.org/projects/top-10-for-large-language-model-applications): the security risks to cover in a design review.
- [Hidden Technical Debt in Machine Learning Systems (Sculley et al.)](https://papers.nips.cc/paper/2015/hash/86df7dcfd896fcaf2674f757a2463eba-Abstract.html): why ML features keep costing after launch, and what to plan for.
