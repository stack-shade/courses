---
title: "Design a news feed"
slug: "05-news-feed"
number: 5
level: "intermediate"
summary: "Build a home feed for hundreds of millions of users: precompute with fan-out on write, pull for celebrities, and hydrate from caches in under 200 ms."
afterLesson: "13-caching"
estimatedMinutes: 50
status: "review"
sources:
  - title: "Feeding Frenzy: Selectively Materializing Users' Event Feeds (SIGMOD 2010)"
    url: "https://dl.acm.org/doi/10.1145/1807167.1807224"
  - title: "TAO: Facebook's Distributed Data Store for the Social Graph (USENIX ATC 2013)"
    url: "https://www.usenix.org/conference/atc13/technical-sessions/presentation/bronson"
  - title: "Scaling Memcache at Facebook (NSDI 2013)"
    url: "https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala"
  - title: "Redis sorted sets"
    url: "https://redis.io/docs/latest/develop/data-types/sorted-sets/"
---

## The problem

Open any social app and the first screen is a feed: recent posts from the people and pages you follow, newest or most relevant first, loading in well under a second. It looks like a simple query. It is one of the most instructive problems in system design because the obvious query falls over at scale, and the obvious fix falls over for a different, very specific group of users.

Here is the obvious query, written as if everything lived in one relational database:

```sql
-- The naive feed: correct, and fine for 10,000 users
SELECT p.*
FROM posts p
JOIN follows f ON f.followee_id = p.author_id
WHERE f.follower_id = :me
ORDER BY p.created_at DESC
LIMIT 20;
```

For a user who follows 300 accounts, the database must find recent posts from 300 authors, merge them by time and return the top 20. Run that 100,000 times per second across a dataset sharded over hundreds of machines, and every feed load becomes a scatter-gather across many shards. Latency is set by the slowest shard, and the database spends its life recomputing answers that barely changed since the last request.

The core idea of this case study: **a feed is a read-heavy, precomputable view**. We will precompute it when posts are written (fan-out on write), discover why that breaks for accounts with tens of millions of followers (the celebrity problem), and settle on the hybrid that most large feeds use. Along the way we lean on [caching](../../lessons/13-caching/index.md), [partitioning](../../lessons/10-partitioning-and-sharding/index.md) and [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md).

## Requirements

Start every design by pinning down scope. The method follows [the design review framework](../../lessons/29-the-design-review-framework/index.md) and [requirements and quality attributes](../../lessons/02-requirements-and-quality-attributes/index.md).

### Functional

- A user can publish a post (text, up to 4 images or 1 video, stored elsewhere).
- A user can follow and unfollow other accounts. Following is one-directional.
- A user sees a home feed of posts from accounts they follow, paginated, newest first in version 1. Ranking comes later as an extension.
- A user's own new post appears at the top of their own feed immediately.
- Deleted posts and posts from unfollowed accounts disappear from the feed.

### Out of scope

Comments, likes and share counts beyond displaying a number, ads, search, direct messages, and the media upload pipeline (see [blob storage](../../lessons/15-blob-storage-search-and-specialized-stores/index.md)).

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Feed read latency | p99 under 200 ms server-side | The feed is the first screen. Slow means empty. |
| Availability | 99.95% for feed reads | A stale feed is acceptable. An error page is not. |
| Freshness | A new post appears in followers' feeds within 10 s (p95) | Feeds are not chat. A few seconds of lag is invisible. |
| Consistency | Eventual for followers, read-your-writes for the author | The author notices a missing post. Followers do not notice a 5-second delay. |
| Durability | Posts are never lost once acknowledged | The feed can be rebuilt. Posts cannot. |

The riskiest requirement is the read latency at high QPS combined with the skewed follower distribution. Notice the asymmetry that shapes everything: posts must be durable, but the feed itself is a derived, rebuildable cache.

## Estimates

All numbers are illustrative assumptions for a large consumer app, chosen to be round. The method comes from [back-of-the-envelope estimation](../../lessons/03-back-of-the-envelope-estimation/index.md).

**Assumptions**

