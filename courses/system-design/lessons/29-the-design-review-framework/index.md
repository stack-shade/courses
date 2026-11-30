---
title: "The design review framework"
slug: "29-the-design-review-framework"
number: 29
module: "design-practice"
summary: "A step-by-step method for interviews and real design reviews, with timing, prompts and pitfalls."
objectives:
  - "Run a 45-minute design in clear phases"
  - "Drive the conversation with requirements and estimates"
  - "Present trade-offs and respond to pushback"
prerequisites: ["02-requirements-and-quality-attributes", "03-back-of-the-envelope-estimation", "05-api-design", "06-data-modeling-and-database-choice"]
estimatedMinutes: 40
status: "review"
sources:
  - title: "Google SRE Book: The Evolving SRE Engagement Model (Production Readiness Reviews)"
    url: "https://sre.google/sre-book/evolving-sre-engagement-model/"
  - title: "AWS Well-Architected Framework"
    url: "https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html"
  - title: "Malte Ubl: Design Docs at Google"
    url: "https://www.industrialempathy.com/posts/design-docs-at-google/"
  - title: "Google Engineering Practices: Code Review Developer Guide"
    url: "https://google.github.io/eng-practices/review/"
---

## Why this matters

Give two engineers with the same knowledge the same prompt: "Design a comment system for a news site." Forty-five minutes later, one has a clear set of requirements, numbers that justify a cache, an API, a schema, a diagram, and a deep dive on the breaking-news hot spot. The other has a beautiful diagram of a message queue, no idea how many comments arrive per second, and has just been told by the interviewer that comments need moderation, which invalidates half the board.

The difference is not knowledge. It is process. A design conversation has a fixed time budget, an ambiguous prompt, and a listener who is assessing how you think, not only what you draw. Without a method, people spend 20 minutes on the part they know best and run out of time before the part that matters.

This lesson gives you the method every case study in this course uses: seven phases with a minute budget for a 45-minute session, a bank of questions for each phase, the red flags reviewers watch for, and a way to handle pushback. The same structure works for a real design review at work, where the stakes are higher and the time is usually just as short.

## Mental model

Think of the session as a funnel. Each phase produces an artefact that narrows the space of reasonable designs for the next phase.

```mermaid
flowchart TD
  C["Clarify: scope and requirements"] --> E["Estimate: the numbers that matter"]
  E --> A["API: the contract"]
  A --> D["Data: entities and access patterns"]
  D --> H["High-level design: boxes and flows"]
  H --> DD["Deep dives: the hard parts"]
  DD --> W["Wrap-up: risks and evolution"]
```

Read it from top to bottom and notice the dependency: you cannot pick a database without access patterns, cannot know access patterns without the API, and cannot judge whether the API is too chatty without numbers. Skipping a phase does not save time; it means a later decision is made on a guess, and the guess gets challenged.

The funnel is a default, not a cage. You will loop back (a deep dive reveals that a requirement was wrong), and the interviewer may jump ahead. The method tells you where you are and what is still missing.

## The seven phases and their budgets

| Phase | Minutes | Clock | Output on the board |
|---|---|---|---|
| 1. Clarify | 5 | 0-5 | Functional requirements (3-5), non-functional targets, out of scope |
| 2. Estimate | 4 | 5-9 | Peak read and write QPS, storage per year, one or two key ratios |
| 3. API | 4 | 9-13 | 3-6 endpoints or messages with key parameters |
| 4. Data | 5 | 13-18 | Entities, keys, main access patterns, store choice |
| 5. High-level design | 10 | 18-28 | Diagram covering every functional requirement end to end |
| 6. Deep dives | 13 | 28-41 | 2-3 hard problems solved with trade-offs |
| 7. Wrap-up | 4 | 41-45 | Bottlenecks, failure modes, what changes at 10× |

The budgets add to 45. If your session is 60 minutes, scale deep dives first; that is where the signal is.

### Phase 1: Clarify (5 minutes)

