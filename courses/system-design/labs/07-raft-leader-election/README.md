---
title: "Raft leader election"
slug: "07-raft-leader-election"
number: 7
afterLesson: "19-consensus-and-coordination"
summary: "Simulate Raft's leader election to measure failover time and split votes, then break it with fixed timeouts, a slow network and partitions."
estimatedMinutes: 45
status: "review"
---

## Goal

Raft elects a leader with a simple rule: if a follower hears nothing from a leader for a random time, it asks everyone for votes, and whoever gets a majority wins. The randomness is not decoration. In this lab you measure what it buys. You will:

- measure how long a 5-node cluster takes to elect a new leader after the old one crashes;
- count split votes (elections where nobody wins) and see how often they happen;
- remove the randomness and watch elections fail forever;
- slow the network down and see why Raft needs network delay to be much smaller than the election timeout;
- partition the cluster and watch a stale leader keep its title in a minority, then step down when it sees a higher term.

This lab goes with [Consensus and coordination](../../lessons/19-consensus-and-coordination/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/system-design/labs/07-raft-leader-election
python3 raft_election.py --help
```

What `raft_election.py` models, following section 5.2 of the Raft paper:

- Each node has a **term** number and a role: follower, candidate or leader.
- A follower that hears nothing for its **election timeout** (random, 150 to 300 ms by default) becomes a candidate. It increments its term, votes for itself and sends RequestVote to every other node.
- A node grants at most one vote per term, first come first served.
- A candidate with votes from a majority (3 of 5) becomes leader and sends heartbeats every 50 ms. Each heartbeat resets the followers' timers.
- Any node that sees a higher term in any message adopts it and becomes a follower.
- One-way network delay is random, 2 to 10 ms.

Left out for clarity: logs, the "candidate's log must be up to date" vote check, and the PreVote extension. Times are simulated milliseconds and the run is deterministic for a given `--seed`.

```mermaid
stateDiagram-v2
    [*] --> Follower
    Follower --> Candidate: election timeout
    Candidate --> Candidate: split vote, timeout again
    Candidate --> Leader: votes from a majority
    Candidate --> Follower: sees leader or higher term
    Leader --> Follower: sees higher term
```

## Steps

1. **Crash the leader and time the failover.** Each trial elects a leader, lets it run for 1 s, crashes it, and measures how long until a new leader exists.

   ```bash
   python3 raft_election.py
   ```

   ```text
   scenario=crash  nodes=5  election timeout=random 150.0-300.0 ms  network delay=2.0-10.0 ms  heartbeat=50.0 ms  trials=1000

   time to new leader (ms)            p50=  143.1  p90=  198.1  p99=  390.1  max=  955.4
   elections needed per trial         mean=1.23  max=11
   trials with a split vote           150/1000 (15.0%)
   trials with no leader after        10000 ms: 0/1000

   elections needed   trials
                  1      850  ##########################################
                  2      100  #####
                  3       34  ##
                  4       12  #
   ```

   The median failover is 143 ms, less than the 150 ms minimum timeout. That is not a bug: each follower's timer started at the last heartbeat it received, which was up to 50 ms before the crash. 85% of failovers need one election. 15% hit at least one split vote, and each split vote costs another timeout, which is why p99 (390 ms) is much larger than p50.

2. **Measure a cold start.** Every node starts as a follower at the same instant.

   ```bash
   python3 raft_election.py --scenario startup
   ```

   ```text
   time to new leader (ms)            p50=  179.6  p90=  216.2  p99=  254.2  max=  430.4
   elections needed per trial         mean=1.22  max=5
   trials with a split vote           195/1000 (19.5%)
   ```

   Split votes are a bit more common here (19.5%) because all timers start together. Random timeouts still separate the nodes in almost every trial.

3. **Compare cluster sizes.**

   ```bash
   python3 raft_election.py --nodes 3
   ```

   ```text
   time to new leader (ms)            p50=  163.3  p90=  242.0  p99=  483.5  max=  663.2
   elections needed per trial         mean=1.18  max=5
   trials with a split vote           84/1000 (8.4%)
   ```

   After a crash, 3-node clusters have 2 survivors competing, so split votes are rarer (8.4% vs 15%). The median is a bit higher because there are fewer timers, so the earliest one fires later on average. The bigger difference is fault tolerance: 3 nodes survive 1 failure, 5 nodes survive 2.

## Break it

1. **Remove the randomness.** Give every node the same 150 ms timeout.

   ```bash
   python3 raft_election.py --scenario startup --fixed-timeout 150 --trials 200
   python3 raft_election.py --fixed-timeout 150 --trials 200
   python3 raft_election.py --timeout-min 150 --timeout-max 155
   ```

   ```text
   scenario=startup ... election timeout=fixed 150.0 ms ...
   trials with no leader after        10000 ms: 200/200
   elections started in those trials  mean=330 (every one a split vote)

   scenario=crash ... election timeout=fixed 150.0 ms ...
   trials with a split vote           26/194 (13.4%)
   trials with no leader after        10000 ms: 6/200
   elections started in those trials  mean=254 (every one a split vote)

   scenario=crash ... election timeout=random 150.0-155.0 ms ...
   time to new leader (ms)            p50=  722.3  p90= 2246.9  p99= 5291.8  max= 7270.3
   elections needed per trial         mean=21.98  max=165
   trials with a split vote           968/999 (96.9%)
   ```

   On a cold start with identical timeouts, all 5 nodes become candidates at the same moment, each votes for itself, nobody gets 3 votes, and all reset to the same timeout again. No trial elected a leader in 10 s. After a crash, the followers' timers were reset by heartbeats that arrived at slightly different times, so network jitter accidentally separates them and most trials still succeed. Do not rely on that: 3% of trials livelocked for the full 10 s. A 5 ms random window is almost as bad: 97% of failovers hit split votes and p50 rises from 143 ms to 722 ms.

2. **Slow the network down.** Raft needs broadcast time much smaller than the election timeout. Make one-way delay 20 to 80 ms.

   ```bash
   python3 raft_election.py --delay-min 20 --delay-max 80
   ```

   ```text
   time to new leader (ms)            p50=  279.6  p90=  695.4  p99= 1310.9  max= 1696.7
   elections needed per trial         mean=3.76  max=23
   trials with a split vote           756/1000 (75.6%)
   ```

   A vote request now takes up to 80 ms to arrive. Before it does, other nodes time out and start their own elections. Split votes rise from 15% to 76% and p99 failover passes 1.3 s. If your nodes span regions with 80 ms round trips, raise the election timeout well above that.

3. **Partition the cluster.** Cut the old leader and one follower off from the other three for 1 s, then heal.

   ```bash
   python3 raft_election.py --scenario partition --partition 2
   ```

   ```text
   scenario=partition  nodes=5  side with old leader=2 node(s)  partition lasts 1000 ms  (F=follower C=candidate L=leader)

      168.6 ms  node 3 wins term 1 with 3/5 votes: LEADER
      668.6 ms  PARTITION: [3, 0] (old leader 3) | [1, 2, 4]
      796.1 ms  node 2 times out, starts election for term 2
      800.3 ms  node 1 times out, starts election for term 2
     1011.9 ms  node 4 times out, starts election for term 3
     1021.6 ms  node 4 wins term 3 with 3/5 votes: LEADER
     1668.6 ms  terms before heal: n0=t1(F), n1=t3(F), n2=t3(F), n3=t1(L), n4=t3(L)
     1668.6 ms  HEAL: all nodes can talk again
     1681.4 ms  node 3 hears leader 4 of term 3: steps down
   ```

   For 1 s there are two nodes that call themselves leader: node 3 in term 1 and node 4 in term 3. Only node 4 can reach a majority, so only node 4 could commit writes. Term 2 was a split vote between nodes 1 and 2. On heal, node 3 sees term 3 and steps down at once.

   Now isolate a single follower instead:

   ```bash
   python3 raft_election.py --scenario partition --partition 4
   ```

   ```text
      668.6 ms  PARTITION: [3, 0, 1, 2] (old leader 3) | [4]
      812.4 ms  node 4 times out, starts election for term 2
     1022.3 ms  node 4 times out, starts election for term 3
     1196.5 ms  node 4 times out, starts election for term 4
     1494.2 ms  node 4 times out, starts election for term 5
     1668.6 ms  terms before heal: n0=t1(F), n1=t1(F), n2=t1(F), n3=t1(L), n4=t5(C)
     1668.6 ms  HEAL: all nodes can talk again
     1698.5 ms  node 3 sees term 6 > 1: leader steps down
     1705.1 ms  node 4 wins term 6 with 3/5 votes: LEADER
   ```

   The isolated node can never win, but it keeps raising its term. When it rejoins, its higher term forces a healthy leader to step down, and the cluster has a short leaderless gap for no good reason.

## Questions

1. Why does Raft use a random election timeout instead of a fixed one?
2. In step 1, why is the median failover time below the minimum election timeout?
3. During the 2-node partition there are two leaders. Why is this safe in Raft?
4. What goes wrong when one-way network delay approaches the election timeout, and how would you set timeouts for a cluster spread across regions?
5. In the single-node partition, the isolated node causes a needless leader change on heal. Which Raft extension prevents that, and how? In real Raft, could node 4 actually win term 6?

## Solution notes

1. Elections fail when several candidates split the votes. Candidates that start at the same moment split the votes every time, and with fixed timeouts they restart at the same moment too, which can repeat forever (livelock). A random timeout makes it likely that one node times out first and collects a majority before anyone else starts. The Raft paper reports the same finding from its own experiments and recommends a timeout range wide enough that collisions are rare.
2. Followers reset their timers on every heartbeat. When the leader crashes, the last heartbeat arrived up to 50 ms earlier, so a follower whose timer was already part-way through fires sooner than 150 ms after the crash.
3. A leader can only commit an entry after a majority stores it. The 2-node side can never reach 3 of 5, so old leader 3 cannot commit anything. Clients writing to it time out. Reads served only from node 3's local state could be stale, which is why Raft implementations use a read index or leader leases before answering reads.
4. Vote requests take so long that other nodes time out before the request arrives, start their own elections, and split the votes. The paper's timing requirement is broadcastTime ≪ electionTimeout ≪ MTBF. For cross-region clusters, measure round-trip time and set the timeout to many times the p99 round trip, for example 10x. Accept slower failover in return for fewer spurious elections.
5. PreVote (described in Diego Ongaro's PhD thesis, section 9.6). A node first asks "would you vote for me?" without raising its term, and it only starts a real election if a majority says yes. Nodes that still hear from a leader say no, so an isolated node never inflates its term. In real Raft, node 4 could not win term 6: its log is missing the entries committed while it was cut off, and voters reject candidates with an out-of-date log. It would still force a step-down and a new election, which PreVote avoids.

Further reading:

- [In Search of an Understandable Consensus Algorithm (Raft paper)](https://raft.github.io/raft.pdf): section 5.2 covers leader election and section 9.3 measures election timing.
- [Raft website and visualisation](https://raft.github.io/): lists implementations and links to the thesis.
