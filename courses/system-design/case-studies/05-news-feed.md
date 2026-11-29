---
title: "News Feed"
slug: 05-news-feed
order: 5
summary: "Design a social news feed that serves a personalised timeline in under 200 ms, choosing between fan-out on write, fan-out on read, and a hybrid that handles celebrity accounts."
level: intermediate
estimatedMinutes: 75
status: draft
prerequisites: [03-back-of-the-envelope-estimation, 08-caching, 11-asynchronous-processing, 12-replication-and-partitioning]
tags: [news-feed, fan-out, timeline, ranking, caching]
lastReviewed: 2026-11-29
---

## Problem

Open a social app and the first screen is a feed: posts from accounts you follow, possibly mixed with recommendations, ranked and ready to scroll. It looks like a query: "posts by people I follow, newest first". At 300 million daily users who each follow hundreds of accounts, that query is a join across hundreds of partitions on every app open, about 35,000 times a second. And some accounts have 50 million followers, so a single post from them can be the input to 50 million feeds.

The core design question is **when to do the work of assembling a feed**: when a post is written (fan-out on write, also called push), when a feed is read (fan-out on read, or pull), or a mix. Around that question sit ranking, pagination that stays stable while new posts arrive, and hydration of post IDs into full content. This case study leans on [Caching](../lessons/08-caching.md) and [Replication and partitioning](../lessons/12-replication-and-partitioning.md).

## Requirements

### Functional requirements

1. Users create posts (text up to 2,000 characters, optional images or video by reference).
2. Users follow and unfollow other accounts (one-directional, like Instagram or X).
3. The home feed shows posts from followed accounts, ranked by a relevance model, with a "latest" option in reverse chronological order.
4. Infinite scroll with stable pagination: no duplicates or gaps when new posts arrive while scrolling.
5. Like and comment counts are shown with each post (they may be a few seconds stale).
6. Deleted posts and posts from blocked or muted accounts disappear from feeds promptly.

### Non-functional requirements

1. Feed first-page latency p99 under 200 ms server side.
2. A new post appears in followers' feeds within 10 seconds for most users (p95), within 60 seconds for followers of very large accounts.
3. Feed read availability of 99.95%. Reads matter more than writes; degraded feeds (stale or unranked) are acceptable during incidents.
4. Deletions and blocks take effect within 5 seconds on the next feed load.

### Out of scope

Ads insertion, the recommendation system for unconnected content beyond a placeholder, media processing (see [Video streaming](08-video-streaming.md)), search, and direct messages.

## Assumptions and estimates

### Numbered assumptions

1. 1 billion registered users, 300 million daily active users (DAU).
2. Each DAU loads the feed 10 times per day (each load is one first-page request; scroll pages are counted separately below).
3. 10% of DAU post once per day: 30 million posts per day.
4. Average follower count per poster is 200 (heavily skewed: the median is far lower and a few accounts have tens of millions).
5. Peak traffic is 2 times average.
6. A post record (text, author, timestamps, flags) is 1 KB. 20% of posts have one 500 KB image stored in object storage.
7. A feed page shows 20 posts.
8. Each cached feed keeps the 500 newest candidate post IDs, 16 bytes per entry (8-byte post ID, 8-byte timestamp or score).
9. Databases keep 3 replicas; caches keep 2.

### Reads

- Feed loads per day: `300,000,000 × 10 = 3,000,000,000`.
- Average feed QPS: `3 × 10^9 ÷ 86,400 = 34,722 req/s`.
- Peak: `34,722 × 2 = 69,444 req/s`.
- Hydration: each page needs 20 posts, so `69,444 × 20 = 1,388,880` post lookups per second at peak, overwhelmingly from cache.

### Writes and fan-out

- Posts: `30,000,000 ÷ 86,400 = 347 posts/s` average, `694 posts/s` peak.
- Fan-out on write, naive: `30,000,000 posts × 200 followers = 6,000,000,000 feed inserts/day`.
- Fan-out rate: `6 × 10^9 ÷ 86,400 = 69,444 inserts/s` average, `138,889/s` peak.