Goal: turn a vague prompt into a short, agreed list. Ask about users and core actions, then about scale and quality targets. Write the answers down where both of you can see them.

Output, for example:

- Functional: post a comment, reply one level deep, list comments for an article sorted by newest or top, report a comment.
- Non-functional: 99.9% available for reads, p99 under 200 ms for loading comments, new comments visible to others within a few seconds.
- Out of scope: user accounts (assume an identity service exists), rich media.

State the out-of-scope list explicitly. It protects your time and shows judgement.

### Phase 2: Estimate (4 minutes)

Goal: only the numbers that change the design. Usually that is peak read QPS, peak write QPS, the read-to-write ratio, and storage growth. Round aggressively and say your assumptions aloud. Then say what the numbers imply: "Reads are 400 times writes, so this is a caching problem, not a write-scaling problem."

### Phase 3: API (4 minutes)

Goal: the contract between clients and the system. Name the operations, key inputs and outputs, and pagination. Mention idempotency for writes that clients may retry. Do not design every field; design what the data model and deep dives will depend on.

### Phase 4: Data (5 minutes)

Goal: entities, their keys, and the queries you must serve fast. Choose a store from the access patterns, not from habit. Name the partition key if data must be sharded, and say why it spreads load.

### Phase 5: High-level design (10 minutes)

Goal: a diagram that serves every functional requirement end to end, simply. Walk one write path and one read path through it out loud. Resist adding queues, caches and shards that the numbers do not yet require; add them in deep dives with justification.

### Phase 6: Deep dives (13 minutes)

Goal: show depth on the two or three hardest parts. Pick them yourself from the requirements and numbers ("the hard parts here are the hot article during breaking news and moderation latency"), and invite the interviewer to redirect. For each deep dive: the problem, two or three options, the trade-off, your choice, and how it fails.

### Phase 7: Wrap-up (4 minutes)

Goal: show you know the design's limits. Name the top bottleneck, the main failure mode and its mitigation, what you would monitor, and what changes at 10× load. This is also the time to revisit anything you deferred.

## The question bank

Use these as prompts. You will not ask all of them; pick the ones whose answer would change the design. Each good question maps to a component decision:

```mermaid
flowchart LR
  Q1["Is traffic spiky?"] --> D1["Queue, cache or autoscaling"]
  Q2["Is 5 s stale acceptable?"] --> D2["Async replicas and caching"]
  Q3["Can a write ever be lost?"] --> D3["Sync replication and idempotency"]
  Q4["One region or global?"] --> D4["Multi-region placement"]
```

If you cannot name the decision a question would change, skip the question.

**Clarify: users and features**

- Who are the users, and what are the 3-5 core actions?
- Which actions are reads, which are writes, and which is the most important to get right?
- Is there anything explicitly out of scope?

**Clarify: quality attributes**

- How many users daily, and how spiky is traffic? Is there a known peak event?
- Which matters more for this feature: availability or strict consistency? What happens if a user sees stale data for 5 seconds?
- Latency target for the main read and write paths?
- Durability: can we ever lose a write? Data retention and deletion rules?
- Geography: one region or global? Any data-residency rules?

**Estimate**

- What is the read-to-write ratio, and what does it imply?
- What is the largest single object, and the largest single key (hot spot)?
- How much storage after one year, and does it fit on one machine?

**API and data**

- Which writes can be retried, and how do we make them idempotent?
- What are the three most frequent queries, and does the chosen key serve each without a scan?
- What is the partition key, and could one key receive a disproportionate share of traffic?

**Deep dives and wrap-up**

- What happens when this component is slow, not down?
- What breaks first at 10× load?
- How do we deploy a change to this safely, and how do we roll it back?
- What would we monitor, and what would page someone?

## Driving, presenting trade-offs and handling pushback

### Drive the conversation

