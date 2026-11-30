---
title: "Time, clocks and ordering"
slug: "17-time-clocks-and-ordering"
number: 17
module: "distributed-systems"
summary: "Why wall clocks lie, and how Lamport clocks, vector clocks and hybrid logical clocks order events."
objectives:
  - "Explain clock skew and why timestamps cannot order events safely"
  - "Apply Lamport and vector clocks to a sequence of messages"
  - "Choose an ordering mechanism for a real problem"
prerequisites: ["09-replication", "16-partial-failure-timeouts-and-retries"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Time, Clocks, and the Ordering of Events in a Distributed System (Lamport, 1978)"
    url: "https://lamport.azurewebsites.net/pubs/time-clocks.pdf"
  - title: "Logical Physical Clocks and Consistent Snapshots in Globally Distributed Databases (Kulkarni et al., 2014)"
    url: "https://cse.buffalo.edu/tech-reports/2014-04.pdf"
  - title: "Spanner: Google's Globally-Distributed Database (OSDI 2012)"
    url: "https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett"
  - title: "RFC 5905: Network Time Protocol Version 4"
    url: "https://www.rfc-editor.org/rfc/rfc5905"
  - title: "Concurrent and Distributed Systems lecture notes (Kleppmann, University of Cambridge)"
    url: "https://www.cl.cam.ac.uk/teaching/2122/ConcDisSys/dist-sys-notes.pdf"
---

## Why this matters

A shared document service stores each paragraph on three replicas and resolves conflicts with **last write wins** (LWW): every write carries the writer's wall-clock timestamp, and the replica keeps the write with the larger timestamp.

Two editors work on the same paragraph. Editor A's request lands on server S1 at 10:00:00.050 by S1's clock. One second later, after reading A's change, Editor B saves a fix through server S2. B's write really happens about 1 second after A's. But S2's clock runs 1.5 s behind S1's, so B's write is stamped 09:59:59.550.

Every replica compares the timestamps, decides A's write is "newer", and silently throws away B's fix. No error is logged. B reloads and sees the old text.

The bug is not in the code. It is in the assumption that two machines agree on what time it is. Clocks on different machines drift apart, get stepped backwards by synchronisation, and are corrected only to within some error that you do not control. This lesson shows why physical timestamps cannot order events safely, and what to use instead: **Lamport clocks**, **vector clocks** and **hybrid logical clocks**.

## Mental model

What we usually want to know is not *when* something happened but **could one event have influenced another?**

Lamport called this the **happens-before** relation, written a → b. It holds when:

1. a and b happen on the same process and a comes first, or
2. a is the sending of a message and b is the receipt of that message, or
3. there is some c with a → c and c → b (it is transitive).

If neither a → b nor b → a, the events are **concurrent**, written a ∥ b. Concurrent does not mean "at the same instant". It means neither could have known about the other.

```mermaid
flowchart LR
    A1["A: write x=1"] --> A2["A: send m1"]
    A2 -->|"message m1"| B2["B: receive m1"]
    B1["B: local event"] --> B2
    B2 --> B3["B: write x=2"]
    C1["C: write x=3"]
```

Notice that every arrow is either "same process, later" or "message delivered". A's write x=1 happens before B's write x=2, because a chain of arrows connects them. C's write x=3 has no arrows to or from the others, so it is concurrent with both. A wall clock might say C's write came first or last; causally, there is no order between them.

Logical clocks are ways to *number* events so that the numbers respect this arrow diagram. Lamport clocks give a single number that never contradicts causality. Vector clocks give enough information to detect causality and concurrency exactly.

## Why wall clocks lie

### Two kinds of clock

Every machine exposes at least two clocks:

| Clock | What it measures | Can jump backwards? | Use it for |
|---|---|---|---|
| Wall clock (time of day) | Seconds since an epoch, kept near UTC by synchronisation | Yes, when stepped | Showing times to humans, coarse expiry |
| Monotonic clock | Elapsed time since some arbitrary start | No | Timeouts, durations, rate limits on one machine |

A monotonic clock is only meaningful on the machine that read it. Comparing two machines' monotonic values is meaningless.

### Drift, skew and synchronisation

A machine's clock is a quartz oscillator that runs slightly fast or slow, and the rate changes with temperature. As an illustrative figure, a drift of 20 parts per million is 20 × 10⁻⁶ × 86,400 s ≈ 1.7 s per day. Two machines drifting in opposite directions separate twice as fast.

The **Network Time Protocol** (NTP, RFC 5905) corrects this by exchanging timestamps with time servers and estimating the network delay. Its accuracy depends on the path: a quiet local network can keep machines within well under a millisecond, while the public internet commonly gives errors in the tens of milliseconds, and asymmetric routes add error NTP cannot see. When the error is large, the client may **step** the clock, which can move it backwards; when small, it **slews** it by running slightly faster or slower.

**Skew** is the difference between two clocks at one moment. Synchronisation bounds skew most of the time, but not always: a misconfigured server, a paused virtual machine or a firewall blocking NTP can let skew grow without any alarm.

### What goes wrong

- **Last write wins loses data.** As in the opening example, a write that truly came second can carry a smaller timestamp and be discarded.

```mermaid
sequenceDiagram
    participant A as Editor A
    participant S1 as S1, clock correct
    participant S2 as S2, clock 1.5 s slow
    participant R as Replicas
    A->>S1: edit at true 10:00:00.050
    S1->>R: stamp 10:00:00.050
    Note over S2: B saves 1 s later, true 10:00:01.050
    S2->>R: stamp 09:59:59.550
    Note over R: larger stamp wins, B's fix dropped
```

Notice that the replicas behave correctly given the stamps. The error entered when S2 read its clock.

- **Elapsed time goes negative.** `end - start` using the wall clock can be negative if the clock was stepped back between the readings. Use the monotonic clock for durations.
- **Lease and expiry checks disagree.** A node that believes its lease is still valid, while the lease server believes it expired, can act when it should not. Lesson 19 covers fencing tokens, which fix this.
- **Ordering events across servers.** Sorting a merged log by timestamp gives a plausible story that may be causally impossible, such as a reply appearing before the question.

### Bounded uncertainty: the TrueTime idea

One system design accepts that clocks are uncertain and makes the uncertainty explicit. Google's Spanner paper describes **TrueTime**, an API that returns an interval [earliest, latest] guaranteed to contain the true time, using GPS receivers and atomic clocks in each data centre. The paper reports the uncertainty is typically a few milliseconds.

To make sure a transaction's timestamp is in the past for every later reader, Spanner waits out the uncertainty before making a commit visible (**commit wait**). This buys externally consistent ordering from physical time, at the cost of special hardware and a few milliseconds of latency per commit. Without bounded uncertainty, you cannot safely do this; that is the usual situation, so most systems use logical clocks.

## Lamport clocks

A **Lamport clock** is a counter per process, attached to events and messages. The rules:

1. Before each local event (including a send), increment the counter: `C = C + 1`.
2. When sending a message, attach the current `C`.
3. On receiving a message with timestamp `t`: `C = max(C, t) + 1`, and that is the receive event's timestamp.

This guarantees the **clock condition**: if a → b then L(a) < L(b). The converse does *not* hold. L(a) < L(b) does not tell you a → b; the events might be concurrent.

To get a **total order** that every node agrees on, break ties by process ID: order by (L, process_id). This total order is consistent with causality, which is enough for things like a fair mutual exclusion queue or a deterministic tie-break, but it imposes an arbitrary order on concurrent events.

### Worked trace

Three processes A, B, C, each starting at 0.

```mermaid
sequenceDiagram
    participant A
    participant B
    participant C
    Note over A: a1 local (L=1)
    Note over B: b1 local (L=1)
    Note over C: c1 local (L=1)
    A->>B: a2 send m1 (L=2)
    Note over A: a3 local (L=3)
    Note over B: b2 receive m1, max(1,2)+1 = 3
    B->>C: b3 send m2 (L=4)
    Note over C: c2 receive m2, max(1,4)+1 = 5
```

| Event | Process | Rule | Lamport time |
|---|---|---|---|
| a1 | A | local, 0 + 1 | 1 |
| a2 | A | send m1, 1 + 1 | 2 |
| a3 | A | local, 2 + 1 | 3 |
| b1 | B | local, 0 + 1 | 1 |
| b2 | B | receive m1 (t = 2): max(1, 2) + 1 | 3 |
| b3 | B | send m2, 3 + 1 | 4 |
| c1 | C | local, 0 + 1 | 1 |
| c2 | C | receive m2 (t = 4): max(1, 4) + 1 | 5 |

```anim
{
  "type": "table",
  "title": "Lamport counters through the trace",
  "columns": ["Process", "Counter", "Last event"],
  "frames": [
    {"rows": [["A", "0", "-"], ["B", "0", "-"], ["C", "0", "-"]], "caption": "All three counters start at 0."},
    {"rows": [["A", "1", "a1"], ["B", "1", "b1"], ["C", "1", "c1"]], "highlight": [[0, 1], [1, 1], [2, 1]], "caption": "Each process does a local event and increments to 1."},
    {"rows": [["A", "2", "a2 send m1"], ["B", "1", "b1"], ["C", "1", "c1"]], "highlight": [[0, 1]], "caption": "A increments to 2 and sends m1 carrying 2."},
    {"rows": [["A", "3", "a3"], ["B", "1", "b1"], ["C", "1", "c1"]], "highlight": [[0, 1]], "caption": "A's local event a3 takes its counter to 3."},
    {"rows": [["A", "3", "a3"], ["B", "3", "b2 receive m1"], ["C", "1", "c1"]], "highlight": [[1, 1]], "caption": "B receives t = 2 and sets max(1, 2) + 1 = 3."},
    {"rows": [["A", "3", "a3"], ["B", "4", "b3 send m2"], ["C", "1", "c1"]], "highlight": [[1, 1]], "caption": "B increments to 4 and sends m2 carrying 4."},
    {"rows": [["A", "3", "a3"], ["B", "4", "b3 send m2"], ["C", "5", "c2 receive m2"]], "highlight": [[2, 1]], "caption": "C receives t = 4 and sets max(1, 4) + 1 = 5."}
  ]
}
```

Notice that a3 and b2 both reach 3 by unrelated routes, so equal or nearby numbers say nothing about causality.

Check the clock condition: a2 → b2 → b3 → c2, and indeed 2 < 3 < 4 < 5.

Now look at a3 and b3. L(a3) = 3 < L(b3) = 4. Did a3 happen before b3? No. A did a3 after sending m1; nothing from a3 ever reached B. They are concurrent. The Lamport clock gave them an order, but the order carries no causal meaning. That is the limitation vector clocks fix.

## Vector clocks

A **vector clock** keeps one counter per process. With N processes, each timestamp is a vector of N integers. Process *i*'s rules:

1. Before each local event or send, increment its own entry: `V[i] = V[i] + 1`.
2. When sending, attach the whole vector.
3. On receiving vector `W`: set `V[k] = max(V[k], W[k])` for every k, then increment `V[i]`.

Comparison:

- V(a) ≤ V(b) if every entry of V(a) is ≤ the matching entry of V(b).
- **a → b if and only if V(a) ≤ V(b) and V(a) ≠ V(b).**
- If neither V(a) ≤ V(b) nor V(b) ≤ V(a), then **a ∥ b**.

That "if and only if" is the point. Vector clocks characterise causality exactly.

### Same trace with vectors

Entries are ordered [A, B, C].

| Event | Rule | Vector |
|---|---|---|
| a1 | A increments | [1, 0, 0] |
| a2 | A increments, sends m1 | [2, 0, 0] |
| a3 | A increments | [3, 0, 0] |
| b1 | B increments | [0, 1, 0] |
| b2 | max([0,1,0], [2,0,0]) = [2,1,0], then B increments | [2, 2, 0] |
| b3 | B increments, sends m2 | [2, 3, 0] |
| c1 | C increments | [0, 0, 1] |
| c2 | max([0,0,1], [2,3,0]) = [2,3,1], then C increments | [2, 3, 2] |

```anim
{
  "type": "table",
  "title": "Vector clocks through the same trace",
  "columns": ["Process", "Vector", "Last event"],
  "frames": [
    {"rows": [["A", "[0, 0, 0]", "-"], ["B", "[0, 0, 0]", "-"], ["C", "[0, 0, 0]", "-"]], "caption": "Every vector starts at zero, ordered [A, B, C]."},
    {"rows": [["A", "[1, 0, 0]", "a1"], ["B", "[0, 1, 0]", "b1"], ["C", "[0, 0, 1]", "c1"]], "highlight": [[0, 1], [1, 1], [2, 1]], "caption": "Each local event bumps only its own entry."},
    {"rows": [["A", "[2, 0, 0]", "a2 send m1"], ["B", "[0, 1, 0]", "b1"], ["C", "[0, 0, 1]", "c1"]], "highlight": [[0, 1]], "caption": "A increments and sends m1 with [2, 0, 0]."},
    {"rows": [["A", "[3, 0, 0]", "a3"], ["B", "[0, 1, 0]", "b1"], ["C", "[0, 0, 1]", "c1"]], "highlight": [[0, 1]], "caption": "A's local event a3 gives [3, 0, 0]."},
    {"rows": [["A", "[3, 0, 0]", "a3"], ["B", "[2, 2, 0]", "b2 receive m1"], ["C", "[0, 0, 1]", "c1"]], "highlight": [[1, 1]], "caption": "B takes the entrywise max, [2, 1, 0], then increments its entry."},
    {"rows": [["A", "[3, 0, 0]", "a3"], ["B", "[2, 3, 0]", "b3 send m2"], ["C", "[0, 0, 1]", "c1"]], "highlight": [[1, 1]], "caption": "B increments and sends m2 with [2, 3, 0]."},
    {"rows": [["A", "[3, 0, 0]", "a3"], ["B", "[2, 3, 0]", "b3 send m2"], ["C", "[2, 3, 2]", "c2 receive m2"]], "highlight": [[2, 1]], "caption": "C merges to [2, 3, 1], then increments: [2, 3, 2]."},
    {"rows": [["A", "[3, 0, 0]", "a3"], ["B", "[2, 3, 0]", "b3 send m2"], ["C", "[2, 3, 2]", "c2 receive m2"]], "highlightRows": [0, 1], "caption": "a3 and b3 each win one entry, so neither dominates: concurrent."}
  ]
}
```

Notice that the final A and B rows each have one larger entry, which is how the vectors expose concurrency.

Now compare pairs:

- **a2 vs c2:** [2,0,0] ≤ [2,3,2] entry by entry and they differ, so a2 → c2. Correct: m1 then m2 carried A's influence to C.
- **a3 vs b3:** [3,0,0] vs [2,3,0]. A's entry is larger in a3 (3 > 2), B's entry is larger in b3 (3 > 0). Neither dominates, so a3 ∥ b3. The Lamport clock could not tell us this.
- **c1 vs a1:** [0,0,1] vs [1,0,0]. Concurrent.

### Where vector clocks are used

Leaderless replicated stores in the Dynamo tradition use version vectors (a close relative that tracks replicas or writers rather than every event) to decide whether one version of a key supersedes another or whether two versions are **siblings** that must be merged. If a client's write carries a vector that dominates the stored one, it overwrites it. If they are concurrent, the store keeps both and lets the application or a merge function resolve them. Compare that with LWW in the opening example, which silently discarded one.

### The cost

A vector has one entry per participant. With 5 replicas that is trivial. With 100,000 client devices writing directly, each timestamp could carry 100,000 entries. Systems control this by tracking replicas instead of clients, pruning old entries (which can reintroduce false conflicts or lost causality), or using dotted version vectors. Vector size is the main reason vector clocks are used for per-key versioning inside a small replica set and rarely for global event ordering.

## Hybrid logical clocks

Logical clocks have no relation to real time. You cannot ask "what was the value at 14:00?" or take a snapshot at a physical time. **Hybrid logical clocks** (HLC), from Kulkarni and colleagues (2014), combine both.

An HLC timestamp is a pair (l, c):

- **l** is the largest physical time this node has heard of, from its own clock or from messages.
- **c** is a small counter that orders events sharing the same l.

Rules, with `pt` the node's physical clock reading:

```text
# local event or send
l_old = l
l = max(l_old, pt)
c = c + 1 if l == l_old else 0

# receive message with (l_m, c_m)
l_old = l
l = max(l_old, l_m, pt)
if   l == l_old == l_m: c = max(c, c_m) + 1
elif l == l_old:        c = c + 1
elif l == l_m:          c = c_m + 1
else:                   c = 0
```

Properties:

- If e → f then HLC(e) < HLC(f), comparing (l, c) lexicographically. Like Lamport, it respects causality.
- l stays close to physical time: it is never more than the maximum clock skew ahead of any node's physical clock.
- It fits in a 64-bit value in practice (most bits for l, a few for c), so it can replace a plain timestamp.

Several distributed SQL databases use HLC-style timestamps for MVCC versions and snapshot reads. HLC does not remove skew. It gives you causally consistent timestamps that are close to real time. Systems that also need strict real-time ordering across nodes combine HLC with a bound on skew, rejecting nodes whose clocks drift past that bound, and accept some uncertainty handling such as restarting reads that fall in the uncertainty window.

## Worked example

A group chat service stores messages in per-room order on 3 replicas. Users complain that replies sometimes appear above the message they reply to.

**Current design.** Each API server stamps the message with its wall clock and replicas sort by timestamp. Assume NTP keeps servers within about 50 ms most of the time, but occasionally one server drifts by up to 2 s (illustrative).

**Step 1: find the failure.** Alice sends "Lunch?" through server S1 at true time T. Bob sees it 300 ms later and replies "Yes" through S2. If S2's clock is behind S1's by more than 300 ms, "Yes" gets a smaller timestamp and sorts above "Lunch?". With a 2 s drift, any reply within 2 s can be misordered.

```anim
{
  "type": "sequence",
  "title": "A reply sorted above its question",
  "participants": ["Alice", "S1", "Bob", "S2", "Replicas"],
  "messages": [
    {"from": "Alice", "to": "S1", "label": "Lunch?", "caption": "Alice sends Lunch? through server S1 at true time T."},
    {"from": "S1", "to": "Replicas", "label": "Lunch? stamped T", "caption": "S1 stamps the message with its own clock."},
    {"from": "Replicas", "to": "Bob", "label": "Lunch?", "caption": "Bob sees the message 300 ms later."},
    {"from": "Bob", "to": "S2", "label": "Yes", "caption": "Bob replies Yes through server S2."},
    {"from": "S2", "to": "Replicas", "label": "Yes stamped before T", "caption": "S2 runs more than 300 ms behind, so Yes gets the smaller stamp."},
    {"from": "Replicas", "to": "Replicas", "label": "sort by timestamp", "caption": "Sorting by stamp puts the reply above its question."}
  ]
}
```

Notice that every replica sorts correctly by the stamps it was given; the error entered at S2's clock.

**Step 2: what ordering do we actually need?** Readers must see a reply after the message it replies to (causal order). Messages from people who did not see each other's messages can appear in either order, as long as every reader sees the same order.

**Step 3: option A, single sequencer per room.** Route every write for a room to the room's leader, which assigns 1, 2, 3, ... This gives a total order that respects causality as long as clients wait for their own write's sequence number before replying. Cost: all writes to a room go through one node, and failover needs consensus (lesson 19). At 2,000 messages per second per room, a single leader handles it easily.

**Step 4: option B, Lamport clocks.** Each client keeps a Lamport counter, sends it with the message, and on reading messages sets its counter to max(own, seen). Bob read "Lunch?" (L = 41), so his reply gets L ≥ 42. Sort by (L, sender_id). Replies now always sort after what the sender had seen, with no central bottleneck. Concurrent messages get an arbitrary but consistent order.

**Step 5: option C, HLC.** Same as B, but the timestamp also stays near real time, so "messages since 14:00" and display times still work. Bob's request carries the HLC of the message he read. If S2's clock is 2 s behind, his reply gets l = Alice's l (the larger value) and c = 1, so it still sorts after "Lunch?".

**Step 6: pick.** A room is a natural unit of ordering and the write rate per room is low, so a per-room sequencer (option A) is simplest and gives a total order every reader agrees on. If rooms are replicated across regions and must accept writes locally, choose HLC (option C) for causal ordering plus usable times. Vector clocks are not needed: we do not need to *detect* concurrency, only to order.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Wall-clock timestamps | Simple, human-readable | Skew misorders events; LWW silently loses writes | Display only, or when losing a concurrent write is acceptable |
| Single sequencer | Total order, trivial to reason about | Throughput and availability bound to one leader | Ordering within a natural partition (room, account) |
| Lamport clock | Causal-consistent total order, one integer | Cannot detect concurrency; no link to real time | Tie-breaking, ordered logs, mutual exclusion |
| Vector clock | Detects causality and concurrency exactly | Size grows with participants | Conflict detection among a few replicas |
| Hybrid logical clock | Causal order, close to real time, 64 bits | Still needs bounded skew for real-time guarantees | MVCC versions, snapshots, cross-region ordering |
| Bounded-uncertainty clock (TrueTime style) | Real-time ordering across the globe | Special hardware; commit wait latency | You run the infrastructure and need external consistency |

Failure modes:

- **Clock stepped backwards.** Timestamps repeat or go back, breaking "newest wins" and producing negative durations. HLC and Lamport clocks never go backwards.
- **Runaway clock.** One node's clock jumps far ahead. Under LWW its writes win for hours. Under HLC its l propagates to everyone. Reject messages whose physical time is too far ahead, and alert on skew.
- **Unbounded vector growth.** Vectors keyed by client grow forever. Key by replica and prune with care.
- **Sorting by Lamport time and calling it causality.** L(a) < L(b) does not mean a influenced b.

## Common mistakes

- **Last write wins with wall clocks for important data:** concurrent or misordered writes are discarded silently. Detect conflicts with version vectors, or route writes through a single leader.
- **Measuring timeouts with the wall clock:** a clock step makes durations wrong or negative. Use the monotonic clock.
- **Assuming NTP means synchronised:** NTP bounds error usually, not always, and you rarely know the bound. Monitor clock offset and treat any timestamp from another machine as approximate.
- **Reading causality from Lamport timestamps:** a smaller number does not mean "happened before". Use vector clocks when you must detect concurrency.
- **Forgetting the tie-break:** two events can share a Lamport time. Order by (time, node ID) for a total order.

## In an interview

Time comes up whenever a design merges data from several machines: conflict resolution in a multi-leader or leaderless store, ordering chat messages or comments, generating IDs, or expiring locks. A strong answer says out loud that wall clocks are approximate, names the ordering you actually need (total, causal, or none), and picks the cheapest mechanism that gives it.

Likely follow-ups:

- **"Can't we just use NTP?"** NTP narrows skew but does not bound it reliably, and clocks can step backwards. Fine for display, not for deciding which write wins.
- **"Lamport or vector clock?"** Lamport if you only need an order consistent with causality. Vector if you must know whether two updates were concurrent, for example to keep both siblings.
- **"How do snowflake-style IDs relate?"** Time-prefixed IDs are roughly ordered by creation time on each generator, but across generators the order is only as good as clock skew. Treat them as unique, not as a causal order.

## Practice

1. Two processes P and Q start at 0. P does a local event p1, then sends m to Q (p2). Q does q1 locally, then receives m (q2), then does q3. Give Lamport and vector timestamps for all five events, and say whether p1 and q1 are concurrent.

> [!TIP]
> **Answer:** Lamport: p1 = 1, p2 = 2, q1 = 1, q2 = max(1, 2) + 1 = 3, q3 = 4. Vectors [P, Q]: p1 = [1,0], p2 = [2,0], q1 = [0,1], q2 = max([0,1],[2,0]) = [2,1] then increment Q: [2,2], q3 = [2,3]. p1 = [1,0] and q1 = [0,1]: neither dominates, so they are concurrent, even though both have Lamport time 1.

2. A store using version vectors over replicas [R1, R2, R3] holds a key at [2, 1, 0]. A write arrives with [2, 1, 1], then another with [3, 0, 0]. What does the store keep after each?

> [!TIP]
> **Answer:** [2,1,1] dominates [2,1,0], so it replaces it. [3,0,0] vs [2,1,1]: R1 is larger in the new one, R2 and R3 are larger in the stored one, so they are concurrent. The store keeps both as siblings for the application to merge.

3. Two servers' clocks differ by 800 ms. Using last write wins on wall-clock timestamps, how far apart can two writes truly be and still be misordered?

> [!TIP]
> **Answer:** Up to 800 ms. Any write made through the slower server within 800 ms after a write on the faster server gets the smaller timestamp and loses, even if it came second and depended on the first.

## Recap

- Wall clocks drift and are corrected by stepping or slewing; skew between machines is usually small but not reliably bounded.
- Use the monotonic clock for durations and timeouts; never compare monotonic values across machines.
- Happens-before (→) is about possible influence: same process order, message send and receive, and transitivity.
- Lamport clocks: if a → b then L(a) < L(b); not the converse. Tie-break by node ID for a total order.
- Vector clocks: a → b exactly when V(a) ≤ V(b) and V(a) ≠ V(b); otherwise concurrent. Size grows with participants.
- Hybrid logical clocks respect causality and stay close to physical time in 64 bits.
- Pick the weakest ordering you need: none, causal, or total, and the cheapest mechanism that gives it.

## Further reading

- [Time, Clocks, and the Ordering of Events in a Distributed System (Lamport, 1978)](https://lamport.azurewebsites.net/pubs/time-clocks.pdf): the original definition of happens-before and logical clocks; short and readable.
- [Logical Physical Clocks and Consistent Snapshots (Kulkarni et al., 2014)](https://cse.buffalo.edu/tech-reports/2014-04.pdf): the hybrid logical clock algorithm and its bounds.
- [Spanner (OSDI 2012)](https://www.usenix.org/conference/osdi12/technical-sessions/presentation/corbett): TrueTime, bounded clock uncertainty and commit wait.
- [RFC 5905: NTPv4](https://www.rfc-editor.org/rfc/rfc5905): how clock synchronisation estimates offset and delay, and why asymmetric paths cause error.
- [Concurrent and Distributed Systems notes (Kleppmann, Cambridge)](https://www.cl.cam.ac.uk/teaching/2122/ConcDisSys/dist-sys-notes.pdf): clear worked treatment of clocks, broadcast ordering and replication.
