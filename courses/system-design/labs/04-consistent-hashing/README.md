---
title: "Consistent hashing and rebalancing"
slug: "04-consistent-hashing"
number: 4
afterLesson: "10-partitioning-and-sharding"
summary: "Measure key movement and load balance for modulo hashing, a consistent hashing ring with and without virtual nodes, and rendezvous hashing."
estimatedMinutes: 35
status: "review"
---

## Goal

When you add or remove a node in a partitioned store, some keys must move. Moving data costs network, disk and cache warmth, so the placement scheme should move as few keys as possible while keeping load even. In this lab you measure both properties for four schemes:

- **modulo**: `node = hash(key) % N`;
- **ring**: a consistent hashing ring with one point per node;
- **ring-vnodes**: the same ring with many virtual nodes (points) per physical node;
- **rendezvous**: highest random weight hashing, where each key goes to the node with the highest `hash(node, key)`.

The best possible result when going from N to N+1 nodes is that exactly 1/(N+1) of keys move, all to the new node. You will see which schemes reach that bound and what the ring without virtual nodes gets wrong.

It follows [Partitioning and sharding](../../lessons/10-partitioning-and-sharding/index.md).

```mermaid
flowchart LR
    K["key"] --> H["hash(key)"]
    H --> R["Position on ring"]
    R --> W["Walk clockwise"]
    W --> V["First virtual node"]
    V --> P["Physical node that owns it"]
```

With virtual nodes, each physical node owns many small arcs of the ring instead of one large arc. That is what evens out the load and spreads a departing node's keys across many survivors.

## Setup

You need Python 3.10 or newer. The lab uses the standard library only, so there is nothing to install.

```bash
cd courses/system-design/labs/04-consistent-hashing
python3 ring.py --help
```

Defaults: 10 nodes, 100,000 keys, 100 virtual nodes per node. Hashes use BLAKE2b truncated to 64 bits, because Python's built-in `hash()` changes between processes. Two metrics describe balance:

- `max/mean`: keys on the busiest node divided by the average. 1.00 is perfect. 1.24 means the busiest node holds 24% more than its share, so you must size every node for that.
- `CV` (coefficient of variation): standard deviation divided by mean, across nodes.

## Steps

1. **Add one node to a 10-node cluster.**

   ```bash
   python3 ring.py
   ```

   Expected output (real run):

   ```text
   100,000 keys, add node-10 (10 -> 11 nodes), vnodes=100
   Minimum possible movement: 9.1% of keys

   strategy       max/mean     CV    moved  vs ideal  max/mean after
   modulo             1.02   0.01    90.9%     10.0x            1.03
   ring               3.04   0.89     0.5%      0.1x            3.34
   ring-vnodes        1.24   0.13     9.2%      1.0x            1.24
   rendezvous         1.02   0.01     9.2%      1.0x            1.02
   ```

   Modulo balances perfectly but moves 91% of keys: changing N changes `hash % N` for almost every key. In a cache that means a near-total miss storm. In a database it means copying almost all data. `ring-vnodes` and `rendezvous` move the minimum. The plain ring moves only 0.5%, which looks great until you read its balance: the busiest node holds 3× its share, and the new node took almost nothing. Low movement from a bad placement is not a win.

2. **Remove a node instead.**

   ```bash
   python3 ring.py --change remove
   ```

   Expected output (real run):

   ```text
   100,000 keys, remove node-3 (10 -> 9 nodes), vnodes=100
   Minimum possible movement: 10.0% of keys

   strategy       max/mean     CV    moved  vs ideal  max/mean after
   modulo             1.02   0.01    90.1%      9.0x            1.01
   ring               3.04   0.89     1.4%      0.1x            2.73
   ring-vnodes        1.24   0.13     9.9%      1.0x            1.21
   rendezvous         1.02   0.01     9.9%      1.0x            1.01
   ```

   When a node leaves, its keys must go somewhere, so the minimum is its share (about 10%). The ring schemes and rendezvous move only those keys. Modulo reshuffles 90% again.

3. **Sweep the number of virtual nodes.**

   ```bash
   python3 ring.py --vnodes-sweep
   ```

   Expected output (real run):

   ```text
   Balance on a ring with 10 nodes and 100,000 keys
    vnodes/node  max/mean      CV  moved on add
              1      3.04    0.89          0.5%
              2      2.51    0.77         16.4%
              5      1.25    0.15          5.3%
             10      1.43    0.31          6.9%
             50      1.15    0.09          9.2%
            100      1.24    0.13          9.2%
            200      1.12    0.07          9.4%
            500      1.05    0.03          9.8%
   ```

   More points per node means more, smaller arcs, so each node's total share gets closer to the average. The trend is noisy (10 is worse than 5 here) because the result depends on where a few hash values land. Roughly, the spread shrinks with the square root of the number of points, so going from 100 to 500 helps less than going from 1 to 10. The cost is a larger ring to store and search: 10 nodes × 500 points is still tiny, but metadata for thousands of nodes adds up.

