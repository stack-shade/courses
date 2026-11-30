---
title: "Incident response and troubleshooting"
slug: "29-incident-response-and-troubleshooting"
number: 29
module: "production"
summary: "When production breaks, stop the bleeding first, debug with a repeatable method instead of guesses, run the response with clear roles, and learn from it with a blameless postmortem."
objectives:
  - "Troubleshoot a live system with a repeatable, hypothesis-driven method"
  - "Run an incident with clear roles, led by an incident commander"
  - "Write a blameless postmortem with useful action items"
prerequisites: ["28-monitoring-logging-and-alerting", "09-memory-cpu-and-performance"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Google SRE book: Managing Incidents"
    url: "https://sre.google/sre-book/managing-incidents/"
  - title: "Google SRE book: Postmortem Culture: Learning from Failure"
    url: "https://sre.google/sre-book/postmortem-culture/"
  - title: "Google SRE book: Effective Troubleshooting"
    url: "https://sre.google/sre-book/effective-troubleshooting/"
  - title: "Google SRE workbook: Incident Response"
    url: "https://sre.google/workbook/incident-response/"
  - title: "Brendan Gregg: The USE Method"
    url: "https://www.brendangregg.com/usemethod.html"
  - title: "Kubernetes docs: Debug Running Pods"
    url: "https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/"
---

## Why this matters

At 14:10 on a weekday, checkout starts failing for about 1 request in 8. The alert from lesson 28 pages the on-call engineer. Within ten minutes, six people have joined a chat channel. Two of them restart pods. One scales the database up. One starts reading code. Nobody tells the support team, who are now answering angry customers with "we are not aware of any issue". The sales director messages four different engineers asking for an ETA.

At 14:40 someone notices that a release went out at 14:05. They roll it back and errors stop within 5 minutes. The outage lasted 35 minutes. It could have lasted 15: the rollback was possible from the start, and nobody decided to try it, because nobody was in charge.

Afterwards, a manager asks who shipped the bad release. The engineer who did stays quiet in the next review, and the next time something odd happens on a deploy, nobody mentions it.

Incidents are a skill, not luck. This lesson gives you three tools: a **method** for finding what is wrong, a **structure** for who does what, and a **review** that makes the system better instead of making people hide mistakes.

## Mental model

Think of an emergency room. The first job is to stabilise the patient, not to find out how the injury happened. One doctor leads and gives instructions; others do specific tasks; someone talks to the family. The investigation, if any, comes later, and its point is to prevent the next one.

An incident has the same phases:

```mermaid
flowchart LR
    D[Detect] --> T["Triage and declare"]
    T --> M["Mitigate: stop the bleeding"]
    M --> R["Resolve: find and fix the cause"]
    R --> P["Postmortem: learn"]
    P -->|"action items"| D
```

Notice that mitigation comes before understanding. A rollback, a traffic shift or a feature flag often restores service before anyone knows the root cause. Users care that it works again, not why it broke. The investigation can continue calmly once they are no longer hurting.

Two numbers describe how well this loop runs: **time to detect** (from the start of user impact to the first alert or report) and **time to mitigate** (from detection until users are no longer hurt). Monitoring shrinks the first; method and roles shrink the second.

## A troubleshooting method

The Google SRE book describes troubleshooting as the scientific method applied to a system: observe, form a hypothesis, test it, repeat. The difference between a fast responder and a slow one is rarely knowledge of the code. It is discipline about this loop.

```mermaid
flowchart TD
    O["Observe: what is the symptom, exactly?"] --> C["What changed recently?"]
    C --> H["Hypothesis: one specific cause"]
    H --> X["Test: a check that could prove it wrong"]
    X -->|"confirmed"| F["Mitigate or fix"]
    X -->|"ruled out"| H
    F --> V["Verify the symptom is gone"]
```

Notice the arrow back from "ruled out". A test that disproves a hypothesis is progress, because it narrows the search. Changing three things at once and seeing the problem vanish teaches you nothing.

### Step 1: describe the symptom precisely

"The site is broken" is not a symptom. "Checkout POST requests return 502 for about 12% of calls since 14:11; GET requests are fine; all regions" is. Use your RED dashboard: which service, which endpoint, which error code, since when, what share. Precise symptoms rule out whole areas at once.

### Step 2: ask what changed

Most production incidents follow a change: a deploy, a config push, a feature flag, a certificate expiry, a traffic spike, a dependency's release. Check, in this order:

1. Your deploy history: `kubectl rollout history deployment/checkout` and your CD tool.
2. Config and flag changes in the same window.
3. Traffic shape: did volume or the mix of requests change?
4. Dependencies: did a database, cache or external provider change or degrade?

If a change lines up with the start time, undoing it is usually the fastest mitigation, even before you prove it is the cause.

### Step 3: narrow down with RED, then USE

Follow the errors. RED per service tells you which hop is failing or slow. A trace from lesson 28 shows where the time goes in one request. Once you have the service, USE on its resources tells you whether something is exhausted: CPU saturated, memory at the limit, a connection pool full, a disk queue growing.

On a single Linux host, a quick first pass with standard tools covers most of USE in about a minute:

| Command | What to look for |
|---|---|
| `uptime` | Load averages rising or falling compared with the CPU count |
| `dmesg -T \| tail` | OOM kills, disk errors, dropped packets |
| `vmstat 1` | `r` above CPU count (CPU saturation), `si`/`so` non-zero (swapping), high `wa` |
| `mpstat -P ALL 1` | One CPU at 100% while others idle: a single-threaded bottleneck |
| `iostat -xz 1` | High `%util` and `await` on a disk |
| `free -m` | Little `available` memory |
| `ss -s` and `ss -tan state time-wait \| wc -l` | Connection counts and state build-up |

In Kubernetes, the equivalent first pass is:

| Symptom | First check |
|---|---|
| Pods restarting | `kubectl describe pod` for `OOMKilled` or liveness failures; `kubectl logs --previous` |
| Pods `Pending` | `describe` for `FailedScheduling`: not enough CPU or memory requested room |
| Service returns 503 or connection refused | Endpoints empty? Readiness failing? |
| Latency up, no errors | CPU throttling, saturation of a pool, a slow dependency in traces |
| Everything fine but users report errors | The path outside the cluster: DNS, load balancer, certificates, CDN |

### Step 4: test, then act

Pick the most likely hypothesis and the cheapest test that could prove it wrong. "Is the new version the problem?" can be tested by checking whether errors come only from pods with the new image. If you mitigate by undoing a change, watch the symptom metric for long enough to be sure: at least a few minutes, and longer than any `for` clause in the alert.

> [!WARNING]
> Write down what you do, with the time, as you do it. "14:24 rolled back checkout to v3.7" in the incident channel takes five seconds and saves an hour of reconstruction later. It also stops two people from undoing each other's changes.

## Running an incident

Debugging is one job. Coordinating people, talking to customers and making decisions are other jobs. When one person tries to do them all, the debugging suffers and nobody else knows what is happening. The SRE book's incident management model separates the jobs into roles.

```mermaid
flowchart TD
    IC["Incident commander: decides, delegates, tracks"] --> OL["Operations lead: changes the system"]
    IC --> CL["Communications lead: updates people"]
    IC --> PL["Planning lead: handoffs, tickets, notes"]
    OL --> R1[Responder]
    OL --> R2[Responder]
```

Notice that only the operations team touches production. Everyone else who joins either gets a task from the incident commander or stays out of the way.

- **Incident commander (IC).** Owns the incident. Sets priorities, assigns roles, decides on risky actions ("yes, roll back"), and keeps a picture of the whole state. The IC does **not** debug. In a small incident, the on-call engineer starts as IC and hands off the hands-on work, or hands off command, as soon as a second person arrives.
- **Operations lead.** Leads the people making changes to production. Only this group runs commands that change things.
- **Communications lead.** Posts regular updates to stakeholders, support and the status page, and fields questions so that engineers are not interrupted. A predictable rhythm, such as every 30 minutes even if nothing changed, stops people from asking.
- **Planning lead.** Handles longer incidents: records decisions and follow-up tickets, arranges handoffs when people get tired.

In a 3-person team, one person may hold several roles. What matters is that everyone knows who the IC is.

### Declaring and sizing an incident

Declare early. It is cheaper to close an incident that turned out to be small than to discover 40 minutes in that nobody was coordinating a big one. Many teams use severity levels to decide who to involve. The definitions below are illustrative; each organisation writes its own.

| Severity | Example definition | Response |
|---|---|---|
| SEV1 | Core function down or data at risk for many users | Page IC and operations lead now; updates every 30 min; executive notice |
| SEV2 | Major feature degraded, or a small group fully blocked | On-call is IC; updates every hour |
| SEV3 | Minor impact or workaround exists | Handle in working hours; ticket |

Here is how the roles communicate during the first 20 minutes of the checkout incident, run properly:

```anim
{
  "type": "sequence",
  "title": "The first 20 minutes, with roles",
  "participants": ["On-call (IC)", "Ops lead", "Comms lead", "Support and execs"],
  "messages": [
    { "from": "On-call (IC)", "to": "On-call (IC)", "label": "14:13 page: declare SEV2", "caption": "The on-call engineer acks the page, declares SEV2 and becomes IC." },
    { "from": "On-call (IC)", "to": "Ops lead", "label": "you own the fix", "caption": "The IC hands hands-on debugging to an operations lead." },
    { "from": "On-call (IC)", "to": "Comms lead", "label": "you own updates", "caption": "A second engineer takes communications." },
    { "from": "Comms lead", "to": "Support and execs", "label": "14:18 investigating, next 14:45", "caption": "Support and leadership get one update with a time for the next." },
    { "from": "Ops lead", "to": "On-call (IC)", "label": "OOMKilled since v3.8 deploy", "caption": "The ops lead reports the symptom lines up with the 14:05 release." },
    { "from": "On-call (IC)", "to": "Ops lead", "label": "approved: roll back", "caption": "The IC decides: mitigate now, find root cause later." },
    { "from": "Ops lead", "to": "On-call (IC)", "label": "14:29 errors back to normal", "caption": "Five minutes after the rollback, the error ratio is normal again." },
    { "from": "Comms lead", "to": "Support and execs", "label": "mitigated, monitoring", "caption": "Stakeholders hear it is fixed without asking anyone." }
  ]
}
```

Notice that the support team and executives hear from exactly one person, on a schedule, and that nobody debugging is interrupted.

## Blameless postmortems

A **postmortem** is a written record of an incident: what happened, the impact, how it was fixed, and what will change so it does not happen again or hurts less next time.

### When to write one

The SRE book suggests triggers such as: user-visible downtime or degradation beyond a threshold, any data loss, an on-call engineer having to intervene (a rollback, rerouting traffic), resolution taking longer than a threshold, or a monitoring failure where a human found the problem before the alerts did. Agree on your triggers in advance, so writing one is routine and not an accusation.

### Blameless means about the system

**Blameless** means the review assumes everyone acted reasonably with the information and tools they had, and asks why the system let a reasonable action cause harm. "Engineer X deployed a bad build" leads to "engineer X should be more careful", which changes nothing. "A release that used 30% more memory passed every check and reached all pods in 4 minutes" leads to fixes: a memory test in CI, a canary step, an alert on memory approaching the limit.

People who fear blame hide information, and a postmortem with missing information produces the wrong fixes. Blameless does not mean nobody is accountable; it means accountability is for improving the system.

### What goes in it

1. **Summary**: two or three sentences.
2. **Impact**: who was affected, for how long, how much. Numbers: requests failed, users affected, revenue or SLO budget spent.
3. **Timeline**: times in one time zone, from the triggering change to resolution, taken from the incident channel.
4. **Root cause and trigger**: the trigger is the change that set it off; contributing causes are the conditions that let it cause harm. There are usually several.
5. **What went well, what went badly, where we got lucky.** Luck is a hidden risk worth naming.
6. **Action items**: each with an owner, a priority and a ticket. Prefer items that prevent or detect a whole class of failure over items that patch only this case.

Then share it widely and review it in a meeting. A postmortem nobody reads changes nothing.

## Worked example

Here is the checkout incident from the opening, run with the method and roles above. Assumptions (illustrative): 50 checkout requests per second, 20 pods, memory limit 512 MiB per pod.

**14:05** Release v3.8 starts rolling out. It loads the full product catalogue into memory at start-up to speed up lookups.

**14:09** Rollout completes. All new pods passed readiness, because the catalogue fit at start-up with 470 MiB used.

**14:11** Under real traffic, per-request buffers push pods past 512 MiB. Pods are OOM-killed one after another and restart. At any moment about 2 or 3 of 20 pods are restarting, and requests in flight on a killed pod fail.

**14:13** The fast burn-rate alert pages: 12% errors is a burn rate of 120 against a 99.9% SLO, far above 14.4 on both the 5-minute and the 1-hour window. Time to detect: 2 minutes.

**14:16** The on-call engineer declares SEV2, takes IC, and pulls in an operations lead and a communications lead.

**14:18 to 14:21** The ops lead follows the method. Symptom: checkout 5xx at 12%, all endpoints, since 14:11. What changed: a deploy at 14:05. Narrow down:

```anim
{
  "type": "terminal",
  "title": "Triage of the checkout pods (output simplified)",
  "frames": [
    { "lines": ["$ kubectl get pods -l app=checkout", "NAME                        READY   STATUS      RESTARTS     AGE", "checkout-6b8d5f7c9-2xkqp    1/1     Running     3 (40s ago)  9m", "checkout-6b8d5f7c9-8hz5w    0/1     OOMKilled   3 (2s ago)   9m", "checkout-6b8d5f7c9-lm4tq    1/1     Running     2 (95s ago)  8m"], "caption": "Restarts are climbing on the new pods, and one shows OOMKilled." },
    { "lines": ["$ kubectl describe pod checkout-6b8d5f7c9-8hz5w | grep -A3 'Last State'", "    Last State:     Terminated", "      Reason:       OOMKilled", "      Exit Code:    137"], "caption": "Exit code 137 with reason OOMKilled: the container hit its memory limit." },
    { "lines": ["$ kubectl rollout history deployment/checkout", "REVISION  CHANGE-CAUSE", "41        v3.7", "42        v3.8"], "caption": "Revision 42, v3.8, is the release that went out at 14:05." },
    { "lines": ["$ kubectl rollout undo deployment/checkout", "deployment.apps/checkout rolled back"], "caption": "With the IC's approval, the ops lead rolls back to v3.7 at 14:24." },
    { "lines": ["$ kubectl rollout status deployment/checkout", "deployment \"checkout\" successfully rolled out"], "caption": "The old version is back on all pods; now watch the error ratio." }
  ]
}
```

Notice that the ops lead did not need to know *why* v3.8 used more memory. Hypothesis "v3.8 is the cause" was tested by the timing and the OOM reason, and the cheapest mitigation was the rollback.

**14:24** Rollback starts. **14:29** The error ratio is back to its normal 0.3%. Time to mitigate: 16 minutes from the page.

**14:45** After 15 minutes of normal metrics, the IC declares the incident mitigated. Root-cause work moves to normal hours.

**Impact.** 18 minutes of elevated errors (14:11 to 14:29) at about 10% on average: 50 × 1,080 s × 0.10 ≈ 5,400 failed requests. Against a 99.9% monthly budget of about 50 × 2,592,000 s × 0.001 ≈ 130,000 failed requests, this used roughly 4% of the month's budget.

**Postmortem action items** (each with an owner and ticket):

- Add a load test in CI that reports peak memory per pod and fails if it exceeds 80% of the limit. (Prevents the class.)
- Add a canary step: 1 pod for 10 minutes under real traffic before the rest. (Limits blast radius.)
- Alert, as a ticket, when any pod's memory working set exceeds 90% of its limit. (Earlier detection.)
- Document in the runbook: "if errors start within 30 minutes of a deploy, roll back first". (Faster mitigation.)

None of them is "be more careful".

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Roll back first, debug later | Fastest mitigation; low risk if the old version is known-good | Loses some evidence; does not work if the change is not reversible (for example a data migration) | Errors start soon after a change |
| Debug in place | Keeps the evidence; finds the cause | Users hurt for longer | No recent change, or rollback is impossible |
| Formal roles from the first minute | Clear decisions, no duplicated work | Overhead for tiny incidents | Anything above minor impact, or more than two responders |
| On-call fixes alone | No coordination cost | Comms and decisions stall; single point of failure | Truly minor issues |
| Detailed postmortem for every incident | Maximum learning | Time; review fatigue | Incidents that meet agreed triggers |

Failure modes in incident response:

- **Too many cooks.** Several people change production at once, undoing each other or confusing the evidence. Only the operations lead's group makes changes.
- **Hero mode.** One expert fixes everything, every time, burns out, and nobody else learns. Rotate on-call and pair on incidents.
- **Silent incident.** Engineers work hard, but support and customers hear nothing. A communications lead with a fixed update rhythm fixes this.
- **Endless incident.** Nobody declares the end, so people stay on high alert. The IC declares mitigated and resolved explicitly.
- **Action items that never close.** The same failure repeats a quarter later. Track postmortem items like other work, with owners and dates.

## Common mistakes

- **Debugging before mitigating:** users stay hurt while you hunt for the root cause. Roll back or shift traffic first when a recent change lines up.
- **Changing several things at once:** if the problem goes away, you do not know which change fixed it. Change one thing, observe, then decide.
- **The incident commander debugging:** nobody is watching the whole picture or deciding. The IC delegates and coordinates.
- **No written timeline during the incident:** the postmortem becomes guesswork and people repeat actions. Note each action with its time in the channel.
- **Blaming a person in the postmortem:** people hide information next time, and the system flaw stays. Ask why the system allowed a reasonable action to cause harm.
- **Action items like "be more careful":** nothing changes. Write items that add a check, a guardrail or an alert.

## In an interview

Prompts include "Walk me through how you would debug a sudden latency increase", "Tell me about an incident you handled", or "What makes a good postmortem?"

A strong answer covers: mitigate first; describe the symptom precisely; check what changed; narrow down with RED and traces, then USE on the resource; form one hypothesis at a time and test it; keep a timeline; separate incident commander, operations and communications; communicate on a schedule; blameless postmortems with owned, systemic action items.

Likely follow-ups:

- **"Rollback did not help. What next?"** The change was not the cause, or not the only one. Return to the symptom, check other changes and dependencies, and consider other mitigations: shift traffic to a healthy region, shed load, disable a feature with a flag.
- **"How do you know when to declare an incident?"** Use agreed severity criteria and declare early; downgrading is cheap.
- **"How do you make postmortems blameless in practice?"** Agree on triggers in advance so writing one is routine, describe actions without names in the analysis, focus action items on systems, and have leaders model it.

## Practice

1. Errors rise at 09:40. A config change went out at 09:35, a dependency team released at 09:20, and traffic is 30% above normal. What do you do first, and why?

> [!TIP]
> **Answer:** Revert the 09:35 config change first: it is the closest in time to the start, it is yours, and a revert is cheap and low-risk. Watch the error ratio for several minutes. If it does not recover, move on to the dependency release and the traffic level. Note each action with its time.

2. In a 4-person team, the on-call engineer is paged for a SEV1. Who should do what in the first 10 minutes?

> [!TIP]
> **Answer:** The on-call engineer declares SEV1 and becomes IC. One engineer becomes operations lead and starts debugging, with one more helping them. The fourth becomes communications lead and posts the first update with the time of the next. The IC can hand command to someone else later if they are the best debugger.

3. Rewrite this action item: "Engineers must double-check memory settings before deploying."

> [!TIP]
> **Answer:** Make it a system change with an owner: "Add a CI load test that fails if peak pod memory exceeds 80% of the limit (owner: platform team, due in 2 weeks)" and "Alert as a ticket when a pod's working set exceeds 90% of its limit."

## Recap

- Mitigate first, understand second: rollback, traffic shift or a feature flag beats a root cause hunt while users suffer.
- Troubleshoot with a loop: precise symptom, what changed, one hypothesis, a test that could disprove it.
- Narrow down with RED and traces, then USE on the resource; keep a timestamped log of actions.
- Separate roles: an incident commander who decides and does not debug, an operations lead, a communications lead.
- Declare early, communicate on a schedule, and declare the end explicitly.
- Blameless postmortems ask why the system allowed harm, and produce owned action items that fix whole classes of failure.

## Further reading

- [Google SRE book: Managing Incidents](https://sre.google/sre-book/managing-incidents/): incident roles, the incident commander and a worked example of a managed incident.
- [Google SRE book: Postmortem Culture](https://sre.google/sre-book/postmortem-culture/): triggers, blameless culture and how to make postmortems useful.
- [Google SRE book: Effective Troubleshooting](https://sre.google/sre-book/effective-troubleshooting/): the hypothesis-driven method and common traps.
- [Google SRE workbook: Incident Response](https://sre.google/workbook/incident-response/): case studies of incident management in practice.
- [Brendan Gregg: The USE Method](https://www.brendangregg.com/usemethod.html): a checklist for finding resource bottlenecks fast.
- [Kubernetes docs: Debug Running Pods](https://kubernetes.io/docs/tasks/debug/debug-application/debug-running-pod/): describe, logs, events and ephemeral debug containers.
