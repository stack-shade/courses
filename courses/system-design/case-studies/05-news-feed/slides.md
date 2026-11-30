---
title: "Design a news feed"
subtitle: "Fan-out, celebrities and a 200 ms read path"
---

<!-- layout: title -->
# Design a news feed
Precompute for most users, pull for the few with huge audiences.

???
In this case study we design the home feed of a large social app. The naive query works for a small app and collapses at scale. We will fix it with precomputation, then find the group of users that breaks the fix, and land on the hybrid most large feeds use.

---

<!-- layout: bullets -->
# Requirements
- Publish posts, follow and unfollow accounts
- Home feed of followed accounts, newest first, paginated
- Feed p99 under **200 ms** server-side
- New posts visible to followers within **10 s**
- Author sees their own post **immediately**

???
We keep scope tight: posts, follows and a chronological feed. The two numbers to remember are 200 milliseconds for a feed read and 10 seconds of freshness for followers. The author is the one exception who must see their post at once, because they will notice if it is missing.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **100,000/s** peak feed loads from 300M DAU
- **2,100/s** peak posts, a 50:1 read ratio
- **420,000/s** peak feed inserts at 200 followers each
- **2.4 TB** raw for 500 feed IDs per user

???
Three hundred million daily users opening the feed ten times a day gives about thirty-five thousand reads per second on average and a hundred thousand at peak. Posts are fifty times rarer. If we push each post to two hundred followers, we buy fast reads with four hundred thousand inserts per second. Note these figures are illustrative assumptions, not measurements.

---

<!-- layout: code -->
# The API
```http
POST /v1/posts
Idempotency-Key: 7f9c2ba4-1e7b-4a51-9b1c-3d0e1f2a4b5c
{"text": "Shipping today", "mediaIds": ["m_81723"]}
-> 201 {"postId": "1866023412349956096"}

GET /v1/feed?limit=20&cursor=eyJzIjoxODY2...
-> 200 {"items": [...], "nextCursor": "eyJzIjox..."}
```

???
Publishing takes an idempotency key so a retried request never creates two posts. The feed uses an opaque cursor rather than a page number. Because new posts keep arriving at the top, page numbers would show duplicates, while "older than this ID" stays stable.

---

<!-- layout: bullets -->
# Data model
- **Posts**: time-ordered 64-bit IDs, the durable source of truth
- **Graph**: stored twice, by follower and by followee
- **Feeds**: sorted set of post IDs, trimmed to 500
- Feeds hold **IDs, not bodies**, so deletes stay cheap

???
Posts are the only thing we must never lose. The follow graph is stored in both directions because fan-out asks who follows an author, and reads ask whom a user follows. Feeds are a derived cache of IDs. If we copied bodies into feeds, every edit or delete would touch millions of copies.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  C["Client"] --> PS["Post service"]
  PS --> L["Event log"]
  L --> FO["Fan-out workers"]
  FO --> FC[("Feed cache")]
  C --> FS["Feed service"]
  FS --> FC
  FS --> PC[("Post cache")]
```
Writes fan out asynchronously. Reads touch only caches.

???
There are two paths. The write path stores the post, emits an event and returns at once, while workers push the ID to followers in the background. The read path reads IDs from the feed cache and hydrates them from the post cache. In the common case a feed read never touches a database.

---

<!-- layout: compare -->
# Push versus pull
## Fan-out on write
- One post costs one insert per follower
- Reads are one cache range read
- 420,000 inserts per second at peak
## Fan-out on read
- One post costs one insert
- Reads merge 300 author timelines
- 30 million lookups per second at peak

???
Push moves work to writes, pull moves it to reads. With a fifty to one read ratio and users following three hundred accounts, pull means thirty million scattered lookups per second, each read waiting on the slowest shard. So push wins for the average user.

---

<!-- layout: numbers -->
# The celebrity problem
- **100 million** inserts for one post by one account
- **200 s** to fan out at 500,000 spare inserts per second
- **33 min** backlog if ten such accounts post together
- **70%** of inserts wasted if only 30% of followers open the app

???
Now take an account with a hundred million followers. One post takes over three minutes to reach everyone, which already breaks our ten-second target. During a big live event, ten of them posting together creates half an hour of backlog, and ordinary users' posts are stuck behind them.

---

<!-- layout: anim -->
# A celebrity post, pushed

```anim
{
  "type": "bars",
  "title": "Fan-out backlog from celebrity posts",
  "unit": "seconds",
  "frames": [
    {
      "bars": [
        {
          "label": "Freshness target",
          "value": 10
        }
      ],
      "caption": "A post should reach followers within 10 seconds."
    },
    {
      "bars": [
        {
          "label": "Freshness target",
          "value": 10
        },
        {
          "label": "1 post, 100M",
          "value": 200
        }
      ],
      "highlight": [
        "1 post, 100M"
      ],
      "caption": "One post to 100 million followers at 500,000 inserts/s takes 200 s."
    },
    {
      "bars": [
        {
          "label": "Freshness target",
          "value": 10
        },
        {
          "label": "1 post, 100M",
          "value": 200
        },
        {
          "label": "10 posts, 100M",
          "value": 2000
        }
      ],
      "highlight": [
        "10 posts, 100M"
      ],
      "caption": "Ten such posts in a minute queue 1 billion inserts, about 33 minutes."
    },
    {
      "bars": [
        {
          "label": "Freshness target",
          "value": 10
        },
        {
          "label": "1 post, 100M",
          "value": 200
        },
        {
          "label": "10 posts, 100M",
          "value": 2000
        },
        {
          "label": "Hybrid",
          "value": 0
        }
      ],
      "highlight": [
        "Hybrid"
      ],
      "caption": "The hybrid writes celebrity posts to one timeline, so no fan-out backlog builds."
    }
  ]
}
```

Push fan-out for huge accounts blows the 10-second freshness target.

???
Start with the freshness target of ten seconds. One post to a hundred million followers, with half a million spare inserts per second, takes two hundred seconds. Ten such posts during a live final queue about thirty-three minutes of work, and ordinary posts wait behind them. The hybrid writes celebrity posts once to their own timeline, so that backlog never forms.

---

<!-- layout: diagram -->
# The hybrid
```mermaid
flowchart TD
  P["New post"] --> T{"Above threshold?"}
  T -->|"No"| PU["Push to active followers"]
  T -->|"Yes"| TL["Author timeline only"]
  PU --> R["Feed read merges both"]
  TL --> R