- 300 million daily active users (DAU).
- Each user opens the feed 10 times per day.
- Each user publishes 0.2 posts per day on average (most users mostly read).
- Average follower count of a posting account: 200. The distribution is heavy-tailed: a few thousand accounts have over 1 million followers, and the largest have over 100 million.
- Peak traffic is 3 times the daily average.

**Reads**

- 300M × 10 = 3 billion feed loads per day.
- 3 × 10⁹ / 86,400 s ≈ 35,000 feed loads per second on average, about 100,000 per second at peak.
- Each load returns 20 posts, so hydration needs about 2 million post lookups per second at peak.

**Writes**

- 300M × 0.2 = 60 million posts per day ≈ 700 posts per second on average, about 2,100 per second at peak.
- Read-to-write ratio at the request level: 35,000 / 700 = 50:1.

**Fan-out**

- If every post is pushed to every follower's feed: 60M × 200 = 12 billion feed inserts per day.
- 12 × 10⁹ / 86,400 ≈ 140,000 inserts per second on average, about 420,000 per second at peak.

**Storage**

- Post metadata about 1 KB (text, author, timestamps, media references): 60M × 1 KB = 60 GB per day, about 22 TB per year before replication. Media lives in object storage and is not counted here.
- Precomputed feeds: keep the newest 500 entries per user. Each entry is a 64-bit post ID plus a 64-bit score, 16 bytes raw. 300M users × 500 × 16 B = 2.4 TB raw. In-memory sorted structures carry overhead, so plan for roughly 3 to 5 times that, about 7 to 12 TB of cache memory. That is a large cache, so we will only keep feeds for recently active users.

**What the numbers tell us**

1. Reads dominate, so precomputation pays off.
2. Feed inserts (420,000 per second at peak) are 200 times the post rate. The write amplification of fan-out is the cost we are buying read speed with.
3. Feed storage must be memory-resident for the latency target, so it must be bounded per user and limited to active users.

## API

Clients talk HTTPS and JSON through a gateway. The full guidance is in [API design](../../lessons/05-api-design/index.md).

### Publish a post

```http
POST /v1/posts
Authorization: Bearer <token>
Idempotency-Key: 7f9c2ba4-1e7b-4a51-9b1c-3d0e1f2a4b5c
Content-Type: application/json

{
  "text": "Shipping the new release today",
  "mediaIds": ["m_81723", "m_81724"],
  "visibility": "followers"
}
```

```http
HTTP/1.1 201 Created
Content-Type: application/json

{
  "postId": "1866023412349956096",
  "createdAt": "2026-11-30T09:15:02Z"
}
```

The idempotency key means a retry after a network timeout does not create two posts. The post ID is a 64-bit, roughly time-ordered ID (a timestamp in the high bits, then a machine ID and a sequence), so sorting by ID approximates sorting by creation time without a separate index. It is returned as a string because some JSON clients lose precision above 2⁵³.

### Read the feed

```http
GET /v1/feed?limit=20&cursor=eyJzIjoxODY2MDIzNDEyMzQ5OTU2MDk2fQ
Authorization: Bearer <token>
```

```json
{
  "items": [
    {
      "postId": "1866023412349956096",
      "author": { "id": "u_42", "name": "Asha", "avatarUrl": "https://cdn.example.com/a/42.jpg" },
      "text": "Shipping the new release today",
      "media": [{ "type": "image", "url": "https://cdn.example.com/m/81723.jpg" }],
      "createdAt": "2026-11-30T09:15:02Z",
      "counts": { "likes": 18, "replies": 3 }
    }
  ],
  "nextCursor": "eyJzIjoxODY2MDE5ODc3MjM0NTY3ODkwfQ"
}
```

The cursor is opaque to the client and encodes the score (post ID) of the last item returned. Cursor pagination, not page numbers, matters here because the feed changes constantly: with `?page=2`, a new post at the top shifts every item down by one and the user sees a duplicate. With a cursor, "give me items older than X" is stable.

### Follow and unfollow

```http
PUT    /v1/users/u_42/followers/me     -> 204 No Content
DELETE /v1/users/u_42/followers/me     -> 204 No Content
```

`PUT` and `DELETE` are naturally idempotent, so retries are safe.

