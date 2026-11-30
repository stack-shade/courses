---
title: "Design a multi-region chat service"
slug: "global-chat-design"
level: "advanced"
afterLesson: "26-multi-region-architecture"
summary: "Design a chat service that serves users on three continents with low latency, survives a full region outage, and keeps message order and delivery guarantees you can state precisely."
estimatedHours: 24
status: "review"
---

## Brief

A chat product has grown from one region to users across North America, Europe and Asia. Users in Asia see 250 ms or more per message round trip, and the last regional outage took chat down for everyone for an hour. Leadership wants low latency everywhere and survival of a full region loss. Some enterprise customers also require that their messages are stored only in the EU.

You will produce a design document and a small simulation or prototype that tests the riskiest decision. This project is mostly design. The prototype exists to replace one guess with a measurement.

Read first: the [chat system case study](../../case-studies/06-chat-system/index.md), [Time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md), [Consistency models and CAP](../../lessons/18-consistency-models-and-cap/index.md), [Resilience and disaster recovery](../../lessons/23-resilience-and-disaster-recovery/index.md) and [Multi-region architecture](../../lessons/26-multi-region-architecture/index.md).

## Requirements

Functional:

- One-to-one and group conversations (up to 1,000 members), message history, read receipts, typing indicators and presence.
- Users connect from any region and can travel. A conversation may include users from several regions.
- Data residency: conversations of tenants flagged "EU only" are stored only in EU regions.

Non-functional (illustrative targets; refine and justify them):

- 100 million daily active users, 20 billion messages per day at peak season.
- Message send-to-deliver p99 under 300 ms for participants in the same region, and under 600 ms across regions.
- Within one conversation, every participant sees messages in the same order.
- A sent message that the server acknowledged is never lost, even if the region that acknowledged it fails a second later. If you choose a weaker guarantee, state it as an RPO.
- Region loss: chat keeps working for users of the surviving regions, with an RTO you state.

## Milestones

1. **Requirements, estimates and scope (4 h).** Connections per region, messages per second, fan-out for groups, storage per year, cross-region bandwidth. Identify the two riskiest requirements.
2. **Single-region design (4 h).** Connection gateways, message service, storage, fan-out and presence. Make it correct in one region first, with a sequence diagram for send and deliver.
3. **Multi-region design (6 h).** Choose a placement model: a home region per conversation, per user, or active-active with conflict resolution. Explain how ordering, residency and failover work under that model. Include a failure table: what happens to in-flight messages, ordering and presence when each component or a full region fails.
4. **Test the riskiest decision (6 h).** Build a simulation or prototype of the part you trust least. Examples: ordering with a per-conversation sequencer under failover; latency of synchronous cross-region replication; presence traffic for large groups. Report numbers.
5. **Review and evolution (4 h).** Run a design review with a peer using the [design review framework](../../lessons/29-the-design-review-framework/index.md), record the questions you could not answer, and revise. Add a section on how the design changes at 10× users.

## Deliverables

- `DESIGN.md` (6–10 pages) with requirements, estimates, API (connection protocol and message envelope), data model, diagrams (at least one sequence diagram for a cross-region send and one for region failover), failure table, cost notes and evolution.
- Three to five ADRs, including the placement model and the replication mode.
- The simulation or prototype, with a README and a results table.
- Review notes: questions raised, your answers, and what changed.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Requirements and estimates | 10% | Numbers drive gateway count, fan-out cost and cross-region bandwidth | Numbers present, loosely used | Missing |
| Ordering and delivery guarantees | 20% | Guarantees stated precisely (per conversation order, RPO) and enforced by a named mechanism | Guarantees stated, mechanism vague | "Messages are ordered" with no mechanism |
| Multi-region and failover | 25% | Placement model justified; failover steps, RTO/RPO, split-brain prevention and residency all covered | Failover described but gaps in fencing or residency | Single-region design with replicas bolted on |
| Evidence from the prototype | 20% | The riskiest decision measured; the design changed or was confirmed because of it | Prototype runs, weak link to the design | No prototype |
| Trade-offs and cost | 15% | Alternatives compared in a table; cross-region traffic cost estimated | Alternatives mentioned | One option, no alternatives |
| Communication and review | 10% | Clear doc; review questions and changes recorded | Complete but hard to navigate | Review skipped |

## Stretch goals

- End-to-end encryption: what changes for search, moderation and multi-device sync.
- Very large channels (100,000 members): switch from push fan-out to pull, and measure the crossover point.
- A region evacuation runbook and a game-day plan.
- Cost model: compare two placement models by monthly compute and inter-region transfer, with assumptions stated ([Capacity and cost modeling](../../lessons/28-capacity-and-cost-modeling/index.md)).

## Hints

- Total order across all conversations is unnecessary and expensive. Order within a conversation is usually enough, and one sequencer per conversation (in the conversation's home region) gives it.
- Synchronous replication to another region adds at least one inter-region round trip to every acknowledged send. Measure or estimate that before promising both "never lost" and a tight latency target.
- Presence and typing indicators are high volume and low value. They can be lossy and region-local. Do not give them the same guarantees as messages.
- Failover needs fencing: a recovering old leader must not keep accepting writes. Use epochs or leases, as in [Lab 07](../../labs/07-raft-leader-election/README.md).
- Residency is a placement rule, and it also constrains backups, logs, caches and analytics pipelines.