One post per second from an account with 50 million followers would alone add 50 million inserts per second. That is why celebrity posts cannot use fan-out on write.

### Storage

- Feed cache: `300,000,000 active users × 500 entries × 16 bytes = 2.4 TB`; with 2 replicas `4.8 TB` of RAM. Only active users get a materialised feed.
- Posts: `30,000,000 × 1 KB = 30 GB/day`; over 5 years `30 GB × 365 × 5 = 54.75 TB`; with 3 replicas `164.25 TB`.
- Images: `30,000,000 × 20% × 500 KB = 3 TB/day`; over 5 years `3 TB × 1,825 = 5,475 TB ≈ 5.5 PB` in object storage.
- Social graph: `1,000,000,000 users × 200 follows = 2 × 10^11 edges`; 16 bytes per edge, stored in both directions (followers and following): `2 × 10^11 × 16 × 2 = 6.4 TB`; with 3 replicas `19.2 TB`.

### Bandwidth

- A hydrated feed page (20 posts with author info and counts, no media bytes) is about 20 KB.
- Average egress: `34,722 × 20 KB = 694 MB/s ≈ 5.6 Gbit/s`; peak `≈ 11.1 Gbit/s`. Images are served from a CDN and not counted here.

## API

```http
GET /v1/feed?mode=ranked&limit=20&cursor=eyJzIjoiMTc2NDQxMTMwMiIsInYiOiJmMTIifQ
Authorization: Bearer <user token>
```

```json
{
  "items": [
    {
      "postId": "1867302211445",
      "author": {"id": "u_88", "handle": "asha", "displayName": "Asha R", "avatarUrl": "https://cdn.example/a/88.jpg"},
      "text": "Ship day.",
      "media": [{"type": "image", "url": "https://cdn.example/p/1867302211445/0.jpg", "w": 1080, "h": 1350}],
      "createdAt": "2026-11-29T09:12:44Z",
      "likeCount": 312,
      "commentCount": 18,
      "viewerHasLiked": false,
      "reason": "following"
    }
  ],
  "nextCursor": "eyJzIjoiMTc2NDQwOTAwMSIsInYiOiJmMTIifQ",
  "feedVersion": "f12"
}
```

The cursor is opaque to clients. It encodes the position (score or timestamp plus post ID) and the feed snapshot version so the next page continues from the same ranked list.

```http
POST /v1/posts
{"text": "Ship day.", "mediaIds": ["m_55"], "visibility": "public"}
→ 201 {"postId": "1867302211445", "createdAt": "2026-11-29T09:12:44Z"}

DELETE /v1/posts/1867302211445          → 204
PUT    /v1/users/u_42/following/u_88    → 204   (follow)
DELETE /v1/users/u_42/following/u_88    → 204   (unfollow)
GET    /v1/feed/new-count?since=eyJ...  → {"newItems": 7}
```

The `new-count` endpoint powers the "7 new posts" pill without reloading the feed.

## Data model

| Store | Key | Value | Access pattern |
| --- | --- | --- | --- |
| `posts` (sharded SQL or wide-column) | `post_id` (Snowflake-style 64-bit, time-ordered) | author_id, text, media refs, created_at, visibility, deleted flag | Point reads in batches of 20 to 500 (hydration); insert |
| `posts_by_author` | partition `author_id`, cluster `post_id DESC` | post_id | "Latest N posts by author" for pull and profile pages |
| `follows` | partition `follower_id`, cluster `followee_id` | created_at | "Who do I follow" (pull path, ranking features) |
| `followers` | partition `followee_id`, cluster `follower_id` | created_at | "Who follows this author" (push fan-out) |
| `user_stats` | `user_id` | follower_count, is_celebrity flag | Fan-out strategy decision |
| `feed_cache` (Redis sorted sets) | `feed:{user_id}` | members = post_id, score = timestamp | `ZADD` on fan-out, `ZREVRANGE` on read, trimmed to 500 |
| `post_counters` (sharded counters) | `post_id` | likes, comments | Batched increments; batched reads |
| `blocks_mutes` | partition `user_id` | blocked/muted user IDs | Read-time filtering |