## Data model

Three kinds of data with different shapes and stores. See [data modeling](../../lessons/06-data-modeling-and-database-choice/index.md).

### Posts: the source of truth

```sql
CREATE TABLE posts (
  post_id     BIGINT PRIMARY KEY,         -- time-ordered 64-bit ID
  author_id   BIGINT NOT NULL,
  body        TEXT NOT NULL,
  media       JSONB NOT NULL DEFAULT '[]',
  visibility  SMALLINT NOT NULL,          -- 0 public, 1 followers
  deleted_at  TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL
);

-- Author timeline: "latest posts by this author"
CREATE INDEX posts_by_author ON posts (author_id, post_id DESC);
```

Shard posts by `post_id` hash for even spread, and keep the author-timeline index in a store sharded by `author_id` so "latest 20 posts by author X" hits one shard. Many teams use a wide-column store for the author timeline (partition key `author_id`, clustering key `post_id DESC`) because it is exactly one partition read.

### Social graph: two directions

```sql
CREATE TABLE following (            -- sharded by follower_id
  follower_id BIGINT,
  followee_id BIGINT,
  created_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (follower_id, followee_id)
);

CREATE TABLE followers (            -- sharded by followee_id
  followee_id BIGINT,
  follower_id BIGINT,
  created_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (followee_id, follower_id)
);
```

The same edge is stored twice because the two questions are asked by different code paths. Fan-out asks "who follows author X?" and needs `followers` partitioned by followee. Feed reads ask "whom does user Y follow?" and need `following` partitioned by follower. Both are written in the follow transaction or through an outbox, as in [distributed transactions and event pipelines](../../lessons/20-distributed-transactions-and-event-pipelines/index.md). A real system might put this in a graph-shaped store such as the one described in the TAO paper.

### Precomputed feeds: a derived cache

```text
key:    feed:{user_id}
type:   sorted set
member: post_id
score:  post_id (time-ordered), or a ranking score later
size:   trimmed to the newest 500 members on every insert
```

```text
ZADD feed:u_7 1866023412349956096 1866023412349956096
ZREMRANGEBYRANK feed:u_7 0 -501      # keep the top 500
ZREVRANGEBYSCORE feed:u_7 (1866019877234567890 -inf LIMIT 0 20
```

The feed holds IDs only, never post bodies. Storing bodies would multiply the 22 TB of posts by the average follower count, and an edit or delete would have to touch every copy.

## High-level design

```mermaid
flowchart LR
  C["Client"] --> GW["API gateway"]
  GW --> PS["Post service"]
  GW --> FS["Feed service"]
  PS --> PDB[("Post store")]
  PS --> Q["Post events log"]
  Q --> FO["Fan-out workers"]
  FO --> G[("Social graph")]
  FO --> FC[("Feed cache")]
  FS --> FC
  FS --> CT[("Celebrity timelines")]
  FS --> PC[("Post cache")]
```

Read the diagram as two paths. On the write path, the post service stores the post durably, emits an event, and returns. Fan-out workers consume the event asynchronously, look up followers and insert the post ID into each follower's feed. On the read path, the feed service reads IDs from the feed cache, merges in recent posts from any celebrities the user follows, and hydrates IDs into full posts from the post cache. Notice that nothing on the read path touches the social graph or the post database in the common case.

### Write path

```mermaid
sequenceDiagram
  participant C as Client
  participant P as Post service
  participant DB as Post store
  participant L as Event log
  participant W as Fan-out worker
  participant G as Social graph
  participant F as Feed cache
  C->>P: POST /v1/posts with Idempotency-Key
  P->>DB: insert post and outbox row in one transaction
  P-->>C: 201 Created with postId
  DB-->>L: relay outbox row as PostCreated event
  L->>W: PostCreated(author, postId)
  W->>G: page through followers of author, 1,000 at a time
  G-->>W: follower IDs
  W->>F: pipelined ZADD and trim per follower
```

Notice that the client gets its 201 before any fan-out happens. The outbox row is written in the same transaction as the post, so an event can never be lost even if the service crashes between the commit and the publish. Fan-out is paged in batches so a single post does not hold one giant request in memory.

