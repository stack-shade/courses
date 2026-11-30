---
title: "Design and prototype a notification platform"
slug: "notification-platform"
level: "intermediate"
afterLesson: "20-distributed-transactions-and-event-pipelines"
summary: "Design a multi-channel notification platform and prototype its core pipeline: durable intake, per-user preferences, retries with backoff, deduplication and rate limits."
estimatedHours: 20
status: "review"
---

## Brief

Several product teams want to send notifications: order updates, security alerts, chat mentions and marketing digests. Today each team calls email and push providers directly, so users get duplicates, quiet hours are ignored, and when a provider has an outage, messages are silently lost.

Your job is to design one shared notification platform and prototype the part that is hardest to get right: the pipeline from "a team asks to notify a user" to "the provider accepted the message exactly once from the user's point of view". You will design for production scale on paper and build a working prototype on one machine.

Read first: the [notification system case study](../../case-studies/04-notification-system/index.md), [Asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md), [Partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md) and [Distributed transactions and event pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md).

## Requirements

Functional:

- A producer API accepts a notification request: recipient, template, variables, priority (`critical`, `normal`, `bulk`), and an idempotency key.
- Per-user preferences: which channels (email, push, SMS, in-app) are enabled per category, and quiet hours in the user's time zone. Security alerts (`critical`) bypass quiet hours.
- Delivery to at least two channels through provider adapters. In the prototype, the providers are fake services you write, with configurable latency, error rate and outages.
- Status tracking: a producer can query the state of a notification (accepted, scheduled, sent, failed, suppressed) and why.

Non-functional (design targets; state your own assumptions):

- Illustrative scale for the paper design: 50 million notifications per day on average, with 10× bursts during campaigns.
- `critical` notifications reach the provider within 10 s at p99, even during a `bulk` campaign.
- No accepted notification is lost. A user does not receive the same notification twice from a retry or a redelivery.
- One failing provider must not block other channels or other providers.
- Per-user and per-provider rate limits.

## Milestones

1. **Design (5 h).** Requirements, estimates (QPS, queue depth during a burst, storage for status records), API, data model, and a high-level diagram. Decide where the durable boundary is: what must be written before you return `202 Accepted`?
2. **Intake and pipeline (5 h).** Build the producer API and a durable queue or log (Kafka, RabbitMQ, Redis Streams, NATS JetStream, or a database table used as an outbox). Use the transactional outbox pattern if your intake writes a database row and a message.
3. **Delivery workers (5 h).** Workers apply preferences and quiet hours, render templates, call provider adapters, and record status. Implement retries with capped exponential backoff and jitter, a retry budget, a dead-letter queue, and idempotent sends keyed on the notification ID.
4. **Isolation and limits (3 h).** Separate queues or partitions by priority so bulk traffic cannot delay critical alerts. Add per-user and per-provider rate limits. Add a circuit breaker per provider.
5. **Failure drills (2 h).** Run three drills and record what happened: a provider outage for 2 minutes, a worker killed mid-send, and a burst of 10× normal traffic with bulk priority. Show critical p99 and duplicate count for each.

## Deliverables

- `DESIGN.md` (4–6 pages) covering requirements, estimates, API, data model, diagrams (including one sequence diagram of a retry), and the failure analysis.
- Two to four ADRs, for example queue technology, delivery semantics, priority isolation, and preference storage.
- The prototype with a one-command start, fake providers, and a load generator.
- `DRILLS.md`: the three failure drills, with commands, a results table (accepted, sent, duplicates, dead-lettered, critical p99) and a short explanation of each.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Requirements and estimates | 10% | Burst-aware estimates drive queue sizing and worker counts | Estimates present but not used | No numbers |
| Delivery semantics | 25% | At-least-once delivery plus idempotent sends; zero duplicates and zero loss shown in drills | Retries work; duplicates possible in rare cases and documented | Loss or duplicates under simple failures |
| Isolation and back-pressure | 20% | Priority isolation measured under a bulk burst; rate limits and circuit breakers work | Some isolation, not measured | One shared queue; bulk delays critical alerts |
| Data model and preferences | 15% | Preferences, quiet hours and status history modeled cleanly with clear access patterns | Works but awkward to query or extend | Preferences ignored or hard-coded |
| Failure drills | 20% | All three drills run, measured and explained, with a fix for anything that failed | Drills run, thin analysis | Drills missing |
| Communication | 10% | Clear diagrams and ADRs; a reviewer understands the design in 10 minutes | Complete but long | Hard to follow |

## Stretch goals

- Digesting: batch bulk notifications per user into one message per hour.
- A provider failover policy: switch SMS providers when one is degraded, without sending twice.
- Multi-tenant fairness: one noisy producer team cannot use more than its share of throughput.
- An observability dashboard with SLIs for time-to-provider and delivery success, and a burn-rate alert ([Lab 08](../../labs/08-slo-burn-rate/README.md)).

## Hints

- "Exactly once" end to end is not available from external providers. Aim for at-least-once delivery inside your system plus deduplication at the edge: record "sent notification X via provider Y" and check it before each send. Some providers accept their own idempotency keys; use them where they exist.
- Decide when a timeout means "failed" and when it means "unknown". An unknown result is the dangerous case for duplicates. Write down your rule.
- Retries without jitter synchronize. Retries without a budget amplify outages. [Lab 05](../../labs/05-retries-and-idempotency/README.md) shows both.
- Quiet hours are a scheduling problem, not a filter. Store a "not before" time and let a scheduler release the message.
- Keep status writes off the hot path where you can, but never acknowledge intake before the request is durable.
