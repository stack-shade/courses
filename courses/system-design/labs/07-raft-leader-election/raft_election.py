#!/usr/bin/env python3
"""Simplified Raft leader election in a discrete-event simulation.

What is modelled (from the Raft paper, section 5.2): terms, follower /
candidate / leader roles, RequestVote with one vote per term, heartbeats
(empty AppendEntries), randomized election timeouts, and "any message with a
higher term makes you a follower". Logs, log-matching vote checks and
PreVote are left out.

Times are simulated milliseconds; nothing sleeps. Same flags and --seed give
the same output.

Scenarios:
  crash      elect a leader, crash it, measure time until a new leader exists
  startup    all nodes start as followers at once, measure the first election
  partition  cut the cluster in two, then heal it; prints a timeline

Usage:
  python3 raft_election.py                          # crash scenario, 1000 trials
  python3 raft_election.py --fixed-timeout 150      # break it: no randomness
  python3 raft_election.py --timeout-min 150 --timeout-max 155
  python3 raft_election.py --scenario partition --partition 2
  python3 raft_election.py --scenario partition --partition 1 --nodes 5
"""
from __future__ import annotations

import argparse
import heapq
import random
import statistics

FOLLOWER, CANDIDATE, LEADER = "follower", "candidate", "leader"


class Cluster:
    def __init__(self, args, rng: random.Random, log: bool = False):
        self.a = args
        self.rng = rng
        self.n = args.nodes
        self.term = [0] * self.n
        self.voted_for: list[int | None] = [None] * self.n
        self.role = [FOLLOWER] * self.n
        self.votes = [0] * self.n
        self.timer_gen = [0] * self.n
        self.up = [True] * self.n
        self.group = [0] * self.n          # nodes talk only inside the same group
        self.events: list = []
        self.seq = 0
        self.now = 0.0
        self.elections_started = 0
        self.log_on = log
        self.lines: list[str] = []
        self.fixed_active = args.scenario != "crash"  # crash: the first, healthy election is always randomized

    # ---- plumbing -------------------------------------------------------
    def push(self, t: float, kind: str, *data) -> None:
        self.seq += 1
        heapq.heappush(self.events, (t, self.seq, kind, data))

    def log(self, msg: str) -> None:
        if self.log_on:
            self.lines.append(f"{self.now:8.1f} ms  {msg}")

    def timeout_ms(self) -> float:
        if self.a.fixed_timeout and self.fixed_active:
            return float(self.a.fixed_timeout)
        return self.rng.uniform(self.a.timeout_min, self.a.timeout_max)

    def reset_timer(self, i: int) -> None:
        self.timer_gen[i] += 1
        self.push(self.now + self.timeout_ms(), "timeout", i, self.timer_gen[i])

    def send(self, src: int, dst: int, kind: str, *data) -> None:
        if self.group[src] != self.group[dst]:
            return  # dropped by the partition
        delay = self.rng.uniform(self.a.delay_min, self.a.delay_max)
        self.push(self.now + delay, kind, src, dst, *data)

    def leaders(self) -> list[int]:
        return [i for i in range(self.n) if self.up[i] and self.role[i] == LEADER]

    # ---- Raft rules -----------------------------------------------------
    def step_down(self, i: int, term: int) -> None:
        if self.role[i] == LEADER:
            self.log(f"node {i} sees term {term} > {self.term[i]}: leader steps down")
        self.term[i] = term
        self.voted_for[i] = None
        self.role[i] = FOLLOWER
        self.reset_timer(i)

    def on_timeout(self, i: int, gen: int) -> None:
        if not self.up[i] or gen != self.timer_gen[i] or self.role[i] == LEADER:
            return
        self.term[i] += 1
        self.role[i] = CANDIDATE
        self.voted_for[i] = i
        self.votes[i] = 1
        self.elections_started += 1
        self.log(f"node {i} times out, starts election for term {self.term[i]}")
        self.reset_timer(i)
        for j in range(self.n):
            if j != i:
                self.send(i, j, "vote_req", self.term[i])

    def on_vote_req(self, src: int, dst: int, term: int) -> None:
        if term > self.term[dst]:
            self.step_down(dst, term)
        granted = term == self.term[dst] and self.voted_for[dst] in (None, src)
        if granted:
            self.voted_for[dst] = src
            self.reset_timer(dst)
        self.send(dst, src, "vote_resp", self.term[dst], granted)

    def on_vote_resp(self, src: int, dst: int, term: int, granted: bool) -> None:
        if term > self.term[dst]:
            self.step_down(dst, term)
            return
        if self.role[dst] != CANDIDATE or term != self.term[dst] or not granted:
            return
        self.votes[dst] += 1
        if self.votes[dst] > self.n // 2:
            self.role[dst] = LEADER
            self.log(f"node {dst} wins term {term} with {self.votes[dst]}/{self.n} votes: LEADER")
            self.heartbeat(dst, self.term[dst])

    def heartbeat(self, i: int, term: int) -> None:
        if not self.up[i] or self.role[i] != LEADER or self.term[i] != term:
            return
        for j in range(self.n):
            if j != i:
                self.send(i, j, "append", term)
        self.push(self.now + self.a.heartbeat, "hb_tick", i, term)

    def on_append(self, src: int, dst: int, term: int) -> None:
        if term < self.term[dst]:
            self.send(dst, src, "append_resp", self.term[dst])
            return
        if term > self.term[dst] or self.role[dst] != FOLLOWER:
            if self.role[dst] == LEADER:
                self.log(f"node {dst} hears leader {src} of term {term}: steps down")
            self.term[dst] = term
            self.role[dst] = FOLLOWER
        self.reset_timer(dst)

    def on_append_resp(self, src: int, dst: int, term: int) -> None:
        if term > self.term[dst]:
            self.step_down(dst, term)

    # ---- driver ---------------------------------------------------------
    def run_until(self, t_end: float, stop_when_leader_after: float | None = None) -> float | None:
        """Process events up to t_end. Optionally stop at the first time after
        `stop_when_leader_after` that some live node is leader; return that time."""
        while self.events and self.events[0][0] <= t_end:
            t, _, kind, data = heapq.heappop(self.events)
            self.now = t
            if kind == "timeout":
                self.on_timeout(*data)
            elif kind == "hb_tick":
                self.heartbeat(*data)
            else:
                src, dst = data[0], data[1]
                if not self.up[dst] or not self.up[src] or self.group[src] != self.group[dst]:
                    continue
                getattr(self, "on_" + kind)(*data)
            if stop_when_leader_after is not None and t >= stop_when_leader_after and self.leaders():
                return t
        self.now = t_end
        return None

    def start(self) -> None:
        for i in range(self.n):
            self.reset_timer(i)


