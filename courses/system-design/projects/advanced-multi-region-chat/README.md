---
title: "Advanced project: multi-region chat"
slug: advanced-multi-region-chat
order: 3
stage: C
summary: "Design a chat system that runs in several regions with ordered delivery, presence and offline sync, build a two-region prototype, inject failures and write a postmortem."
level: advanced
estimatedHours: 30
status: draft
prerequisites:
  - 15-partial-failure-timeouts-and-retries
  - 16-consistency-models
  - 17-consensus-and-coordination
  - 18-distributed-data-patterns
  - 19-slos-and-reliability-engineering
  - 20-observability
  - 21-resilience-and-disaster-recovery
  - 22-multi-region-architecture
lastReviewed: 2026-11-29
---

## Brief

A collaboration product has 20 million monthly active users in North America, Europe and India. All of its chat runs in one US region. European and Indian users see 250 to 400 ms message latency, and a regional outage last quarter took chat down for everyone for 3 hours.

Leadership wants chat to be **multi-region**: users connect to a nearby region, messages stay fast, and losing one region does not take chat down. Your job is to design it, prove the hard parts with a prototype, and break it on purpose.

The hard parts are the subject of Stage C:

- Message ordering within a conversation when members are in different regions ([Consistency models](../../lessons/16-consistency-models.md)).
- Where each conversation's authoritative log lives, and how it moves on failover ([Consensus and coordination](../../lessons/17-consensus-and-coordination.md), [Multi-region architecture](../../lessons/22-multi-region-architecture.md)).
- Exactly-once *display* despite at-least-once delivery ([Distributed data patterns](../../lessons/18-distributed-data-patterns.md)).
- Behaviour under partial failure, and SLOs that tell you when it is broken ([Partial failure, timeouts and retries](../../lessons/15-partial-failure-timeouts-and-retries.md), [SLOs and reliability engineering](../../lessons/19-slos-and-reliability-engineering.md)).

Read the [chat and presence case study](../../case-studies/06-chat-and-presence.md) only after milestone 2.

## Requirements

### Functional

- **F1** One-to-one and group conversations (up to 1,000 members). Send, edit and delete messages.
- **F2** Real-time delivery over a persistent connection (WebSocket or similar) to every online device of every member.
- **F3** Offline sync: a device that reconnects receives everything it missed, in order, using a per-conversation cursor.
- **F4** Ordering: all members see the messages of one conversation in the same order. There is no global order across conversations.
- **F5** Delivery receipts (`sent`, `delivered`, `read`) and typing indicators. Typing indicators may be lossy.
- **F6** Presence (online, away, offline) with eventual consistency, updated within 30 s.
- **F7** Message history search within a conversation (basic is fine).

### Non-functional

- **N1** Message send-to-deliver latency for members in the *same* region: p99 under 200 ms. Across regions: p99 under 500 ms.
- **N2** Availability SLO for sending messages: 99.95% per 28 days, measured per region.
- **N3** Region loss: if one region fails, users homed there reconnect to another region within 60 s. Recovery point objective (RPO) for acknowledged messages: you choose and justify a value (0 or a few seconds).
- **N4** Durability: once the sender sees "sent", the message must survive any single-region failure *or* you must state the exact window in which it might not.
- **N5** Scale for design: 20 million MAU, 5 million concurrent connections at peak, 100,000 messages/s at peak, 1 KB average message, 1 year of hot history.
- **N6** Data residency: conversations whose members are all in the EU are stored only in EU regions.
- **N7** Security: authenticated connections, per-conversation authorization on every send and read, rate limits against spam.

## Deliverables

1. **Design document** based on the [design doc template](../../templates/design-doc.md), 10 to 15 pages, with:
   - Estimates: connections per gateway node, message fan-out per second, cross-region bandwidth, storage per year and per region.
   - A region topology diagram and a sequence diagram for "user in Europe sends a message to a group with members in the US and India", each followed by a "what to notice" sentence.
   - The conversation ownership model: home region per conversation, a consensus-replicated log, or multi-leader with merge. Compare at least two and choose.
   - The ordering and dedupe scheme: sequence numbers, client message IDs, cursors.
   - The failover procedure, step by step, with what happens to in-flight messages.
   - SLOs, SLIs and burn-rate alerts, building on [Lab 10](../../labs/10-slo-and-error-budgets.md).
2. **At least three ADRs** using the [ADR template](../../templates/adr.md): conversation ownership, cross-region replication mode (synchronous or asynchronous) and its RPO, and the presence design.
3. **Two-region prototype**: two "regions" as separate processes or containers on your machine, each with a gateway, a message service and its own storage. Inject latency between them, for example 80 ms with `tc netem` or a proxy that sleeps. It must demonstrate F2, F3 and F4, and failover of one conversation's home.
4. **Correctness checker**: a script that replays the message logs that clients received and verifies per-conversation ordering, no gaps after sync and no duplicates in display.
5. **Failure-injection exercise** (see below), with the raw results.
6. **Postmortem** for the most interesting failure you found.
7. **Recorded demo** of 5 minutes or less: normal operation, a fault, and recovery.

### Failure-injection exercise