Time-ordered post IDs make "newest posts by author" a simple range scan and let the cursor carry a sortable position. See [Data models and transactions](../lessons/06-data-models-and-transactions.md) for why `posts_by_author` and `followers` are stored as separate denormalised tables rather than queried through joins.

## High-level design

```mermaid
flowchart LR
    APP[Mobile / web] --> GW[API gateway]
    GW --> PS[Post service]
    GW --> FS[Feed service]
    PS --> PDB[(Posts DB)]
    PS --> BUS[[Post events]]
    BUS --> FO[Fan-out workers]
    FO --> GR[(Social graph)]
    FO --> FC[(Feed cache<br/>sorted sets per user)]
    FS --> FC
    FS --> CEL[Celebrity merge<br/>pull recent posts]
    CEL --> PBA[(posts_by_author cache)]
    FS --> RK[Ranking service<br/>features + model]
    FS --> HY[Hydration<br/>posts, authors, counters]
    HY --> PCACHE[(Post object cache)]
    PCACHE --> PDB
```

Notice there are two sources of candidates at read time: the precomputed feed (pushed posts from normal accounts) and a small pull from celebrity accounts, merged before ranking.

### Critical path: loading the first page

```mermaid
sequenceDiagram
    participant A as App
    participant F as Feed service
    participant C as Feed cache
    participant P as posts_by_author cache
    participant R as Ranking
    participant H as Hydration
    A->>F: GET /v1/feed?limit=20
    F->>C: ZREVRANGE feed:u_42 0 499
    C-->>F: 500 pushed candidates
    F->>P: recent posts for followed celebrities (about 20 authors)
    P-->>F: 60 celebrity candidates
    F->>F: merge, drop blocked/muted/deleted
    F->>R: score 560 candidates (features batch)
    R-->>F: scores
    F->>F: take top 20, store ranked snapshot (TTL 30 min) for cursor
    F->>H: hydrate 20 post IDs
    H-->>F: posts + authors + counts + viewer state
    F-->>A: 20 items + nextCursor
```

Notice that ranking runs over a few hundred candidates, not the whole graph, which is what keeps the read inside 200 ms.

## Deep dives

### Deep dive 1: fan-out on write, fan-out on read, or hybrid

**Fan-out on write (push).** When a post is created, a worker reads the author's followers and inserts the post ID into each follower's feed. Reads become one sorted-set range query. The cost moves to writes: 69,444 inserts per second on average. Problems: celebrity posts (50 million inserts per post), wasted work for inactive followers (most of the 1 billion registered users do not open the app today), and slow propagation of deletes and unfollows, which must also fan out.

**Fan-out on read (pull).** At read time, fetch the follow list (say 300 accounts), fetch each account's recent posts, merge and rank. Writes are cheap: one insert. Reads become expensive: 300 partition lookups per feed load at 69,444 loads per second is about 21 million lookups per second at peak, and the tail latency of the slowest of 300 parallel calls dominates the 200 ms budget.

**Hybrid (chosen).** Push for normal accounts, pull for celebrities:

- An author is a "celebrity" when follower count exceeds a threshold, for example 100,000. Their posts are not fanned out. Followers pull them at read time from `posts_by_author`, which is heavily cached because the same few thousand celebrity timelines are read by everyone.
- Fan-out skips followers who have not been active in, say, 30 days. When an inactive user returns, their feed is rebuilt on demand by pulling from followed accounts (a one-time slow load, then pushed again).
- A typical user follows a handful of celebrities, so the read-time pull is about 20 cache lookups, not 300.

How much does the hybrid save? Follower counts follow a heavy-tailed distribution, so a small number of accounts hold a large share of all follower edges. Excluding authors above 100,000 followers and inactive recipients can cut fan-out volume by well over half; measure it on your own graph rather than assuming a number. The threshold is a tunable: lower it and writes fall but reads pull from more accounts.