def crash_or_startup(args) -> None:
    rng = random.Random(args.seed)
    times, elections, no_leader, stuck_elections = [], [], 0, []
    for _ in range(args.trials):
        c = Cluster(args, rng)
        c.start()
        if args.scenario == "startup":
            t0 = 0.0
        else:
            first = c.run_until(5000, stop_when_leader_after=0)
            if first is None:
                no_leader += 1
                continue
            c.run_until(first + 1000)  # let heartbeats settle
            leader = c.leaders()[0]
            c.up[leader] = False
            c.fixed_active = True
            t0 = c.now
        c.elections_started = 0
        t = c.run_until(t0 + args.horizon, stop_when_leader_after=t0)
        if t is None:
            no_leader += 1
            stuck_elections.append(c.elections_started)
        else:
            times.append(t - t0)
            elections.append(c.elections_started)

    tmode = f"fixed {args.fixed_timeout} ms" if args.fixed_timeout else f"random {args.timeout_min}-{args.timeout_max} ms"
    print(f"scenario={args.scenario}  nodes={args.nodes}  election timeout={tmode}  "
          f"network delay={args.delay_min}-{args.delay_max} ms  heartbeat={args.heartbeat} ms  trials={args.trials}")
    print()
    if times:
        q = statistics.quantiles(times, n=100)
        split = sum(1 for e in elections if e > 1)
        print(f"{'time to new leader (ms)':<34} p50={q[49]:7.1f}  p90={q[89]:7.1f}  p99={q[98]:7.1f}  max={max(times):7.1f}")
        print(f"{'elections needed per trial':<34} mean={statistics.mean(elections):.2f}  max={max(elections)}")
        print(f"{'trials with a split vote':<34} {split}/{len(times)} ({split / len(times):.1%})")
    print(f"{'trials with no leader after':<34} {args.horizon:.0f} ms: {no_leader}/{args.trials}")
    if stuck_elections:
        print(f"{'elections started in those trials':<34} mean={statistics.mean(stuck_elections):.0f} (every one a split vote)")
    if times:
        print()
        print("elections needed   trials")
        for k in sorted(set(elections))[:8]:
            cnt = elections.count(k)
            print(f"{k:>16}   {cnt:>6}  {'#' * max(1, round(cnt / len(times) * 50))}")


