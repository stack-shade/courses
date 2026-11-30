---
title: "Incident response and troubleshooting"
subtitle: "Module 6: Operating in production"
---

<!-- layout: title -->
# Incident response and troubleshooting
Stop the bleeding, find the cause, learn without blame.

???
When production breaks, skill matters more than luck. This lesson gives you a debugging method, a structure for who does what during an incident, and a way to learn from it afterwards.

---

<!-- layout: numbers -->
# A 35-minute outage that could have been 15
- **6** people in the channel, nobody in charge
- **0** updates to support while customers complained
- **14:05** release, rolled back only at **14:40**

???
Everyone worked hard and the outage still ran long. People restarted pods and scaled databases while the obvious fix, rolling back a release that lined up with the start, waited for someone to decide. Nobody was coordinating, and nobody told support.

---

<!-- layout: diagram -->
# The incident loop
```mermaid
flowchart LR
    D[Detect] --> T[Declare]
    T --> M[Mitigate]
    M --> R[Resolve]
    R --> P[Postmortem]
    P --> D
```
Mitigate before you understand.

???
Like an emergency room, you stabilise first and investigate later. A rollback or traffic shift often restores service before anyone knows the root cause. The postmortem feeds improvements back into detection and prevention.

---

<!-- layout: section -->
# Troubleshooting
The scientific method, under pressure.

???
The best responders are not the ones who know the most code. They are the ones who follow a disciplined loop and do not change three things at once.

---

<!-- layout: bullets -->
# A repeatable method
- **Symptom**: which endpoint, which error, since when, what share
- **What changed**: deploys, config, flags, traffic, dependencies
- **One hypothesis** at a time
- **A test** that could prove it wrong
- Write every action with its **time**

???
A precise symptom rules out whole areas at once. Most incidents follow a change, so check deploy and config history early. A test that disproves a hypothesis is progress, and a timestamped log stops people undoing each other's work.

---

<!-- layout: diagram -->
# Narrow down, then go deep
```mermaid
flowchart TD
    A["RED per service: which hop?"] --> B["Trace: where is the time?"]
    B --> C["USE on that resource"]
    C --> D["Logs for the detail"]
```
From the user's symptom down to the exhausted resource.

???
Start with RED to find the failing or slow service. Use a trace to see where time goes in one request. Then use USE on that service's resources, and finally logs for the specific errors.

---

<!-- layout: code -->
# A first minute on a Linux host
```bash
uptime              # load vs CPU count
dmesg -T | tail     # OOM kills, disk and network errors
vmstat 1            # r > CPUs, swapping, iowait
mpstat -P ALL 1     # one hot CPU?
iostat -xz 1        # disk %util and await
free -m             # available memory
ss -s               # socket summary
```

???
These standard tools cover most of the USE method on one machine in about a minute. You are looking for saturation and errors: a long run queue, swapping, a busy disk, OOM kills in the kernel log. In Kubernetes, describe, logs with previous and events play the same role.

---

<!-- layout: anim -->
# Triage of the checkout pods

```anim
{
  "type": "terminal",
  "title": "Checkout triage (output simplified)",
  "frames": [
    { "lines": ["$ kubectl get pods -l app=checkout", "NAME                        READY   STATUS      RESTARTS", "checkout-6b8d5f7c9-2xkqp    1/1     Running     3 (40s ago)", "checkout-6b8d5f7c9-8hz5w    0/1     OOMKilled   3 (2s ago)"], "caption": "Restarts climb and one pod shows OOMKilled." },
    { "lines": ["$ kubectl describe pod checkout-6b8d5f7c9-8hz5w | grep -A3 'Last State'", "    Last State:     Terminated", "      Reason:       OOMKilled", "      Exit Code:    137"], "caption": "Exit 137: the memory limit was hit." },
    { "lines": ["$ kubectl rollout history deployment/checkout", "REVISION  CHANGE-CAUSE", "41        v3.7", "42        v3.8"], "caption": "v3.8 shipped at 14:05, just before errors began." },
    { "lines": ["$ kubectl rollout undo deployment/checkout", "deployment.apps/checkout rolled back"], "caption": "The IC approves; the ops lead rolls back." }
  ]
}
```

Timing plus OOM reason was enough to act.

???
The pods are restarting and one is marked OOMKilled. Describe confirms exit code one three seven, the memory limit. The rollout history shows a release just before the errors started, so with the incident commander's approval the ops lead rolls back without yet knowing why the new version uses more memory.

---

<!-- layout: section -->
# Running an incident
Separate the jobs so each gets done.

???
Debugging, deciding, and communicating are different jobs. When one person does all three, all three suffer.

---

