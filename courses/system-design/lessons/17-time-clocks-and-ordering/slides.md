---
title: "Time, clocks and ordering"
subtitle: "Module 4: Distributed systems"
---

<!-- layout: title -->
# Time, clocks and ordering
Why wall clocks lie, and what to use instead.

???
This lesson is about ordering events across machines. We will see why timestamps from different servers cannot be trusted to say what happened first, and learn Lamport clocks, vector clocks and hybrid logical clocks.

---

<!-- layout: numbers -->
# A fix that vanished
- **1 s** after A's edit, B saves a fix
- **1.5 s** S2's clock runs behind S1's
- **09:59:59.550** B's stamp, earlier than A's 10:00:00.050
- **0** errors logged when last write wins drops it

???
B's write truly came second and depended on A's. But B's server clock was one and a half seconds slow, so B's write got the smaller timestamp. Last write wins kept A's version and silently threw B's away.

---

<!-- layout: anim -->
# How the fix was lost

```anim
{
  "type": "sequence",
  "title": "Last write wins drops B's fix",
  "participants": ["Editor A", "S1", "Editor B", "S2", "Replicas"],
  "messages": [
    {"from": "Editor A", "to": "S1", "label": "edit", "caption": "A's edit reaches S1."},
    {"from": "S1", "to": "Replicas", "label": "stamp 10:00:00.050", "caption": "S1 stamps it with a correct clock."},
    {"from": "Editor B", "to": "S2", "label": "fix, 1 s later", "caption": "B saves a fix one second later."},
    {"from": "S2", "to": "Replicas", "label": "stamp 09:59:59.550", "caption": "S2 runs 1.5 s slow, so the stamp is earlier."},
    {"from": "Replicas", "to": "Replicas", "label": "larger stamp wins: keep A", "caption": "Replicas keep A's write and drop B's fix."}
  ]
}
```

The replicas did nothing wrong; the stamp was wrong.

???
Editor A's edit reaches S1, which stamps it correctly. One second later Editor B saves a fix through S2. S2's clock is one and a half seconds slow, so the fix carries an earlier stamp. The replicas keep the larger stamp, and B's fix disappears without an error.

---

<!-- layout: compare -->
# Two clocks on every machine
## Wall clock
- Time of day, near UTC
- Can be **stepped backwards**
- Use for display, coarse expiry
## Monotonic clock
- Elapsed time from an arbitrary start
- Never goes backwards
- Use for timeouts and durations, one machine only

???
The wall clock is adjusted by synchronisation and can jump. The monotonic clock only moves forward, but its value means nothing on another machine. Measure durations with the monotonic clock, always.

---

<!-- layout: bullets -->
# Why synchronisation is not enough
- Quartz drift: **20 ppm ≈ 1.7 s per day** (illustrative)
- NTP: sub-millisecond on a quiet LAN, often tens of ms over internet
- Asymmetric network paths add error NTP cannot see
- Paused VMs or blocked NTP let skew grow silently

???
Clocks drift, and NTP pulls them back, but how well depends on the network. The error bound is usually small, not reliably small, and you rarely know it. So treat a timestamp from another machine as approximate.

---

<!-- layout: statement -->
# The real question is: could one event have influenced another?
That relation is called happens-before, written a → b.

???
Most of the time we do not need to know the exact time. We need to know whether one event could have known about another. Lamport defined this precisely in 1978.

---

<!-- layout: bullets -->
# Happens-before
- Same process, earlier: **a → b**
- Send of a message → its receipt
- Transitive: a → c and c → b gives a → b
- Neither direction holds: **concurrent**, a ∥ b

???
These three rules build a graph of possible influence. Concurrent does not mean at the same instant. It means neither event could have known about the other, so no order between them is meaningful.

---

<!-- layout: code -->
# Lamport clock rules
```text
local event or send:  C = C + 1
send:                 attach C to the message
receive (t):          C = max(C, t) + 1

guarantee: a → b  implies  L(a) < L(b)
NOT:       L(a) < L(b) implies a → b
total order: sort by (L, node_id)
```

???
One counter per process. Increment on every event and jump forward when a message carries a bigger number. The guarantee only goes one way: a smaller timestamp does not prove the event came first.

---

<!-- layout: diagram -->
# Lamport trace
```mermaid
sequenceDiagram
    participant A
    participant B
    participant C
    A->>B: a2 send m1, L=2
    Note over A: a3 local, L=3
    Note over B: b2 receive, max(1,2)+1 = 3
    B->>C: b3 send m2, L=4
    Note over C: c2 receive, max(1,4)+1 = 5
```
a3 = 3 and b3 = 4, yet they are concurrent.

???
Follow the numbers. Each receive jumps to one more than the larger of the local and incoming values. But look at a3 and b3. A smaller Lamport time, no causal link. Lamport clocks cannot detect concurrency.

---

<!-- layout: code -->
# Vector clock rules
```text
event at process i:   V[i] = V[i] + 1
send:                 attach the whole vector
receive W:            V[k] = max(V[k], W[k]) for all k
                      then V[i] = V[i] + 1

a → b  iff  V(a) ≤ V(b) entrywise and V(a) ≠ V(b)
otherwise, if neither dominates:  a ∥ b
```