You are expected to lead. Signpost each phase transition: "I have the requirements; let me spend a few minutes on numbers." Think aloud, so the listener can follow and correct you early. Keep a visible list of decisions and open questions in the corner of the board. Check in at transitions ("Does this scope match what you had in mind?"), not every sentence.

### Present trade-offs in a fixed shape

For every significant choice, use the same four beats:

1. **Options**: name at least two real alternatives.
2. **Criteria**: tie them to a requirement or number from phases 1-2.
3. **Choice**: pick one and say why it wins on those criteria.
4. **Cost**: say what you give up and when you would switch.

"I will store comments in a wide-column store partitioned by article, because the main query is 'comments for one article, newest first' and writes are cheap. The cost is that 'all comments by a user' needs a second table. If moderation needs cross-article queries heavily, I would add a search index."

### Handle pushback

Pushback comes in three kinds, and the response differs.

```mermaid
stateDiagram-v2
  [*] --> Listen
  Listen --> Clarify: restate the concern
  Clarify --> Probe: they are testing depth
  Clarify --> Flaw: they found a real problem
  Clarify --> NewConstraint: requirements changed
  Probe --> Defend: explain with numbers
  Flaw --> Adapt: acknowledge and fix
  NewConstraint --> Adapt: update requirements first
  Defend --> [*]
  Adapt --> [*]
```

- **A probe** ("Why not a relational database?") tests whether you understand your own choice. Do not switch. Restate the criterion and the numbers, acknowledge the alternative's strength, and explain why it loses here.
- **A real flaw** ("What happens if two moderators act on the same comment?") means you missed something. Say so plainly, then fix it. Acknowledging a flaw quickly is a strong signal; defending a broken design is a weak one.
- **A new constraint** ("Now assume legal requires deleting a user's comments within 24 hours") changes the requirements. Write it into the requirements list, then trace what it changes.

In all three, restate the concern before answering. It buys a few seconds, confirms you understood, and often reveals which kind it is. In real design reviews the same holds, with one addition: if you still disagree after discussion, record the disagreement and the decision-maker, and move on. The next lesson shows how to capture that in a decision record.

### Red flags reviewers look for

- Drawing boxes before asking a single question.
- No numbers, or numbers computed and then ignored.
- Naming products instead of explaining mechanisms ("use a popular queue" without saying why a queue).
- A single database or cache with no thought about its failure.
- Adding complexity (sharding, microservices, multi-region) that the numbers do not justify.
- Never stating a trade-off; every choice presented as obviously right.
- Switching designs at the first question, or defending a real flaw.
- Running out of time with no deep dive or wrap-up.
- Monologuing for 10 minutes without checking alignment.

## The reusable checklist

Copy this list and use it for every case study and every real review. The case studies in this course follow it in their "Interview walkthrough" sections.

- [ ] **0-5 Clarify.** Core actions listed. Scale, latency, consistency, durability targets written. Out of scope stated.
- [ ] **5-9 Estimate.** Peak read and write QPS. Read-to-write ratio. Storage per year. One sentence on what the numbers imply.
- [ ] **9-13 API.** 3-6 operations. Pagination. Idempotency for retried writes.
- [ ] **13-18 Data.** Entities and keys. Top 3 queries served without scans. Store choice justified. Partition key and hot-key risk.
- [ ] **18-28 High-level.** Every functional requirement traced end to end. One read path and one write path narrated.
- [ ] **28-41 Deep dives.** 2-3 hard parts chosen from requirements and numbers. Each: options, criteria, choice, cost, failure.
- [ ] **41-45 Wrap-up.** Top bottleneck, main failure mode and mitigation, monitoring, what changes at 10×.
- [ ] **Throughout.** Signposted transitions. Decisions and open questions visible. Pushback restated before answering.

## Worked example

Prompt: "Design a comment system for a news site." Here is a condensed 45-minute run with the clock.

**0-5 Clarify.** Core actions: post comment, one-level replies, list comments for an article (newest and top), report a comment. Targets: reads 99.9% available, p99 under 200 ms; a new comment visible to others within 5 s; moderation removes a reported comment within minutes. Out of scope: accounts, rich media, notifications.