### Read path

1. Feed service reads up to 20 IDs older than the cursor from `feed:{user}`.
2. It fetches the list of celebrities the user follows (cached per user) and reads their latest few post IDs from celebrity timelines.
3. It merges the lists by score and takes the top 20.
4. It multi-gets the 20 posts and their authors from the post cache, falling back to the post store on misses.
5. It filters deleted posts and posts the viewer can no longer see, then returns.

If `feed:{user}` does not exist (a user who has been away for weeks), the feed service rebuilds it on the fly by pulling the author timelines of everyone they follow, the slow path that fan-out normally avoids, and writes the result back to the cache.

```anim
{
  "type": "graph",
  "title": "One feed load on the read path",
  "nodes": [
    {
      "id": "c",
      "label": "Client",
      "col": 0,
      "row": 2
    },
    {
      "id": "fs",
      "label": "Feed service",
      "col": 1,
      "row": 2
    },
    {
      "id": "fc",
      "label": "Feed cache",
      "col": 2,
      "row": 0
    },
    {
      "id": "ct",
      "label": "Celebrity timelines",
      "col": 3,
      "row": 1
    },
    {
      "id": "pc",
      "label": "Post cache",
      "col": 2,
      "row": 3
    },
    {
      "id": "pdb",
      "label": "Post store",
      "col": 3,
      "row": 4
    }
  ],
  "edges": [
    {
      "from": "c",
      "to": "fs"
    },
    {
      "from": "fs",
      "to": "fc",
      "label": "20 IDs"
    },
    {
      "from": "fs",
      "to": "ct",
      "label": "merge"
    },
    {
      "from": "fs",
      "to": "pc",
      "label": "multi-get"
    },
    {
      "from": "pc",
      "to": "pdb",
      "label": "miss"
    },
    {
      "from": "fs",
      "to": "c"
    }
  ],
  "frames": [
    {
      "active": [
        "c",
        "fs"
      ],
      "edges": [
        [
          "c",
          "fs"
        ]
      ],
      "caption": "A feed load arrives, one of about 100,000 per second at peak."
    },
    {
      "active": [
        "fs",
        "fc"
      ],
      "edges": [
        [
          "fs",
          "fc"
        ]
      ],
      "status": {
        "fc": "20 IDs"
      },
      "caption": "Read up to 20 post IDs older than the cursor from feed:{user}."
    },
    {
      "active": [
        "fs",
        "ct"
      ],
      "edges": [
        [
          "fs",
          "ct"
        ]
      ],
      "caption": "Merge in recent IDs from the few celebrities the user follows."
    },
    {
      "active": [
        "fs",
        "pc"
      ],
      "edges": [
        [
          "fs",
          "pc"
        ]
      ],
      "status": {
        "pc": "99% hit"
      },
      "caption": "Hydrate the 20 IDs with one multi-get to the post cache."
    },
    {
      "active": [
        "pc",
        "pdb"
      ],
      "edges": [
        [
          "pc",
          "pdb"
        ]
      ],
      "caption": "Only misses reach the post store and refill the cache."
    },
    {
      "active": [
        "fs",
        "c"
      ],
      "edges": [
        [
          "fs",
          "c"
        ]
      ],
      "muted": [
        "pdb"
      ],
      "caption": "Filter deleted or hidden posts and return the page."
    }
  ]
}
```

Notice that the social graph never appears on this path: the expensive follower lookups were paid for on the write path.

## Deep dives

### Fan-out on write, fan-out on read and the celebrity problem

There are two pure strategies.

**Fan-out on write (push).** When someone posts, insert the post ID into every follower's precomputed feed. Reads become a single cache range read. The cost moves to writes: one post with F followers costs F inserts.

**Fan-out on read (pull).** Store nothing per reader. At read time, fetch the latest posts of each followed account and merge. Writes cost one insert. Reads cost one lookup per followed account.

Plug in the estimates:

| Quantity | Push | Pull |
|---|---|---|
| Work per post | 200 inserts on average | 1 insert |
| Work per feed load | 1 range read | 300 timeline reads (user follows 300 accounts) |
| Peak operations per second | 420,000 inserts + 100,000 reads | 2,100 inserts + 30 million timeline reads |
| Read latency | One cache round trip | Slowest of 300 lookups across many shards |