<!-- layout: diagram -->
# Incident roles
```mermaid
flowchart TD
    IC["Incident commander"] --> OL["Operations lead"]
    IC --> CL["Communications lead"]
    IC --> PL["Planning lead"]
    OL --> R[Responders]
```
Only the operations group changes production.

???
The incident commander owns the incident, sets priorities and makes decisions, but does not debug. The operations lead's group is the only one that changes production. The communications lead keeps stakeholders updated so engineers are not interrupted, and a planning lead handles notes and handoffs in long incidents.

---

<!-- layout: anim -->
# The first 20 minutes, with roles

```anim
{
  "type": "sequence",
  "title": "Roles in action",
  "participants": ["IC", "Ops lead", "Comms lead", "Stakeholders"],
  "messages": [
    { "from": "IC", "to": "IC", "label": "14:13 declare SEV2", "caption": "On-call acks the page and becomes IC." },
    { "from": "IC", "to": "Ops lead", "label": "you own the fix", "caption": "Hands-on work goes to the ops lead." },
    { "from": "IC", "to": "Comms lead", "label": "you own updates", "caption": "Someone else owns communication." },
    { "from": "Comms lead", "to": "Stakeholders", "label": "investigating, next 14:45", "caption": "One update, with the time of the next." },
    { "from": "Ops lead", "to": "IC", "label": "OOMKilled since v3.8", "caption": "The symptom lines up with the release." },
    { "from": "IC", "to": "Ops lead", "label": "approved: roll back", "caption": "The IC decides to mitigate now." },
    { "from": "Comms lead", "to": "Stakeholders", "label": "mitigated, monitoring", "caption": "Stakeholders hear without asking." }
  ]
}
```

Nobody debugging is interrupted.

???
The on-call engineer declares a severity two and becomes incident commander. Debugging goes to an ops lead and communication to a comms lead, who sends one update with a time for the next. When the ops lead links the errors to the release, the commander approves the rollback, and stakeholders are told it is mitigated.

---

<!-- layout: bullets -->
# Declare early, communicate on a schedule
- Severity levels decide who joins and how often to update
- Downgrading a small incident is cheap
- Updates every **30 min** for a SEV1, even if nothing changed
- The IC declares **mitigated** and **resolved** explicitly

???
Declaring an incident that turns out small costs a few minutes. Discovering forty minutes in that nobody was coordinating a big one costs far more. A fixed update rhythm stops people chasing engineers for news, and an explicit end lets everyone stand down.

---

<!-- layout: section -->
# Blameless postmortems
Ask why the system let a reasonable action cause harm.

???
After the incident, we write it up. The goal is to change the system so this whole class of failure is prevented or caught sooner.

---

<!-- layout: compare -->
# Blame versus blameless
## Blame
- "Engineer X shipped a bad build"
- Action: "be more careful"
- People hide information next time
## Blameless
- "A release using 30% more memory passed every check"
- Actions: CI memory test, canary, alert
- People share what they saw

???
Blaming a person produces no system change and teaches everyone to stay quiet. Asking why the system allowed a reasonable action to cause harm produces concrete guardrails. Blameless does not remove accountability; it points it at improving the system.

---

<!-- layout: numbers -->
# The checkout incident in numbers
- **2 min** to detect, **16 min** to mitigate
- **≈ 5,400** failed requests over 18 minutes
- **≈ 4%** of the month's 99.9% error budget

???
Fifty requests per second for eighteen minutes at about ten percent errors is about five thousand four hundred failed requests. The monthly budget at ninety-nine point nine percent is about one hundred and thirty thousand. These numbers go in the impact section of the postmortem.

---

<!-- layout: bullets -->
# What a postmortem contains
- Summary and **impact in numbers**
- Timeline from the incident channel
- Trigger and **contributing causes**
- Went well, went badly, **where we got lucky**
- Action items with **owners** and tickets

???
The timeline comes straight from the timestamped notes made during the incident. There is usually one trigger and several contributing causes. Naming where you got lucky reveals hidden risks, and every action item needs an owner or it will not happen.

---

<!-- layout: quiz -->
# Errors start 5 minutes after a deploy. What do you do first?
- Read the diff to find the bug
- Scale up the database
- Roll back the deploy, then investigate (correct)
- Restart all pods

???
The timing makes the deploy the most likely cause, and a rollback is cheap and low risk. It restores service while you investigate calmly. Restarting pods or scaling the database changes the system without testing any hypothesis.

---

<!-- layout: recap -->
# Recap
- **Mitigate first**, understand second
- Symptom, what changed, one hypothesis, a test
- **IC** decides and delegates; ops changes; comms updates
- Declare early; update on a schedule
- Blameless postmortems with **owned, systemic** action items

???
That is incident response. Our final lesson steps back to the platform underneath everything: cloud compute, storage, networking, identity and the bill.