**5-9 Estimate.** Assume 20 million daily readers, each opening 10 articles: 200 million comment-list loads per day, average about 2,300 req/s. Breaking news spikes 10×: about 23,000 req/s peak. Assume 2% of readers post 2 comments a day: 800,000 comments/day, about 9 writes/s average, about 50/s at peak. At 1 KB per comment, about 0.8 GB/day, roughly 300 GB/year. Implication: reads outnumber writes by several hundred to one, storage is small, and one breaking story may take a large share of reads. This is a read-caching and hot-key problem.

**9-13 API.**

- `POST /articles/{id}/comments` with body and an `Idempotency-Key` header.
- `GET /articles/{id}/comments?sort=new|top&cursor=...` returning 50 per page.
- `POST /comments/{id}/replies`, `POST /comments/{id}/reports`.

**13-18 Data.** Comment: `article_id`, `comment_id` (time-ordered), `parent_id`, `author_id`, `body`, `score`, `status`. Main query: comments for one article ordered by time, so partition by `article_id` and cluster by `comment_id` descending. 300 GB/year fits a relational database with an index on `(article_id, comment_id)`; it also supports moderation queries. Choose a relational database with read replicas.

**18-28 High-level.** Clients hit a CDN and API servers. Writes go to the primary database, then publish a `CommentPosted` event. Reads go through a cache keyed by `article_id:sort:page1`. A moderation worker consumes reports and updates `status`. Narrated: a post commits, the event invalidates the first-page cache for that article, and the next read rebuilds it.

**28-41 Deep dives.**

1. *Hot article.* At 23,000 req/s, one story may take 30% of reads, about 7,000 req/s on one cache key. Options: replicate the hot key across cache nodes, cache the first page at the CDN with a 2-5 s TTL, or both. Choice: CDN caching of the first page with a 3 s TTL, which meets the "visible within 5 s" target and absorbs the spike. Cost: up to 3 s staleness; a poster sees their own comment immediately by having the client insert it locally.
2. *Moderation latency.* A removed comment may sit in caches. Purge the CDN key and cache entry on removal; set a maximum TTL so removal is bounded even if a purge fails.
3. *Top sort.* Recomputing scores on every read is expensive. Maintain `score` asynchronously from vote events and refresh the "top" page cache every 30 s.

The interviewer pushes back: "Why not a wide-column store for write scale?" That is a probe. Response: restate (writes peak at about 50/s), note that the relational database handles that easily and supports moderation queries, and state when the choice flips (sustained writes in the tens of thousands per second, or storage beyond a single primary).

```anim
{
  "type": "sequence",
  "title": "Answering a probe with numbers",
  "participants": ["Interviewer", "Candidate"],
  "messages": [
    { "from": "Interviewer", "to": "Candidate", "label": "Why not a wide-column store?", "caption": "The interviewer questions the relational choice." },
    { "from": "Candidate", "to": "Candidate", "label": "classify: a probe", "caption": "Nothing new or broken was raised, so it is a probe." },
    { "from": "Candidate", "to": "Interviewer", "label": "restate: writes peak ~50/s", "caption": "Restate the criterion: writes peak at about 50 per second." },
    { "from": "Candidate", "to": "Interviewer", "label": "relational handles it easily", "caption": "The relational database handles that load and supports moderation queries." },
    { "from": "Candidate", "to": "Interviewer", "label": "flips at tens of thousands/s", "caption": "Say when the choice flips: sustained writes in the tens of thousands per second." }
  ]
}
```

Notice that the design does not change; the answer only makes the original criterion and its limit explicit.

**41-45 Wrap-up.** Top bottleneck: cache and CDN for hot articles. Main failure: cache cluster loss sends 23,000 req/s to replicas; mitigate with request coalescing and serving stale. Monitor cache hit ratio, replica lag, moderation queue age. At 10×: shard comments by `article_id`, add regional read replicas.