Pull at 30 million lookups per second, each feed read waiting on the slowest of hundreds of shards, is a poor deal for a 50:1 read-heavy product. Push wins for the average user. The Feeding Frenzy paper formalises this: for each producer and consumer pair, push when the consumer reads more often than the producer writes, and pull otherwise.

Now meet the tail of the distribution. Suppose one account has **100 million followers** and posts once.

- Push cost: 100 million inserts for a single post.
- If the fan-out fleet has 500,000 inserts per second of spare capacity beyond the normal load, that one post takes 100,000,000 / 500,000 = **200 seconds** to reach everyone. That already breaks the 10-second freshness target.
- During a live sports final, ten such accounts post within the same minute: 1 billion inserts, about **33 minutes** of backlog. Every ordinary user's post is stuck in the same queue behind them, so a normal user's post also misses the freshness target.
- Memory churn: 100 million × 16 bytes = 1.6 GB of feed-cache writes for one post, most of it evicting older entries.
- Waste: if only 30% of those followers open the app today, 70 million of those inserts are never read.

The pull side for that same account looks very different. Its follower count does not matter at read time. Every follower's feed load reads the same small key, `timeline:{celebrity}`, which holds the newest 50 post IDs. There are only a few thousand such accounts, so all of their timelines fit in a few megabytes and can be replicated to every feed-service host or held in a local in-process cache with a 1 to 2 second TTL. A hot key that is read a million times per second is easy to serve from memory. A burst of 100 million writes to 100 million different keys spread over every shard is not.

**The hybrid.** Classify each author by follower count:

```mermaid
flowchart TD
  P["New post"] --> T{"Author above threshold?"}
  T -->|"No"| PU["Push: insert ID into each active follower feed"]
  T -->|"Yes"| TL["Write to author timeline only"]
  PU --> R["Feed read"]
  TL --> R
  R --> M["Merge pushed feed with followed celebrity timelines"]
```

The diagram shows that both kinds of post meet at read time. Ordinary posts arrive pre-merged. Celebrity posts are merged in on every read, which is cheap because there are few of them per user.

- Below a threshold (say 100,000 followers, an illustrative number you tune from measurement), push on write.
- Above it, do not fan out. Write the post only to the author's timeline and mark the author as a celebrity.
- At read time, merge the user's precomputed feed with the timelines of the celebrities they follow. Most users follow few such accounts, often fewer than 10, so the merge costs about 10 in-memory lookups and a 10-way merge of short sorted lists, microseconds of work.

```python
# Pseudocode: hybrid feed read
def read_feed(user_id, cursor, limit=20):
    pushed = feed_cache.zrevrange_by_score(f"feed:{user_id}", below=cursor, count=limit)
    celebs = celebrity_follows(user_id)            # cached list, usually < 10
    pulled = []
    for author in celebs:
        pulled += local_cache.timeline(author, below=cursor, count=limit)
    ids = heapq.nlargest(limit, set(pushed) | set(pulled))   # IDs are time-ordered
    return hydrate(ids, viewer=user_id)
```