Run each scenario under steady load (for example 50 clients across both regions, 20 messages/s in total). Record what clients saw, what the checker reports, and what your metrics and alerts showed. Use the techniques from [Lab 11](../../labs/11-failure-injection-drill.md).

| # | Fault | How to inject | What you must explain |
|---|---|---|---|
| 1 | Cross-region latency rises from 80 ms to 400 ms | netem or a sleeping proxy | Which SLO burns, and whether same-region traffic is affected |
| 2 | Cross-region link drops for 60 s (partition) | Block the port or stop the proxy | What each side accepts, what it rejects, and how it reconciles after the partition heals |
| 3 | The home region of a busy conversation dies | Kill all of that region's processes | Time to fail over, messages lost or duplicated, and whether the checker passes |
| 4 | Gateway node crash with 1,000 connected clients | Kill one gateway | Reconnect storm: do clients back off with jitter? ([Lab 08](../../labs/08-retries-backoff-and-jitter.md)) |
| 5 | Slow storage in one region (adds 500 ms per write) | A wrapper that sleeps | Back-pressure, timeouts, whether the breaker opens, what users see |
| 6 | Clock skew of 5 s on one region | Offset the clock your code reads | Whether anything depends on wall-clock time for ordering (it should not) |

### Postmortem

Use a blameless format: summary, impact (with numbers), detection (which alert fired and when), timeline, root cause and contributing factors, what went well, what went wrong, where you got lucky, and action items with type (prevent, detect, mitigate) and owner. Keep it to 1 or 2 pages and attach the evidence.

## Milestones

| # | Milestone | Output | Suggested time |
|---|---|---|---|
| 1 | Scope and estimate | Requirements, non-goals, estimate table, the RPO and RTO you choose | 3 h |
| 2 | Design | Topology, ownership comparison, ordering scheme, failover procedure, ADRs | 7 h |
| 3 | Single-region slice | Gateway, message service, storage, sync with cursors, checker | 7 h |
| 4 | Second region | Cross-region forwarding and replication, injected latency, home-region routing | 6 h |
| 5 | Failure injection | All six scenarios run, results recorded, at least one fix applied and re-run | 5 h |
| 6 | Write-up | Postmortem, SLO and alert section, demo recording | 2 h |

## Evaluation rubric

Score each criterion from 0 to 4 and multiply by the weight. 100 points in total. 70 or more is a pass. 85 or more is strong.

| Criterion | Weight | 0-1 (missing / weak) | 2 (adequate) | 3-4 (strong) |
|---|---|---|---|---|
| Estimates and scope | 2 | Few numbers | Connections, QPS, storage | Per-node and per-region numbers, cross-region bandwidth, cost drivers identified |
| Consistency and ordering design | 5 | "Use timestamps" | Per-conversation sequence numbers | Ownership model compared and justified; ordering, dedupe and cursors are correct under failover; checker proves it |
| Multi-region and failover | 4 | Single region or hand-waving | Failover described | Step-by-step failover, explicit RPO and RTO, in-flight message handling, residency respected |
| Prototype | 4 | Does not run | One region works | Two regions with injected latency; F2-F4 demonstrated; failover demonstrated |
| Failure-injection exercise | 4 | Fewer than 3 scenarios | All scenarios run | All scenarios with evidence; at least one weakness found, fixed and re-tested |
| SLOs and observability | 3 | No SLOs | SLOs stated | SLIs measured in the prototype, burn-rate alerts defined, and they would have caught the faults |
| Postmortem | 2 | Missing or blames people | Complete template | Clear timeline with evidence, real root cause, actionable items with types |
| Communication | 1 | Hard to follow | Clear | Diagrams with "what to notice" sentences, tight ADRs, a demo that shows the failure and recovery |

Total = sum of (score × weight). The maximum is `4 × 25 = 100`.

## Stretch goals

- Replace the home-region log with a three-region consensus group (Raft) for a few very important conversations. Measure the write latency cost.
- Add end-to-end encryption for one-to-one chats and explain what it does to search, moderation and multi-device sync.
- Implement presence with a gossip protocol or a per-region pub/sub with cross-region summaries, and measure its bandwidth.
- Load-test the gateway to find connections per node and memory per connection on your machine, then redo the fleet estimate.
- Add a region drain: move all users and conversation homes out of one region with zero message loss, for planned maintenance.

## Hints

- Give each conversation a single *home* region that assigns sequence numbers. That gives a total order per conversation without global coordination. Users in other regions pay one cross-region round trip to send, but can read locally.
- Clients generate a `clientMessageId` (for example a UUID) for every send. The home region dedupes on `(conversationId, clientMessageId)`. Retries after a timeout then become safe.
- Sync is "give me everything in conversation C after sequence S". If sequence numbers have no gaps, a client can detect missing messages by itself.
- Asynchronous cross-region replication means a failover can lose the last few acknowledged messages (RPO > 0). Synchronous replication to a second region adds one cross-region round trip to every send. Choose per conversation tier and write it in an ADR.
- To move a conversation's home safely, you need a fencing token or epoch number, so that the old home cannot keep assigning sequence numbers after it has been replaced.
- Presence is high volume and low value. Never put it on the same path or storage as messages.
- Do not use wall-clock timestamps for ordering. Display them, but order by sequence number.
