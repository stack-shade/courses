---
title: "Requirements and quality attributes"
slug: 02-requirements-and-quality-attributes
order: 2
stage: A
module: foundations
summary: "Turn a vague product prompt into functional requirements, constraints and measurable quality targets such as p99 latency and availability."
level: beginner
estimatedMinutes: 45
status: draft
prerequisites: [01-what-is-system-design]
objectives:
  - "Distinguish functional requirements, non-functional requirements and constraints in a product prompt"
  - "Calculate allowed downtime per year, month and week for a given number of nines"
  - "Explain why latency is reported as percentiles and interpret p50, p95 and p99"
  - "Write non-functional requirements that are measurable, scoped and testable"
  - "Scope a design problem by listing what is explicitly in and out"
tags: [requirements, nfr, availability, latency, slo]
related:
  - ../labs/01-capacity-estimation.md
  - ../case-studies/01-url-shortener.md
  - ../projects/foundation-url-shortener/README.md
slides: ../slides/02-requirements-and-quality-attributes.md
video: null
lastReviewed: 2026-11-29
---

## Why this matters

A product manager writes: "We need a fast, reliable photo-sharing feature for our community app. It should scale." Two engineering teams receive the same sentence. Team one builds a single server with a local disk; it is fast for 50 users and loses every photo when the disk fails. Team two builds a multi-region system with three replicas per photo, a global CDN and a message bus; it takes nine months and costs $40,000 per month for an app with 2,000 users.

Both teams "met the requirements," because "fast," "reliable" and "scale" mean nothing until someone attaches numbers. Requirements are the input to every other design step. Estimation (lesson 3) needs user counts. Choosing a database (lesson 6) needs consistency and durability targets. Reliability engineering (lesson 19) needs availability targets. A design built on vague requirements cannot be judged right or wrong, and that is the worst position for an engineer to be in.

## Mental model

Think of commissioning a bridge. *Functional* requirements say what the bridge does: carry cars and pedestrians across a river between two named roads. *Quality* requirements say how well: carry 40 tonnes per lane, survive a 1-in-500-year flood, stay open 99.9% of the year, cost under a stated budget. *Constraints* are fixed facts the engineer cannot negotiate: the river is 300 m wide, the soil is clay, the law requires a pedestrian railing of a certain height.

In software:

- A **functional requirement (FR)** describes a behavior: "A user can upload a photo and share a link to it."
- A **non-functional requirement (NFR)**, also called a **quality attribute**, describes how well the system performs that behavior, as a measurable target: "99% of photo page loads complete in under 300 ms, measured at the load balancer."
- A **constraint** is a fixed limit on the solution: "Must run on our existing cloud provider," "Data for EU users must stay in the EU," "Team of three engineers," "Launch in eight weeks."

The test for an NFR is simple: **could an automated check or a dashboard tell you whether it is met?** If not, it is a wish, not a requirement.

## How it works

### Gathering functional requirements

Start from users and their goals. For each kind of user, list the actions they take, phrased as verbs. Then prioritize: in a 45-minute interview or a first design document you design for three to five core actions and list the rest as out of scope.

For a photo-sharing feature:

1. Upload a photo (up to 20 MB) with a caption.
2. View a photo by link.
3. View a feed of photos from people you follow.
4. Like and comment on a photo.
5. Delete your own photo.

Each FR implies read and write paths, which later drive estimates. Upload is a write of a large blob plus a small metadata row. View is a read of the same. Feed is a fan-out query, often the hardest part.

### The quality attributes

The attributes below appear in almost every design. Each has a standard way to measure it.

**Latency** is the time from request to response. It is never one number, because a distribution of response times has a long tail. Report it as **percentiles**: p50 (median) is the value half of requests beat; p99 is the value 99% of requests beat. A service with p50 = 40 ms and p99 = 1,200 ms feels fast for most clicks and terrible for one in a hundred. Because a single page often makes many backend calls, the tail matters more than it seems. If a page makes 20 independent calls, the chance that *all* of them land under their p99 is `0.99^20 ≈ 0.818`, so about 18% of page loads hit at least one p99-slow call. Averages hide this entirely; never write an NFR as "average latency."

**Throughput** is work per unit time: requests per second, messages per second, bytes per second. It is the rate a system sustains, distinct from latency.