```anim
{
  "type": "array",
  "title": "Hybrid read: merge the pushed feed with a celebrity timeline",
  "frames": [
    {
      "values": [
        "p98",
        "p95",
        "p91",
        "p88",
        "|",
        "c97",
        "c90"
      ],
      "pointers": {
        "feed": 0,
        "celeb": 5
      },
      "muted": [
        4
      ],
      "caption": "Pushed IDs on the left, one celebrity timeline on the right, newest first."
    },
    {
      "values": [
        "p98",
        "p95",
        "p91",
        "p88",
        "|",
        "c97",
        "c90"
      ],
      "pointers": {
        "feed": 1,
        "celeb": 5
      },
      "muted": [
        4
      ],
      "done": [
        0
      ],
      "caption": "p98 is the newest ID, so it is taken first."
    },
    {
      "values": [
        "p98",
        "p95",
        "p91",
        "p88",
        "|",
        "c97",
        "c90"
      ],
      "pointers": {
        "feed": 1,
        "celeb": 6
      },
      "muted": [
        4
      ],
      "done": [
        0,
        5
      ],
      "caption": "c97 is newer than p95, so the celebrity post comes next."
    },
    {
      "values": [
        "p98",
        "p95",
        "p91",
        "p88",
        "|",
        "c97",
        "c90"
      ],
      "pointers": {
        "feed": 2,
        "celeb": 6
      },
      "muted": [
        4
      ],
      "done": [
        0,
        5,
        1
      ],
      "caption": "p95 is newer than c90 and is taken."
    },
    {
      "values": [
        "p98",
        "p95",
        "p91",
        "p88",
        "|",
        "c97",
        "c90"
      ],
      "pointers": {
        "feed": 3,
        "celeb": 6
      },
      "muted": [
        4,
        3,
        6
      ],
      "done": [
        0,
        5,
        1,
        2
      ],
      "caption": "With a page size of 4, the page is p98, c97, p95, p91."
    }
  ]
}
```

Notice that the merge only compares the heads of short sorted lists, which is why pulling a handful of celebrity timelines per read stays cheap.

Two refinements matter in practice. First, skip **inactive followers** during push: if a follower has not opened the app in 30 days, do not write to their feed at all and let the rebuild path handle them when they return. With a 30-day-inactive share of, say, 40%, this alone removes 40% of fan-out writes. Second, the threshold is not only about follower count. A mid-size account that posts 200 times a day costs more to push than a large account that posts weekly, so the real rule is "push when expected reads of this author's posts exceed writes", which is the Feeding Frenzy rule again.

### Feed cache sizing and hydration

The latency budget is 200 ms at p99 on the server. A typical split:

| Step | Budget |
|---|---|
| Gateway, auth, routing | 15 ms |
| Read feed IDs plus celebrity merge | 15 ms |
| Hydrate 20 posts and authors (multi-get) | 30 ms |
| Visibility filtering, counters | 20 ms |
| Ranking (if enabled) | 50 ms |
| Headroom for tail latency | 70 ms |

**Sizing.** At 16 bytes per entry and 500 entries, one feed is 8 KB raw. Only users active in the last 30 days get a cached feed. If that is 500 million accounts, raw size is 4 TB, roughly 12 to 20 TB with in-memory overhead and replication. Sharded across machines with 256 GB of usable memory each, that is on the order of 60 to 80 nodes, a normal size for a cache cluster. If memory is tight, keep 200 entries instead of 500; very few users scroll past 200 posts in a session, and the rebuild path covers the rest.

**Hydration.** Twenty IDs become twenty posts through a **multi-get**, one round trip per cache shard rather than twenty round trips. The post cache uses cache-aside: read from cache, on miss read the post store and populate the cache. Posts are written once and rarely edited, so the hit ratio is high, often above 99% for recent posts. At 2 million post lookups per second, even a 1% miss rate is 20,000 database reads per second, so the post store must be sized for misses, not for zero. The [caching lesson](../../lessons/13-caching/index.md) covers the arithmetic.

```mermaid
flowchart LR
  FS["Feed service"] --> MG["Multi-get 20 IDs"]
  MG --> PC[("Post cache")]
  PC -->|"hit, about 99%"| OUT["Assemble response"]
  PC -->|"miss"| PDB[("Post store")]
  PDB --> FILL["Populate cache"]
  FILL --> OUT
```

Notice where the load lands. The post store only sees misses, so its size depends on the miss rate, not on feed traffic.

**Stampedes.** When a viral post's cache entry expires, thousands of concurrent feed reads miss at once and all query the post store. Use request coalescing (one loader per key, other requests wait for its result) or refresh hot keys before they expire. The memcache paper describes leases that solve this exact problem.

**Counters do not live in the post object.** Like counts change constantly. Store them in a separate counter service and fetch them alongside the post, so a like does not invalidate the cached post body.

### Ranking without breaking the architecture

A chronological feed is the version 1 requirement, but most feeds eventually rank. The good news: the architecture above already supports it, because ranking is a stage on the read path:

