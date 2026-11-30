---
title: "Design a web crawler"
subtitle: "Politeness, the URL frontier, fingerprints and traps"
---

<!-- layout: title -->
# Design a web crawler
Ten lines on a laptop. A scheduling problem at scale.

???
The core crawl loop is tiny: fetch a page, extract links, repeat. At billions of pages every line of that loop breaks. We will design a crawler that is fast, never hurts the sites it visits, and does not drown in duplicates and traps.

---

<!-- layout: bullets -->
# Requirements
- **3 billion** HTML pages per 30-day cycle
- Obey robots.txt (RFC 9309) and per-host rate limits
- Re-crawl pages based on how often they change
- Skip duplicate URLs and duplicate content
- Survive slow, broken and hostile servers

???
The throughput goal is three billion pages a month. Politeness is not optional: a crawler that overloads sites is both blocked and wrong. Robustness matters because we talk to millions of servers we do not control.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **2,000 pages/s** planned, from 1,160 average
- **2,000** fetches in flight at 1 s each (Little's law)
- **2.5 TB/day** of compressed HTML
- **30 billion** known URLs, 240 GB of fingerprints

???
Three billion pages a month is about eleven hundred a second, and we plan for two thousand. With one second per fetch, Little's law says two thousand fetches are in flight. The URL set grows to tens of billions, so the frontier and the seen set must be partitioned and disk-backed.

---

<!-- layout: statement -->
# Politeness, not bandwidth, is the bottleneck
At one request per host every 5 s, 2,000 pages/s needs 10,000 ready hosts.

???
This is the key insight. Bandwidth and CPU are ordinary. What limits us is how many different hosts we can keep busy at once without overloading any of them. A million-page site at one page per five seconds would take fifty-eight days.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  FR["URL frontier"] --> FW["Fetch workers"]
  FW --> WEB["Websites"]
  FW --> ST[("Object storage")]
  FW --> PA["Parser"]
  PA --> DD["Dedup and filters"]
  DD --> RT["Route by host hash"]
  RT --> FR
```
Each node owns a set of hosts and runs the whole loop for them.

???
The frontier hands out URLs whose host is ready. Workers fetch, store and parse. New links are normalised, deduplicated and routed to the node that owns their host. Partitioning by host makes politeness and dedup local decisions.

---

<!-- layout: diagram -->
# One fetch cycle
```mermaid
sequenceDiagram
  participant F as Frontier
  participant W as Worker
  participant R as Robots cache
  participant S as Website
  W->>F: lease URLs for ready hosts
  W->>R: is path allowed?
  W->>S: GET with If-None-Match
  S-->>W: 200 or 304 Not Modified
  W->>F: complete, set next allowed time
```
Leases expire, so a crashed worker loses nothing.

???
A worker leases URLs, checks robots rules from a per-host cache and sends a conditional request so unchanged pages cost no body. Completing the lease sets the host's next allowed time. If the worker dies, the lease expires and the URL is handed out again.

---

<!-- layout: bullets -->
# robots.txt rules that matter
- Longest matching rule wins; ties go to **allow**
- 4xx: crawl allowed. **5xx or unreachable: disallow all**
- Cache for at most **24 hours**
- Parse at least **500 KiB**; follow up to 5 redirects
- `Crawl-delay` is not in RFC 9309, but honour it

???
These come from RFC 9309. The rule people get backwards is status handling: a missing file means you may crawl, but a server error means you must assume everything is disallowed. That protects servers that are already struggling.

---

<!-- layout: bullets -->
# Rate per host
- One connection per host at a time
- Delay: max of site request, minimum, **10×** last fetch time
- 429 or 503: honour `Retry-After`, else backoff with jitter
- Per-host circuit breaker, plus a looser per-IP limit
- Connect and total timeouts, maximum body size

???
Defaults apply even when robots.txt is silent. Waiting about ten times the last fetch time slows down automatically for slow servers. Distress signals trigger backoff and circuit breakers. Strict timeouts stop slow-drip servers from holding connections forever.

---

<!-- layout: anim -->
# Politeness caps throughput
```anim
{
  "type": "bars",
  "title": "Pages per second from ready hosts at one fetch per 5 s",
  "unit": "pages/s",
  "max": 2000,
  "frames": [
    {
      "bars": [
        {
          "label": "1,000 hosts",
          "value": 200
        }
      ],
      "caption": "With 1,000 ready hosts, one fetch each per 5 seconds gives 200 pages per second."
    },
    {
      "bars": [
        {
          "label": "1,000 hosts",
          "value": 200
        },
        {
          "label": "5,000 hosts",
          "value": 1000
        }
      ],
      "caption": "5,000 ready hosts give 1,000 pages per second, still short of the target."
    },
    {
      "bars": [
        {
          "label": "1,000 hosts",
          "value": 200
        },
        {
          "label": "5,000 hosts",
          "value": 1000
        },
        {
          "label": "10,000 hosts",
          "value": 2000
        }
      ],
      "highlight": [
        "10,000 hosts"
      ],
      "caption": "10,000 ready hosts reach the 2,000 pages per second plan."
    }
  ]
}
```
Throughput equals ready hosts divided by the per-host delay.

???
Each host gets at most one request every 5 seconds. So pages per second is simply the number of ready hosts divided by five. To sustain our planned 2,000 pages per second, the frontier must keep at least 10,000 hosts ready at every moment. That is why the bottleneck is scheduling, not bandwidth.

---

<!-- layout: diagram -->
# The frontier: two layers
```mermaid
flowchart LR
  IN["New URLs"] --> P["Prioritiser"]
  P --> FQ["Front queues by priority"]
  FQ --> BS["Biased selector"]
  BS --> BQ["Back queues, one host each"]
  BQ --> HP["Heap by next allowed time"]
  HP --> W["Workers"]
```
Front queues decide what matters. Back queues decide when.

???
One priority queue cannot do both jobs, because important URLs cluster on a few hosts. Front queues order by priority. Back queues each hold one host, and a heap releases a queue only when its delay has passed. Keep about three back queues per fetch thread so ready hosts are never scarce.

---

<!-- layout: compare -->
# Dedup at two checkpoints
## Before fetching
- Normalise: case, port, fragment, dot segments
- Drop tracking parameters, respect canonical links
- 64-bit fingerprint, check owner's seen-set
## After fetching
- Exact: SHA-256 of extracted text
- Near: 64-bit SimHash
- Within **3 bits** counts as near-duplicate

???
URL dedup is cheap and saves bandwidth, so it happens first. Content dedup catches what URL rules miss: mirrors give exact hashes, and pages that differ only by an ad or a timestamp give SimHash values a few bits apart. Three bits on sixty-four is the figure reported for billions of pages.

---

<!-- layout: bullets -->
# Crawler traps
- Infinite calendars: per-host page budget
- Session IDs: strip parameters that change every fetch
- Faceted filters: cap parameter combinations per path
- Path loops: max URL length and depth, repeated segments
- Soft 404s: probe a nonsense URL, compare SimHash

???
Traps generate endless URLs with little new content. Each has a targeted defence, but the general one is budgets plus feedback. Give hosts a budget tied to importance, watch near-duplicate rates and URL shapes, and lower priority rather than banning outright.

---

<!-- layout: bullets -->
# Failure modes
- Too few ready hosts: workers idle, watch host diversity
- DNS limits: local caching resolver, prefetch
- Node crash: hosts move by consistent hashing, with state
- Rebalance: carry `next_allowed_at`, or the rate doubles
- Blocked by sites: behave better, never evade

???
Most crawler incidents are scheduling problems. When a host moves to a new node after a failure, its politeness state must move too. And if sites start blocking us, the only acceptable fix is better behaviour and a clear contact page.

---

<!-- layout: compare -->
# Evolution
## At 10 times
- 100,000 ready hosts needed at all times
- Regional fleets crawl nearby hosts
- Bloom filter in memory, exact fingerprints on SSD
## At 100 times
- Continuous crawl driven by change prediction
- Sitemaps and change notifications replace blind re-crawls
- Separate rendering tier for JavaScript pages

???
At ten times, host diversity becomes the main tuning problem and the seen set needs tiering. At a hundred times, the crawl stops being cycle-based. It becomes a continuous system that predicts change, listens to sites and renders only the pages that need it.

---

<!-- layout: quiz -->
# robots.txt returns 503 for a host. What should the crawler do?
- Crawl everything, since no rules were found
- Assume complete disallow and retry robots.txt later (correct)
- Use rules from a similar site
- Crawl only the home page

???
RFC 9309 says an unreachable robots file or a server error means assume complete disallow. A 404, by contrast, means no rules, so crawling is allowed. The asymmetry protects servers that are already in trouble.

---

<!-- layout: recap -->
# Recap
- Politeness sets throughput: keep many hosts ready
- Partition by host so politeness and dedup stay local
- Front queues for priority, back queues and a heap for timing
- Dedup URLs before fetching, content after
- Budgets and feedback defeat traps

???
A crawler is a scheduler wearing an HTTP client. Partition by host, separate priority from timing, and deduplicate at two checkpoints. Obey robots.txt to the letter, and treat every host's patience as the real resource you are spending.