```
A few thousand celebrity timelines fit in every host's memory.

???
Authors below a tuned threshold, say a hundred thousand followers, are pushed as before. Celebrities are written only to their own timeline. At read time we merge the precomputed feed with the timelines of the few celebrities a user follows. That is one hot, tiny, replicated key per celebrity instead of a hundred million writes.

---

<!-- layout: bullets -->
# Hydration and caching
- Multi-get 20 posts: one round trip per shard
- Post cache hit ratio around **99%**; size the store for misses
- Coalesce requests to stop **stampedes** on viral posts
- Keep like counts in a separate counter service

???
Feeds hold IDs, so every read hydrates twenty posts with a multi-get. Posts rarely change, so the hit ratio is high, but one percent of two million lookups per second is still twenty thousand database reads. Coalescing protects us when a viral post's cache entry expires. Counters live elsewhere so a like does not invalidate a cached post.

---

<!-- layout: bullets -->
# Staleness, handled on read
- **Delete**: mark the post, filter at hydration time
- **Unfollow**: filter by the current following set
- **Privacy**: check visibility on every read
- **Own post**: write to the author's feed synchronously

???
Precomputed feeds are copies, and copies go stale. Rather than chase millions of copies, we filter on read: deleted posts, unfollowed authors and private posts are dropped at hydration. The author's own post is written to their feed before the API returns, which gives read-your-writes where it matters.

---

<!-- layout: bullets -->
# Failure modes
- Fan-out backlog: separate queues for small and large fan-outs
- Cache shard loss: rebuild from timelines, rate-limited
- Duplicate fan-out: ID-keyed inserts are idempotent
- Event peaks: shed ranking first, keep the feed

???
Fan-out lag is the metric to watch, so small fan-outs get their own lane. Losing a cache shard is a performance event, not data loss, because feeds are derived, but rebuilds must be rate-limited. Retries are safe because inserting the same post ID twice changes nothing.

---

<!-- layout: compare -->
# Evolution
## At 10 times
- Lower the celebrity threshold
- Push only to 7-day-active followers
- Regional fan-out pipelines
## At 100 times
- Assemble feeds at read time from building blocks
- Per-user state shrinks to "seen" and candidates
- The feed becomes a recommender

???
At ten times we keep the same shape and make pushing cheaper. At a hundred times, precomputing a feed for every user stops being affordable. Feeds get assembled from author, topic and recommendation candidates, and cost modelling drives the design.

---

<!-- layout: quiz -->
# An account with 5,000 followers posts 300 times a day. Push or pull?
- Push, because it is below the follower threshold
- Pull, because its writes outnumber its followers' reads (correct)
- Neither, store full posts in each feed
- Push, but only during peak hours

???
The threshold is a proxy, not the rule. The real rule is to push when followers read more often than the author writes. An author who posts three hundred times a day costs more to push than a celebrity who posts weekly, so pull is the better fit here.

---

<!-- layout: recap -->
# Recap
- Feeds are read-heavy, derived views: precompute them
- Push for most authors, pull for the heavy tail
- Store IDs in feeds, hydrate from a post cache
- Filter deletes, unfollows and privacy at read time
- Watch fan-out lag and feed p99

???
The feed is a cache we build on purpose. Push for most authors, pull for the few with huge audiences, and merge at read time. Keep IDs in feeds and enforce correctness on read. In an interview, lead with the estimates and the celebrity numbers, and the rest of the design follows.