```anim
{
  "type": "table",
  "title": "The board fills in, phase by phase",
  "columns": ["Clock", "Phase", "On the board"],
  "frames": [
    { "rows": [["0-5", "Clarify", "4 core actions, p99 200 ms"]], "caption": "Clarify: core actions, targets and out-of-scope items go up first." },
    { "rows": [["0-5", "Clarify", "4 core actions, p99 200 ms"], ["5-9", "Estimate", "23,000 reads/s, 50 writes/s"]], "highlight": [[1, 2]], "caption": "Estimate: reads dwarf writes, so this is a caching problem." },
    { "rows": [["0-5", "Clarify", "4 core actions, p99 200 ms"], ["5-9", "Estimate", "23,000 reads/s, 50 writes/s"], ["9-13", "API", "post, list, reply, report"], ["13-18", "Data", "relational, by article_id"]], "highlight": [[3, 2]], "caption": "API and data: four endpoints and a relational table keyed by article." },
    { "rows": [["0-5", "Clarify", "4 core actions, p99 200 ms"], ["5-9", "Estimate", "23,000 reads/s, 50 writes/s"], ["9-13", "API", "post, list, reply, report"], ["13-18", "Data", "relational, by article_id"], ["18-28", "High-level", "CDN, cache, event, worker"]], "highlight": [[4, 2]], "caption": "High-level design: one write path and one read path narrated." },
    { "rows": [["0-5", "Clarify", "4 core actions, p99 200 ms"], ["5-9", "Estimate", "23,000 reads/s, 50 writes/s"], ["9-13", "API", "post, list, reply, report"], ["13-18", "Data", "relational, by article_id"], ["18-28", "High-level", "CDN, cache, event, worker"], ["28-41", "Deep dives", "hot key, moderation, top"]], "highlight": [[5, 2]], "caption": "Deep dives: the hot article, moderation latency and top sort." },
    { "rows": [["0-5", "Clarify", "4 core actions, p99 200 ms"], ["5-9", "Estimate", "23,000 reads/s, 50 writes/s"], ["9-13", "API", "post, list, reply, report"], ["13-18", "Data", "relational, by article_id"], ["18-28", "High-level", "CDN, cache, event, worker"], ["28-41", "Deep dives", "hot key, moderation, top"], ["41-45", "Wrap-up", "cache loss, shard at 10x"]], "highlightRows": [6], "caption": "Wrap-up at minute 41: bottleneck, failure mode and the 10x plan." }
  ]
}
```

Notice that each row exists because the one above it does: the numbers pick the deep dives.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Strict phase timing | Covers every area, leaves time for depth | Can feel mechanical; may cut a valuable tangent | Default for interviews and time-boxed reviews |
| Deep dive early | More time on the hardest part | Risk of missing requirements and end-to-end flow | Interviewer explicitly asks to focus on one area |
| Extensive clarifying | Fewer wrong assumptions | Less time to design; can look like stalling | Prompt is very ambiguous or high-stakes |
| Stating assumptions instead of asking | Saves time, shows judgement | Assumption may diverge from what the listener wanted | Listener says "you decide" or answers are slow |
| Breadth-first high-level design | Shows the whole system works | Less room for deep mechanism | Always first, then go deep |

Failure modes of the session itself:

- **Time sink in a comfortable area**: 15 minutes on the API. Watch the clock at each transition and cut.
- **Lost thread after pushback**: you fix one issue and forget where you were. Your visible list of decisions brings you back.
- **Requirements drift**: a new constraint arrives and you do not update the board. Always write changes into the requirements list.
- **Silent design**: drawing without narrating. The listener cannot credit reasoning they never heard.

## Common mistakes