1. **Candidate generation.** Take the newest 500 IDs from the feed cache plus celebrity timelines. These are the candidates.
2. **Feature fetch.** For each candidate, gather cheap features: author affinity (how often the viewer interacts with this author), post age, engagement so far, media type.
3. **Scoring.** A model returns a score per candidate within a fixed latency budget (for example 50 ms for 500 candidates). If the ranker times out, fall back to chronological order rather than failing the request.
4. **Pagination.** Ranked feeds cannot use the post ID as the cursor. Store the ranked list for the session (for example 200 IDs in a short-lived cache key) and paginate through it with an offset in the cursor.

The key design rule: ranking must degrade gracefully. It is a quality feature, not a correctness feature, so it sits behind a timeout and a circuit breaker (see [partial failure, timeouts and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md)).

### Deletes, unfollows and read-your-writes

Precomputed feeds are copies, and copies go stale. Handle each case explicitly:

- **Delete.** Mark the post as deleted in the post store and invalidate the post cache entry. Do not chase 200 or 100 million feed copies. The hydration step drops any ID whose post is deleted, so the stale ID is harmless. If a page comes back short after filtering, fetch a few more IDs.
- **Unfollow.** Same trick. The feed service filters out posts from authors the viewer no longer follows, using the cached `following` set. A background job can clean up the old entries lazily.
- **Privacy change.** If an author switches to private, visibility filtering at hydration time enforces it immediately. This is why filtering must happen on every read and never be "baked in" at fan-out time.
- **Read-your-writes for the author.** The author's own post must appear instantly, even though fan-out is asynchronous. The post service writes the new ID straight into the author's own feed synchronously before returning, and the client also inserts the post optimistically into its local list. See [replication](../../lessons/09-replication/index.md) for the general pattern.
- **New follow.** When you follow someone, backfill their last 20 posts into your feed so the follow has a visible effect.

## Bottlenecks and failure modes

- **Fan-out backlog.** A burst of posts from large accounts can delay everyone. Mitigations: the celebrity threshold, separate queues (or partitions) for large and small fan-outs so small posts are never stuck behind huge ones, and autoscaling fan-out workers on consumer lag.
- **Hot feed-cache shards.** A shard holding a celebrity timeline can overheat. Replicate hot keys or serve them from an in-process cache with a short TTL.
- **Feed cache loss.** If a cache shard dies, its users' feeds are gone. This is a performance event, not data loss, because feeds are derived. But rebuilding millions of feeds at once by pulling from author timelines can overload the timeline store. Use replicas for the cache, and rate-limit rebuilds with a token bucket so a cold start degrades gracefully.
- **Duplicate fan-out.** Workers retry after crashes, so the same post may be inserted twice. Sorted-set insert by post ID is idempotent, which is one reason the member is the post ID and not a generated entry ID. See [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md) on idempotent consumers.
- **Graph store pressure.** Paging through 5 million followers for every post from a mid-size account is heavy. Cache follower lists for active authors and read from replicas.
- **Thundering herd at events.** Peaks are not smooth. A global event can produce a 10 times spike in both posts and feed reads at the same time. Plan capacity for the event peak and shed ranking first when overloaded, as in [resilience and disaster recovery](../../lessons/23-resilience-and-disaster-recovery/index.md).

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Pure fan-out on write | Fastest, simplest reads | Write amplification, celebrity backlog, wasted writes to inactive users | Follower counts are bounded (for example, a workplace app with teams of at most a few thousand) |
| Pure fan-out on read | Cheap writes, always fresh, no feed storage | Expensive, slow, tail-latency-heavy reads | Reads are rare relative to writes, or the follow graph is tiny |
| Hybrid push and pull | Bounded write cost and fast reads | Two code paths, merge logic, threshold tuning | Heavy-tailed follower distributions, which is most consumer social apps |
| Store full posts in feeds | No hydration step | Huge storage, edits and deletes touch every copy | Almost never at scale |
| Store IDs in feeds and hydrate | Small feeds, single source of truth | Extra multi-get on every read | Default choice |
| Precompute ranking at write time | Cheap reads | Scores go stale as engagement changes | Rarely. Rank at read time over a precomputed candidate set instead. |