| Strategy | Write cost per post | Read cost per load | Freshness | Celebrity problem | Inactive users |
| --- | --- | --- | --- | --- | --- |
| Push | O(followers) | O(1) range read | Delayed by fan-out queue | Severe | Wasted work |
| Pull | O(1) | O(following) lookups + merge | Immediate | None | No cost |
| Hybrid | O(non-celebrity active followers) | O(1) + O(celebrities followed) | Seconds | Handled by pull | Rebuild on return |

Fan-out workers process posts from the post-events stream ([Asynchronous processing](../lessons/11-asynchronous-processing.md)). A post with 20,000 followers is split into 20 tasks of 1,000 followers each so that one large fan-out does not delay small ones behind it. Each task does pipelined `ZADD feed:{follower} <ts> <post_id>` and `ZREMRANGEBYRANK feed:{follower} 0 -501` to cap the feed at 500 entries. Inserts are idempotent (a sorted-set member added twice is still one member), so redelivered tasks are harmless.

### Deep dive 2: ranking without blowing the latency budget

A chronological feed is a merge. A ranked feed is a prediction: for each candidate, estimate the probability the viewer engages, and order by a weighted score. The standard shape is a **funnel**:

1. **Candidate generation** (about 500 to 1,000 items): pushed feed, celebrity pull, and optionally recommended posts from outside the follow graph.
2. **Filtering**: remove deleted posts, blocked and muted authors, already-seen items (a per-user seen-set, for example a Bloom filter of recent impressions).
3. **Light ranking** (optional): a cheap model narrows 1,000 to 200.
4. **Heavy ranking**: a larger model scores 200 candidates using features such as author-viewer interaction history, post age, engagement velocity, and media type.
5. **Re-ranking and policy**: diversity rules (no more than 2 consecutive posts from one author), freshness boosts, integrity demotions.

Latency budget at the feed service, as a planning example: candidate fetch 15 ms, filtering 5 ms, feature fetch 40 ms (batched, from a feature store), model scoring 50 ms, hydration 30 ms, serialisation and network 20 ms. Total 160 ms, leaving 40 ms headroom for the 200 ms p99. Feature fetch is usually the long pole; precomputing per-pair features (viewer-author affinity) offline and caching them keeps it bounded.

**Fallback.** If the ranking service times out (set a 80 ms deadline), serve the candidates in reverse chronological order. Users get a slightly worse feed instead of an error. This is graceful degradation as discussed in [Resilience and disaster recovery](../lessons/21-resilience-and-disaster-recovery.md).

### Deep dive 3: pagination, consistency and deletions

**Stable pagination.** If page 2 re-ranks the feed from scratch, posts that arrived since page 1 shift positions and the user sees duplicates or misses posts. The feed service stores the ranked list of the first request as a **snapshot** (`feed_snapshot:{user}:{version}`, a list of up to 500 post IDs, TTL 30 minutes) and the cursor holds `(version, offset)`. Subsequent pages read from the snapshot. New posts appear through the "new posts" pill, which compares the live feed head with the snapshot. For the chronological mode, a cursor of `(timestamp, post_id)` with a "less than" condition is enough, because the order is stable.

Snapshot cost: `500 IDs × 8 bytes = 4 KB` per active session. With 30 million concurrent sessions in a peak 30-minute window: `30,000,000 × 4 KB = 120 GB`, acceptable in the cache tier.

**Deletions, blocks and privacy changes.** Fanning out deletions to every feed is as expensive as the original fan-out and arrives too late. Instead, **filter at read time**: hydration looks up each post anyway, so a deleted post returns a tombstone and is dropped; blocked and muted authors are filtered against the viewer's block list (cached). The feed cache keeps stale IDs until they age out of the 500-entry window. If a page ends up with fewer than 20 items after filtering, the service pulls more candidates from the snapshot. This gives the 5-second deletion requirement without touching millions of feeds.

**Unfollow.** Also handled at read time: drop candidates whose author is not in the current follow set. Optionally, a background job removes the author's posts from the user's feed cache.