**Availability** is the fraction of time (or of requests) the system serves correct responses. It is usually quoted in "nines." Allowed downtime is `(1 − availability) × period`.

| Availability | Downtime per year (365 days) | Per 30-day month | Per week |
|---|---|---|---|
| 99% ("two nines") | 3.65 days (87.6 h) | 7.2 h | 1.68 h (100.8 min) |
| 99.9% ("three nines") | 8.76 h | 43.2 min | 10.08 min |
| 99.95% | 4.38 h | 21.6 min | 5.04 min |
| 99.99% ("four nines") | 52.56 min | 4.32 min | 1.01 min (60.5 s) |
| 99.999% ("five nines") | 5.26 min (315.4 s) | 25.9 s | 6.05 s |

Check one row: a year has `365 × 24 × 60 = 525,600 minutes`. At 99.9%, downtime is `0.001 × 525,600 = 525.6 min = 8.76 h`. Each extra nine divides allowed downtime by 10 and usually multiplies cost and effort. Four nines leaves about four minutes per month, which is less time than it takes a human to be paged, open a laptop and log in; it effectively requires automated failover.

Availability is often measured per request rather than per minute: `successful requests ÷ valid requests`. Lesson 19 builds on this definition to explain SLIs, SLOs and error budgets.

**Durability** is the probability that data, once acknowledged, is not lost. It is distinct from availability: a system can be down (unavailable) without losing data, and a system can be up while silently having lost a file. Object stores often advertise very high durability targets, for example Amazon S3 states its design target as 99.999999999% ("eleven nines") annual durability for objects. Durability comes from replication, checksums and backups.

**Consistency** describes what readers see after a write. Strong consistency means every read sees the latest acknowledged write. Eventual consistency means replicas converge if writes stop, but a read may return older data in the meantime. Write consistency requirements per feature: "After a user changes their password, the old password must fail on every subsequent login" (strong); "A new like may take up to 5 s to appear to other users" (eventual, bounded). Lesson 16 treats consistency models in depth.

**Scalability** is the ability to handle more load by adding resources, ideally with cost growing roughly in proportion to load. Express it as a target: "Support 10x today's peak traffic with only configuration changes and added machines."

**Cost** is a requirement, not an afterthought. Express it per unit: "Infrastructure cost below $0.002 per monthly active user" or "under $5,000 per month at launch scale."

**Security and privacy** cover authentication, authorization, encryption, auditing and data handling. Make them testable: "All traffic uses TLS 1.2 or later," "Photos marked private are readable only by the owner and approved followers," "Personal data is deleted within 30 days of an account deletion request."

Other attributes you may need: **maintainability** (time to ship a change), **observability** (can you tell why a request was slow), **operability** (on-call load) and **compliance** (laws and standards such as GDPR or PCI DSS).

### Writing measurable NFRs

A good NFR has five parts: **metric, target, percentile or window, scope and measurement point.**

```mermaid
flowchart LR
    vague["Vague: 'The feed should be fast'"] --> m[Pick a metric<br/>latency]
    m --> t[Set a target<br/>under 300 ms]
    t --> p[Pick percentile and window<br/>p99 over 5-minute windows]
    p --> s[Define scope<br/>GET /feed, logged-in users]
    s --> mp[Measurement point<br/>at the load balancer]
    mp --> good["Measurable: p99 of GET /feed<br/>under 300 ms over 5-min windows,<br/>measured at the load balancer"]
```

Notice that each step removes one source of ambiguity, and the final sentence can be turned directly into a dashboard and an alert.

Examples:

| Vague | Measurable |
|---|---|
| "Highly available" | "99.9% of valid redirect requests return 3xx within 1 s, measured per calendar month at the edge." |
| "Never lose data" | "No acknowledged upload is lost; recovery point objective (RPO) = 0 for metadata, 15 min for analytics." |
| "Scales to millions" | "Sustain 5,000 redirects/s at peak with p99 under 50 ms; plan for 3x growth in 12 months." |
| "Secure" | "Admin endpoints require MFA; all access to user data is logged and retained for 1 year." |

### Constraints and assumptions

Constraints come from outside the design: budget, team skill, existing contracts, legal residency, a mandated cloud provider, deadlines, legacy systems you must integrate with. List them early, because they eliminate options. If the team has no one who has operated Cassandra, that is a real constraint on choosing Cassandra.