def partition(args) -> None:
    rng = random.Random(args.seed)
    c = Cluster(args, rng, log=True)
    c.start()
    first = c.run_until(5000, stop_when_leader_after=0)
    if first is None:
        print("no initial leader")
        return
    c.run_until(first + 500)
    leader = c.leaders()[0]
    others = [i for i in range(c.n) if i != leader]
    side_a = [leader] + others[: args.partition - 1]
    side_b = [i for i in range(c.n) if i not in side_a]
    t_cut = c.now
    for i in side_b:
        c.group[i] = 1
    c.log(f"PARTITION: {side_a} (old leader {leader}) | {side_b}")
    c.run_until(t_cut + args.partition_ms)
    c.log(f"terms before heal: " + ", ".join(f"n{i}=t{c.term[i]}({c.role[i][0].upper()})" for i in range(c.n)))
    for i in range(c.n):
        c.group[i] = 0
    c.log("HEAL: all nodes can talk again")
    c.run_until(c.now + 1000)
    c.log(f"final: " + ", ".join(f"n{i}=t{c.term[i]}({c.role[i][0].upper()})" for i in range(c.n)))
    print(f"scenario=partition  nodes={c.n}  side with old leader={len(side_a)} node(s)  "
          f"partition lasts {args.partition_ms:.0f} ms  (F=follower C=candidate L=leader)")
    print()
    shown = c.lines
    if len(shown) > args.max_lines:
        keep = args.max_lines // 2
        shown = shown[:keep] + [f"           ... {len(shown) - 2 * keep} lines omitted ..."] + shown[-keep:]
    print("\n".join(shown))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", choices=["crash", "startup", "partition"], default="crash")
    ap.add_argument("--nodes", type=int, default=5)
    ap.add_argument("--timeout-min", type=float, default=150.0, help="election timeout lower bound, ms")
    ap.add_argument("--timeout-max", type=float, default=300.0, help="election timeout upper bound, ms")
    ap.add_argument("--fixed-timeout", type=float, default=None, help="use the same timeout every time (break it)")
    ap.add_argument("--delay-min", type=float, default=2.0, help="one-way network delay lower bound, ms")
    ap.add_argument("--delay-max", type=float, default=10.0, help="one-way network delay upper bound, ms")
    ap.add_argument("--heartbeat", type=float, default=50.0, help="leader heartbeat interval, ms")
    ap.add_argument("--trials", type=int, default=1000)
    ap.add_argument("--horizon", type=float, default=10000.0, help="give up waiting for a leader after this many ms")
    ap.add_argument("--partition", type=int, default=2, help="size of the side that keeps the old leader")
    ap.add_argument("--partition-ms", type=float, default=1000.0, help="how long the partition lasts")
    ap.add_argument("--max-lines", type=int, default=24, help="timeline lines to print in partition mode")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    if args.scenario == "partition":
        partition(args)
    else:
        crash_or_startup(args)


if __name__ == "__main__":
    main()