**Counts.** Like counts are read from a counter service that aggregates increments in batches. A post with 1 million likes per minute would otherwise create a hot row; batching (count locally for 1 second, then add) and sharded counters (`likes:{post}:{shard 0-15}` summed on read) solve that.

## Alternatives considered

| Decision | Chosen | Alternative | Reason |
| --- | --- | --- | --- |
| Feed assembly | Hybrid push/pull | Pure push | Celebrity fan-out and wasted work on inactive users |
| Feed assembly | Hybrid push/pull | Pure pull | Hundreds of lookups per load; tail latency too high |
| Feed storage | Redis sorted sets, 500 entries, active users only | Feed table in wide-column DB | DB works and is cheaper per GB; RAM chosen for 69,000 reads/s at low latency. A DB-backed feed with cache in front is valid at lower scale |
| Deletion handling | Read-time filtering | Delete fan-out | Fan-out cost and delay |
| Pagination | Ranked snapshot + cursor | Offset pagination | Offsets shift as new posts arrive |
| Graph store | Sharded KV with both directions | Graph database | Access is one-hop lists, not traversals; KV is simpler at this scale (Facebook's TAO is a cached, sharded store of this shape) |

## Bottlenecks and failure modes

- **Fan-out backlog.** A surge of posts (a major news event) builds a queue; feeds become minutes stale. Alert on queue age; prioritise fan-out to recently active users first.
- **Feed cache node loss.** 1/N of users lose their materialised feed. Rebuild on demand by pulling from followed accounts; this is slower but correct. Replicas make it rare.
- **Celebrity read hotspots.** Every feed load pulls the same celebrity timelines. Replicate those cache keys across nodes and add an in-process cache with a few seconds' TTL.
- **Thundering herd on app release.** Push notification "new feature" brings 50 million users at once. Graceful degradation: serve chronological feeds without ranking and shed recommendation candidates.
- **Ranking service slowness.** Timeouts fall back to chronological order. Track the fallback rate as an SLI.
- **Graph inconsistency.** Follow written but fan-out started before the follow was visible. Acceptable; the next post arrives normally. For the follow itself, optionally backfill the last few posts of the new followee into the feed.

## Security and abuse

1. **Authorization at read time.** Visibility (followers-only posts, private accounts) is checked during hydration against the viewer, not trusted from the feed cache, since the cache may be stale after a privacy change.
2. **Spam and fake accounts** inflate fan-out and pollute feeds. Rate-limit post creation and follow actions ([Rate limiter](03-rate-limiter.md)), and delay fan-out for new accounts until they pass risk checks.
3. **Engagement manipulation.** Like farms boost ranking. Ranking features should discount engagement from low-trust accounts.
4. **Scraping.** The feed API returns only what the viewer can see; rate limits per user and per token limit bulk extraction.
5. **Content integrity.** Integrity classifiers demote or remove harmful content; removal uses the same read-time tombstone path as deletion ([Security fundamentals](../lessons/14-security-fundamentals.md)).

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Feed first page availability | 99.95% |
| Feed first page latency p99 (server) | under 200 ms |
| Post-to-feed propagation p95 | under 10 s |
| Ranked (non-fallback) responses | over 99% |

### Metrics and alerts

- Feed latency by stage (candidates, features, scoring, hydration).
- Fan-out queue age and inserts per second; alert when age exceeds 30 s.
- Feed cache hit rate and on-demand rebuild rate.
- Ranking fallback rate; alert above 1% for 10 minutes.
- Empty or short feed rate (pages with fewer than 20 items after filtering).
- Engagement metrics as guardrails (a ranking deploy that drops session length is a regression even if latency is fine).

### Cost drivers

1. **Feed cache RAM** (about 4.8 TB with replicas) is the largest infrastructure line for the core feed. Reducing entries per user from 500 to 300, or materialising only for users active in the last 7 days, scales it down directly.
2. **Ranking compute**: scoring about 200 candidates per load at 69,444 loads per second is about 14 million model inferences per second at peak. Model size and candidate count are the levers.
3. **Media storage and CDN egress** (5.5 PB over 5 years) usually dwarf the feed itself; tiered storage for old media helps.
4. **Fan-out workers**, which scale with posts times active followers.

## Evolution

**At 10x (3 billion DAU-equivalent load, or 10x engagement).** Feed cache RAM reaches tens of terabytes; move the materialised feed into a disk-backed store with a RAM cache for the first page, or store compact entries (4-byte relative IDs). Lower the celebrity threshold to shift more work to reads. Shard ranking by user and colocate feature caches.

**At 100x or with heavy recommendations.** Feeds become mostly recommended content, so the follow-graph fan-out matters less and candidate generation from embedding-based retrieval matters more. Multi-region deployment keeps each user's feed in their home region; posts are replicated globally and fanned out regionally ([Multi-region architecture](../lessons/22-multi-region-architecture.md)). Real-time features (engagement in the last minute) move into a streaming feature pipeline.

## Interview-style questions

1. Why not compute every feed on read?
<details><summary>Answer</summary>

Pull requires fetching recent posts from every followed account on every load: about 300 lookups per request at 69,444 requests per second, roughly 21 million lookups per second, and the request waits for the slowest of 300 parallel calls. Push turns the read into one range query. Pull remains the right tool for the small number of celebrity accounts.

</details>

2. An account with 40 million followers posts. Walk through how followers see it.
<details><summary>Answer</summary>

The author is above the celebrity threshold, so no fan-out happens. The post is written to `posts_by_author`, and that author's recent-posts list is refreshed in a replicated cache. When any follower loads the feed, the feed service pulls recent posts from the celebrities they follow (about 20 lookups), merges them with pushed candidates, ranks and returns. Freshness is immediate on the next load.

</details>

3. How do you make sure a deleted post vanishes within 5 seconds without touching millions of feeds?
<details><summary>Answer</summary>

Filter at read time. Hydration fetches each candidate post, and the deleted flag (or tombstone) causes it to be dropped. The post cache entry is invalidated on deletion. Stale IDs remain in feed caches but are never rendered and age out of the 500-entry window.

</details>

4. Why does the cursor include a snapshot version?
<details><summary>Answer</summary>

Ranked order changes as new posts arrive and scores update. If page 2 re-ranked from scratch, items would move across the page boundary, causing duplicates or gaps. The snapshot freezes the ranked list for the session; the cursor points into it. New posts surface through the "new posts" indicator.

</details>

5. The ranking service is down. What do users see?
<details><summary>Answer</summary>

The feed service hits its ranking deadline and falls back to the candidates in reverse chronological order, still filtered for blocks and deletions. Users see a less personalised but working feed. The fallback rate is an alerting metric so the incident is visible.

</details>

## Further reading

- [TAO: Facebook's Distributed Data Store for the Social Graph (USENIX ATC 2013)](https://www.usenix.org/conference/atc13/technical-sessions/presentation/bronson) — the cached, sharded graph store behind feed-like reads.
- [The Infrastructure Behind Twitter: Scale (Twitter Engineering)](https://blog.twitter.com/engineering/en_us/topics/infrastructure/2017/the-infrastructure-behind-twitter-scale) — first-party view of timeline caching and storage at scale.
- [Twitter's Recommendation Algorithm (Twitter Engineering)](https://blog.twitter.com/engineering/en_us/topics/open-source/2023/twitter-recommendation-algorithm) — candidate sourcing, ranking and filtering stages of a production feed.
- [Powered by AI: Instagram's Explore recommender system (Meta AI)](https://ai.meta.com/blog/powered-by-ai-instagrams-explore-recommender-system/) — the multi-stage retrieval and ranking funnel.
- [Redis sorted sets](https://redis.io/docs/latest/develop/data-types/sorted-sets/) — the data structure used for per-user feed caches.
- Course lessons: [Caching](../lessons/08-caching.md), [Asynchronous processing](../lessons/11-asynchronous-processing.md), [Replication and partitioning](../lessons/12-replication-and-partitioning.md).