- **Starting with a diagram:** you design for imagined requirements. Spend the first five minutes on scope and targets.
- **Computing numbers and never using them:** estimates become theatre. End the estimate phase with one sentence on what the numbers imply.
- **Choosing technology by brand:** the listener wants mechanism. Say what property you need (ordered by key, durable log, low-latency lookups) and then name a category.
- **Over-engineering the first draft:** shards and queues without justification look like pattern matching. Start simple and add components in deep dives with numbers.
- **Waiting for the interviewer to pick deep dives:** you lose the chance to show judgement. Propose the hard parts yourself and invite redirection.
- **Caving or stonewalling under pushback:** both show weak judgement. Restate, classify the pushback, then defend with numbers or adapt.
- **No wrap-up:** you never show you know the limits. Reserve the last four minutes.

## In an interview

This lesson is the interview. The interviewer will rarely say "now estimate". They expect you to run the phases yourself, signpost them, and adjust when they redirect. A strong performance is visible in the board at minute 45: a requirements list, numbers with their implication, an API, a schema with a partition key, a diagram, two worked deep dives, and a short list of risks.

Likely follow-ups:

- **"You have 10 minutes left and have not covered X."** Acknowledge it, give a 60-second sketch of X, and go to wrap-up. Covering it shallowly beats ignoring it.
- **"What would you do differently with more time?"** Name the deep dive you skipped and the assumption you are least sure of, and how you would test it.
- **"How would this work at 100× scale?"** Use the wrap-up list: which component breaks first, and how the design evolves (sharding, regions, cells).

## Practice

1. You are 22 minutes into a session and still on the data model, because you explored three database options. What do you do?

> [!TIP]
> **Answer:** Make a decision now with a one-sentence rationale, write the alternatives as an open question on the board, and move to the high-level design. You are about 4 minutes behind (data should end at minute 18), so shorten the high-level phase by keeping it simple and protect at least 10 minutes for deep dives.

2. The interviewer asks, "Wouldn't a message queue between the API and database be better?" Your design has 50 writes/s at peak. Classify the pushback and answer it.

> [!TIP]
> **Answer:** Most likely a probe. Restate it, then answer with numbers: at 50 writes/s the database absorbs writes directly, and a queue adds latency, an extra failure point, and makes "visible within 5 s" harder to guarantee. Say when you would add one: if writes become spiky beyond what the database handles, or if posting must stay available when the database is down.

3. Write the four-beat trade-off statement for choosing a 3 s CDN TTL on the first page of comments.

> [!TIP]
> **Answer:** Options: no CDN caching, short TTL CDN caching, or push invalidation on every new comment. Criteria: 23,000 req/s peak with a single hot article, and comments must appear within 5 s. Choice: a 3 s TTL, because it absorbs the hot-key load and stays within the freshness target without per-comment purges. Cost: up to 3 s of staleness for readers, hidden from the poster by local insertion; switch to push invalidation if freshness must drop below a second.

## Recap

- Run the session as a funnel: clarify, estimate, API, data, high-level, deep dives, wrap-up.
- Default budget for 45 minutes: 5, 4, 4, 5, 10, 13, 4.
- Ask only questions whose answers change the design, and write the answers down.
- End estimates with what the numbers imply; let them drive the deep dives.
- Present every major choice as options, criteria, choice, cost.
- Restate pushback, decide whether it is a probe, a flaw or a new constraint, then defend or adapt.
- Keep decisions and open questions visible, signpost transitions, and always save time for the wrap-up.

## Further reading

- [Google SRE Book: The Evolving SRE Engagement Model](https://sre.google/sre-book/evolving-sre-engagement-model/): how production readiness reviews examine a design's reliability, a model for real review checklists.
- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html): a structured set of review questions across reliability, security, performance and cost.
- [Design Docs at Google](https://www.industrialempathy.com/posts/design-docs-at-google/): how one engineering culture uses written designs and reviews to surface trade-offs early.
- [Google Engineering Practices: Code Review Developer Guide](https://google.github.io/eng-practices/review/): advice on giving and receiving review feedback that transfers directly to design reviews.