Assumptions are things you believe but have not confirmed, such as "photos average 2 MB." Write them down so others can challenge them. An estimate is only as good as its assumptions.

### Scoping

Scoping draws the line between what this design covers and what it does not. It prevents a 45-minute discussion from drowning in features and it prevents a team from building everything at once.

A scope statement has three lists:

- **In scope:** the core FRs and the NFRs that apply to them.
- **Out of scope:** features you consciously defer, such as video, search, ads, moderation tooling.
- **Open questions:** things you need a stakeholder to answer, such as "Do private photos exist at launch?"

Different features can have different NFRs. The photo *view* path might need 99.95% availability while the *comment* path is fine at 99.5%. Tiering quality targets by feature is one of the most effective ways to control cost.

## Worked example

Prompt: "Design a URL shortener." Let us produce a requirement set.

**Functional requirements (in scope)**

1. A signed-in user submits a long URL and receives a short code of 7 characters.
2. Anyone who visits `https://sho.rt/<code>` is redirected to the long URL.
3. A user can optionally choose a custom alias.
4. A user can see total click counts for links they own.

**Out of scope:** link editing after creation, QR codes, per-click geographic analytics, team accounts.

**Constraints:** one cloud region at launch; team of two engineers; budget $3,000 per month.

**Assumptions:** 100 million monthly active visitors; 500,000 new links per day; each link averages 200 clicks over its life; links live 5 years by default.

**Non-functional requirements**

- **Redirect latency:** p99 under 50 ms for `GET /<code>`, measured at the load balancer, over 5-minute windows. Rationale: a redirect is a hop before the real page, so it must feel instant.
- **Redirect availability:** 99.95% of valid redirect requests succeed per 30-day month. That allows `0.0005 × 43,200 min = 21.6 min` of failed-redirect time per month.
- **Create availability:** 99.9% per month (43.2 min). Creating links is less critical than resolving existing ones.
- **Durability:** an acknowledged link mapping is never lost (RPO = 0 for the mapping table). Click counts may lose up to 5 minutes of data in a disaster (RPO = 5 min).
- **Consistency:** a newly created link resolves within 1 s anywhere (read-your-writes for the creator immediately). Click counts may lag by up to 60 s.
- **Security:** destination URLs are checked against a malware list before a code is issued; codes are not sequential, so links cannot be enumerated.
- **Cost:** under $3,000 per month at the assumed load.

Now check that the numbers hang together. 500,000 links/day × 200 clicks = 100,000,000 clicks/day; `100,000,000 ÷ 86,400 ≈ 1,157 redirects/s` average. The latency and availability targets apply to that path, so it is the one we will design most carefully. Lesson 3 turns these assumptions into storage and bandwidth numbers.

## Trade-offs and failure modes

| Target | Typical cost driver | Risk if set too high | Risk if set too low |
|---|---|---|---|
| Availability nines | Redundant instances, multi-zone or multi-region, automated failover, on-call | Cost and complexity balloon; slower feature work | Users and revenue lost during outages |
| p99 latency | Caching, more replicas close to users, tuned queries | Over-provisioning; premature optimization | Tail latency frustrates users, cascades into timeouts |
| Durability | Replication factor, cross-region backups | Storage cost multiplies | Irrecoverable data loss |
| Strong consistency | Coordination on every write, higher write latency | Lower availability under network faults | Users see stale or contradictory data |
| Low cost per user | Shared infrastructure, fewer replicas | Fragility, noisy neighbors | Unsustainable unit economics |

Failure modes in the requirements themselves:

- **Unmeasurable targets** lead to arguments, not decisions.
- **Uniform targets** ("everything 99.99%") waste money on paths users do not care about.
- **Unstated dependency targets:** you cannot promise 99.99% if your database provider promises 99.9%.
- **Requirements drift:** targets set at launch are never revisited as traffic grows tenfold.

## Common mistakes

- Writing "average latency" instead of a percentile.
- Confusing availability with durability; they need different mechanisms.
- Forgetting that downtime math depends on the period: 99.9% is 43.2 min per 30-day month but 8.76 h per year.
- Listing ten functional requirements and designing none of them deeply.
- Treating constraints as negotiable or ignoring team skills and budget.
- Leaving out the measurement point, so the client and server teams report different numbers for the same NFR.
- Not writing down assumptions, so nobody can tell which number to change when reality differs.