???
A vector clock keeps one counter per process. On receive, take the element-wise maximum, then bump your own entry. The comparison is an if and only if, so vectors detect causality exactly.

---

<!-- layout: bullets -->
# Same trace, as vectors [A, B, C]
- a2 = `[2,0,0]`, c2 = `[2,3,2]`: dominated, so **a2 → c2**
- a3 = `[3,0,0]`, b3 = `[2,3,0]`: neither dominates, **concurrent**
- b2 = max(`[0,1,0]`, `[2,0,0]`) then +1 for B = `[2,2,0]`

???
Now the concurrency is visible. a3 has a bigger A entry, b3 has a bigger B entry, so neither came first. And a2 reaching c2 through two messages shows up as every entry being less than or equal.

---

<!-- layout: anim -->
# Vectors filling in

```anim
{
  "type": "table",
  "title": "Vector clocks, [A, B, C]",
  "columns": ["Process", "Vector"],
  "frames": [
    {"rows": [["A", "[0,0,0]"], ["B", "[0,0,0]"], ["C", "[0,0,0]"]], "caption": "All vectors start at zero."},
    {"rows": [["A", "[2,0,0]"], ["B", "[0,1,0]"], ["C", "[0,0,1]"]], "highlight": [[0, 1]], "caption": "After local events, A sends m1 at [2,0,0]."},
    {"rows": [["A", "[3,0,0]"], ["B", "[2,2,0]"], ["C", "[0,0,1]"]], "highlight": [[1, 1]], "caption": "B merges m1 and increments: [2,2,0]."},
    {"rows": [["A", "[3,0,0]"], ["B", "[2,3,0]"], ["C", "[2,3,2]"]], "highlight": [[2, 1]], "caption": "B sends m2; C merges and increments: [2,3,2]."},
    {"rows": [["A", "[3,0,0]"], ["B", "[2,3,0]"], ["C", "[2,3,2]"]], "highlightRows": [0, 1], "caption": "a3 and b3 each win one entry: concurrent."}
  ]
}
```

Each receive takes the entrywise maximum, then bumps its own entry.

???
All three vectors start at zero. A does two events and sends m1 carrying two, zero, zero. B merges that and bumps its own entry, then sends m2, and C merges and bumps to two, three, two. At the end, a3 and b3 each have one larger entry, so neither dominates and they are concurrent.

---

<!-- layout: compare -->
# Lamport versus vector
## Lamport
- One integer per event
- Order consistent with causality
- Cannot detect concurrency
## Vector
- One entry per participant
- Detects causality and concurrency exactly
- Size grows with participants

???
Use Lamport when you need an order that never contradicts causality, such as a tie-break. Use vectors when you must know that two updates were concurrent, for example to keep both versions of a key instead of dropping one.

---

<!-- layout: bullets -->
# Hybrid logical clocks
- Timestamp is **(l, c)**: max physical time seen, plus a counter
- Respects causality like Lamport
- Stays within clock skew of real time
- Fits in **64 bits**, replaces a plain timestamp

???
Hybrid logical clocks combine both worlds. The l part tracks the largest physical time the node has heard of, the counter breaks ties. You get causal order and timestamps that still mean roughly what time it was.

---

<!-- layout: bullets -->
# Bounded uncertainty: the TrueTime idea
- Clock API returns an interval, not a point
- Uncertainty of a few ms with GPS and atomic clocks
- **Commit wait** sleeps out the uncertainty before visibility
- Needs special hardware; most systems cannot do this

???
Spanner's approach is to make clock error explicit and wait it out. That gives real-time ordering across data centres at the cost of a few milliseconds per commit and dedicated time hardware.

---

<!-- layout: numbers -->
# Worked example: chat replies above questions
- **300 ms** between question and reply
- **2 s** worst-case server drift (illustrative)
- **Any reply within 2 s** can sort above its question

???
Sorting chat messages by server timestamps misorders replies whenever the reply's server is behind by more than the gap. The fixes are a per-room sequencer, Lamport clocks, or hybrid logical clocks. For low per-room write rates, a sequencer is simplest.

---

<!-- layout: bullets -->
# Choose the weakest ordering you need
- No order needed: plain timestamps for display
- Total order in one partition: **single sequencer**
- Causal order without a leader: **Lamport or HLC**
- Detect conflicts: **version vectors**

???
Start by naming the ordering requirement, then choose the cheapest mechanism. Most problems need causal order or a total order within a partition, not global real-time order.

---

<!-- layout: quiz -->
# V(x) = [3,1,0] and V(y) = [2,2,0]. What is true?
- x happened before y
- y happened before x
- x and y are concurrent (correct)
- They are the same event

???
x has the bigger first entry, y has the bigger second entry. Neither vector dominates, so the events are concurrent.

---

<!-- layout: recap -->
# Recap
- Wall clocks drift and step; skew is not reliably bounded
- Use monotonic clocks for durations
- Lamport: a → b implies L(a) < L(b), not the converse
- Vectors detect causality and concurrency exactly
- HLC: causal order close to real time in 64 bits

???
Clocks are approximate, so order with logic, not timestamps. Next we use these ideas to define consistency models precisely and see what the CAP theorem really says.