## Break it

1. **See where a failed node's keys go without virtual nodes.**

   ```bash
   python3 ring.py --strategy ring --change remove --show-nodes
   ```

   Expected output (abridged):

   ```text
       node-3      1,376 ->       0
       node-7      5,899 ->   7,275  ##################
       node-9     30,356 ->  30,356  ###########################################################################
   ```

   Every key from node-3 went to node-7, its single clockwise neighbor. No other node changed. If node-3 had been a large node, node-7 would have received its entire load at once, which can trigger a cascading failure: node-7 overloads, fails, and passes double load to its own neighbor. Also notice node-9 holding 30% of all keys with one point per node.

2. **The same failure with virtual nodes.**

   ```bash
   python3 ring.py --strategy ring-vnodes --change remove --show-nodes
   ```

   Expected output (abridged):

   ```text
       node-0      7,726 ->   8,473  #####################
       node-1      8,645 ->  10,334  #########################
       node-3      9,887 ->       0
       node-7     10,692 ->  12,770  ###############################
       node-9     12,386 ->  13,399  #################################
   ```

   Node-3's 9,887 keys spread across all nine survivors, each taking a few hundred to about two thousand. Recovery traffic also spreads, so re-replication finishes faster and no single node takes the hit.

3. **Give one node more capacity.** Real fleets are rarely uniform. Weighted virtual nodes give a bigger machine more points.

   ```bash
   python3 ring.py --strategy ring-vnodes --big-node 3 --show-nodes
   ```

   Expected output (abridged):

   ```text
   ring-vnodes        2.33   0.45     8.0%      0.9x            2.32
       node-0     23,304 ->  21,125  ####################################################
       node-1      7,909 ->   7,749  ###################
       node-10         0 ->   8,020  ####################
   ```

   Node-0 has 300 points and holds about 2.9× a normal node's keys. Here `max/mean` looks bad, but it is intended: the metric assumes equal nodes. Weighting is how you move load in steps when hardware differs, or drain a node gradually by lowering its weight before removal.

## Questions

1. Why does modulo hashing move about N/(N+1) of keys when you add a node?
2. The plain ring moved only 0.5% of keys when a node joined. Why is that bad news, not good news?
3. With 100 virtual nodes the busiest node holds 24% more than average. How does that change capacity planning?
4. Rendezvous hashing balanced perfectly and moved the minimum. Why do many systems still use a ring?
5. Why does the script use BLAKE2b instead of Python's `hash()`?

## Solution notes

1. A key stays put only if `hash % N == hash % (N+1)`. For uniformly spread hashes that is true for about 1/(N+1) of keys, so about N/(N+1) move. With 10 → 11 nodes, that is 10/11 ≈ 91%, which matches the run.
2. Movement equals the share the new node takes. With one point per node, the new node landed on a small arc and took 0.5% of keys, while one old node still holds 30%. The cluster stays badly unbalanced after you paid to add capacity.
3. You size every node for the busiest node's share, so the fleet runs about 1/1.24 ≈ 81% as full as it could on average. More virtual nodes, weighted points, or a placement layer that assigns many small fixed partitions to nodes (the approach many databases use) reduces that waste.
4. Rendezvous computes a hash for every node on every lookup, which is O(N) per key. That is fine for tens of nodes and expensive for thousands, though tree-based variants exist. A ring lookup is a binary search, O(log of points). A ring also makes "the next K nodes clockwise" a natural replica set, which Dynamo-style stores use for replication.
5. Python randomizes `hash()` for strings per process (hash randomization, a defense against hash-flooding attacks). Two processes would place the same key on different nodes. Any placement function shared between machines must be a stable, documented hash.

Sources behind this lab: Karger et al., [Consistent Hashing and Random Trees (STOC 1997)](https://dl.acm.org/doi/10.1145/258533.258660) for the original ring; DeCandia et al., [Dynamo: Amazon's Highly Available Key-value Store (SOSP 2007)](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) for virtual nodes and preference lists in practice; and Thaler and Ravishankar, [Using Name-Based Mappings to Increase Hit Rates (IEEE/ACM ToN 1998)](https://doi.org/10.1109/90.663936) for rendezvous hashing.