## Try it

Take this prompt: "Build a ride-receipt email service for a taxi app."

1. Write three functional requirements and two out-of-scope items.
2. Write one measurable NFR each for latency, availability, durability and cost, using all five parts (metric, target, percentile/window, scope, measurement point).
3. Compute the monthly downtime budget for your availability target.
4. Name one constraint you would ask the product owner about.

Bring the result to [Lab 01: Capacity estimation](../labs/01-capacity-estimation.md), where you will turn the assumptions into numbers.

## Knowledge check

1. Classify each: (a) "Users can reset their password by email," (b) "Password reset emails arrive within 60 s for 99% of requests," (c) "We must use the company's existing email vendor."

<details><summary>Answer</summary>

(a) Functional requirement: it describes a behavior. (b) Non-functional requirement: it sets a measurable latency target with a percentile. (c) Constraint: it is a fixed limit imposed from outside the design.

</details>

2. How much downtime does a 99.99% availability target allow in a 30-day month? Show the arithmetic.

<details><summary>Answer</summary>

A 30-day month has `30 × 24 × 60 = 43,200 minutes`. Allowed downtime is `0.0001 × 43,200 = 4.32 minutes`, about 4 minutes 19 seconds.

</details>

3. A service has p50 latency of 20 ms and p99 of 900 ms. A page calls it 10 times in parallel and waits for all calls. Roughly what fraction of page loads see at least one call slower than 900 ms?

<details><summary>Answer</summary>

The chance all 10 calls are under the p99 is `0.99^10 ≈ 0.904`, so about 9.6% of page loads include at least one slow call. The page's tail latency is driven by the service's p99, not its median.

</details>

4. Rewrite "the system must be reliable" as a measurable NFR for an online checkout.

<details><summary>Answer</summary>

One good answer: "99.95% of valid `POST /checkout` requests return a success or a correct business error (not a 5xx or timeout) within 2 s, measured at the load balancer per 30-day month; no acknowledged order is lost (RPO = 0)." It names metric, target, window, scope and measurement point, and separates availability from durability.

</details>

5. Why is it useful to give different features different availability targets?

<details><summary>Answer</summary>

Each extra nine costs significantly more in redundancy, automation and operational effort. Users care far more about some paths (viewing, paying) than others (editing a profile, analytics). Tiering targets spends reliability money where it matters and keeps cheaper, simpler designs elsewhere.

</details>

## Summary

- Functional requirements describe behavior; NFRs describe how well, as measurable targets; constraints are fixed limits.
- Report latency as percentiles (p50, p95, p99); tail latency compounds across fan-out calls.
- Allowed downtime = `(1 − availability) × period`; each extra nine divides it by 10.
- Availability, durability and consistency are different properties needing different mechanisms.
- A measurable NFR has a metric, target, percentile or window, scope and measurement point.
- Scope explicitly: in, out and open questions; tier targets by feature.

## Further reading

- [Google SRE Book, chapter 4 "Service Level Objectives"](https://sre.google/sre-book/service-level-objectives/): primary source on defining SLIs and SLOs, percentiles and measurement points.
- [ISO/IEC 25010 product quality model](https://iso25000.com/index.php/en/iso-25000-standards/iso-25010): the international standard taxonomy of software quality characteristics.
- Jeffrey Dean and Luiz André Barroso, ["The Tail at Scale", *Communications of the ACM* 56(2), 2013](https://research.google/pubs/the-tail-at-scale/): why tail latency dominates in fan-out systems.
- [Amazon S3 documentation, "Data protection in Amazon S3"](https://docs.aws.amazon.com/AmazonS3/latest/userguide/DataDurability.html): an official example of stated durability and availability design targets.
- Len Bass, Paul Clements and Rick Kazman, *Software Architecture in Practice*, 4th ed. (Addison-Wesley, 2021): quality attribute scenarios as a structured way to write NFRs.

## Next

Continue to [Lesson 03: Back-of-the-envelope estimation](../lessons/03-back-of-the-envelope-estimation.md) to turn assumptions into QPS, storage and bandwidth. Practice in [Lab 01: Capacity estimation](../labs/01-capacity-estimation.md).