A notable alternative to Redis-style sorted sets is a wide-column store holding `(user_id, post_id)` rows. It is cheaper per gigabyte and persistent, but read latency is higher. Some teams combine them: wide-column store as the durable feed, cache in front for active users.

## Evolution

**At 10 times the load (for example 3 billion feed reads per hour at peak).** Feed inserts peak around 4 million per second. The fan-out tier becomes the largest fleet. Lower the celebrity threshold, so fewer pushes happen per post. Push only to followers active in the last 7 days instead of 30. Split fan-out into regional pipelines so each region fans out only to followers homed in that region, as described in [multi-region architecture](../../lessons/26-multi-region-architecture/index.md). Introduce ranking with a strict timeout.

**At 100 times.** Precomputing per-user feeds for everyone becomes too expensive. Move toward a model where feeds are mostly assembled at read time from a small number of precomputed building blocks: author timelines, topic or community timelines, and recommended candidates from a separate retrieval system. Per-user state shrinks to "what I have already seen" and a candidate list. At this scale the feed is a recommendation system that happens to include follows, and cost modelling (see [capacity and cost modelling](../../lessons/28-capacity-and-cost-modeling/index.md)) drives most decisions.

## Interview walkthrough

A 45-minute plan, with the decisions you should be steering toward at each step.

| Minutes | Phase | What you do and say |
|---|---|---|
| 0 to 5 | Clarify | Confirm follows are one-way, chronological in v1, text plus media references, freshness of seconds is fine. Ask about follower distribution: "Are there accounts with millions of followers?" The answer sets up the whole interview. |
| 5 to 10 | Estimate | 300M DAU, 35k average and 100k peak feed reads per second, 700 posts per second, 50:1 read to write. Fan-out at 200 followers is 140k inserts per second. Conclude: precompute. |
| 10 to 14 | API | `POST /v1/posts` with idempotency key, `GET /v1/feed` with cursor. Explain why cursor beats page number. |
| 14 to 19 | Data | Posts table with time-ordered IDs, the graph stored in both directions, feeds as sorted sets of IDs. Say out loud why the feed holds IDs, not bodies. |
| 19 to 27 | High level | Draw write path (store, outbox, log, fan-out) and read path (feed cache, merge, hydrate). Walk one post end to end. |
| 27 to 40 | Deep dives | Celebrity problem with the 100 million follower numbers, then the hybrid. Then cache sizing and hydration. If time remains, deletes and read-your-writes. |
| 40 to 45 | Wrap up | Failure modes (backlog, cache loss), what changes at 10 times, and what you would measure first: fan-out lag and feed p99. |

Likely follow-up questions:

- **"How do you pick the celebrity threshold?"** Measure it. Compare per-author push cost (followers times posts per day) with pull cost (feed reads by followers times a cheap cached lookup). Start with a round number and tune with fan-out lag and cache-hit data.
- **"A user follows 2,000 celebrities. Now what?"** Cap the pull merge (for example the 50 celebrities with whom the user interacts most) and push for the rest, or treat this user as pull-only with a short-lived cached result.
- **"What if the fan-out queue falls hours behind?"** Feed reads still work from existing data. Prioritise small fan-outs, scale workers on lag, and temporarily raise the celebrity threshold so more authors switch to pull.

## Further reading

- [Feeding Frenzy: Selectively Materializing Users' Event Feeds](https://dl.acm.org/doi/10.1145/1807167.1807224): the paper that frames push versus pull per producer and consumer pair, the basis of the hybrid.
- [TAO: Facebook's Distributed Data Store for the Social Graph](https://www.usenix.org/conference/atc13/technical-sessions/presentation/bronson): one company's design for storing and caching a social graph at very high read rates.
- [Scaling Memcache at Facebook](https://www.usenix.org/conference/nsdi13/technical-sessions/presentation/nishtala): practical lessons on leases, stampedes and look-aside caching that apply directly to feed hydration.
- [Redis sorted sets](https://redis.io/docs/latest/develop/data-types/sorted-sets/): official documentation for the data structure used for feed and timeline storage here, including complexity of each command.
