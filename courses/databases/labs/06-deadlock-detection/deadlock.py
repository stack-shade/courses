#!/usr/bin/env python3
"""Lab 06: deadlock detection.

A lock manager with shared (S) and exclusive (X) row locks, FIFO wait queues
and a wait-for graph. Transactions run one operation per tick. A detector looks
for cycles in the wait-for graph and aborts a victim, or a timeout aborts any
transaction that waits too long.
"""
import argparse
import random
from collections import deque

COMPAT = {("S", "S")}


def compatible(a, b):
    return (a, b) in COMPAT


# --------------------------------------------------------------- lock manager
class Lock:
    def __init__(self):
        self.holders = {}        # txn name -> mode
        self.queue = deque()     # (txn name, mode) waiting, FIFO


class LockManager:
    def __init__(self):
        self.locks = {}

    def _grantable(self, lock, txn, mode, ignore_queue=False):
        for other, held in lock.holders.items():
            if other != txn and not compatible(mode, held):
                return False
        if ignore_queue:
            return True
        # FIFO: a new request may not jump over incompatible waiters
        for other, want in lock.queue:
            if other != txn and not compatible(mode, want):
                return False
        return True

    def acquire(self, txn, res, mode):
        """Return True if granted now, False if txn must wait."""
        lock = self.locks.setdefault(res, Lock())
        held = lock.holders.get(txn)
        if held == "X" or held == mode:
            return True
        upgrade = held == "S" and mode == "X"
        if self._grantable(lock, txn, mode, ignore_queue=upgrade):
            lock.holders[txn] = mode
            return True
        if upgrade:
            lock.queue.appendleft((txn, mode))   # upgrades wait at the front
        else:
            lock.queue.append((txn, mode))
        return False

    def release_all(self, txn):
        """Release every lock and queued request of txn. Return txns that were granted."""
        granted = []
        for res, lock in self.locks.items():
            lock.holders.pop(txn, None)
            lock.queue = deque((t, m) for t, m in lock.queue if t != txn)
            while lock.queue:
                t, m = lock.queue[0]
                if not self._grantable(lock, t, m, ignore_queue=True):
                    break
                lock.queue.popleft()
                lock.holders[t] = m
                granted.append((t, res, m))
        return granted

    def held_by(self, txn):
        return [r for r, l in self.locks.items() if txn in l.holders]

    def wait_for_graph(self):
        """Edges waiter -> txn it waits for (incompatible holders and earlier waiters)."""
        edges = {}
        for res, lock in self.locks.items():
            ahead = []
            for t, m in lock.queue:
                for h, hm in lock.holders.items():
                    if h != t and not compatible(m, hm):
                        edges.setdefault(t, set()).add(h)
                for a, am in ahead:
                    if a != t and not compatible(m, am):
                        edges.setdefault(t, set()).add(a)
                ahead.append((t, m))
        return edges


def find_cycle(edges):
    """Return one cycle as a list of txn names, or None. Iterative DFS with colours."""
    colour = {}
    for start in sorted(edges):
        if colour.get(start):
            continue
        stack = [(start, iter(sorted(edges.get(start, ()))))]
        path = [start]
        colour[start] = 1
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                colour[node] = 2
                stack.pop()
                path.pop()
            elif colour.get(nxt) == 1:
                return path[path.index(nxt):]
            elif not colour.get(nxt):
                colour[nxt] = 1
                path.append(nxt)
                stack.append((nxt, iter(sorted(edges.get(nxt, ())))))
    return None


# ----------------------------------------------------------------- simulator
class Txn:
    def __init__(self, name, ops, born):
        self.name, self.ops, self.born = name, ops, born
        self.pc = 0              # next op index
        self.waiting = None      # (res, mode) while blocked
        self.waited = 0
        self.ready_at = 0        # restart delay after an abort
        self.aborts = 0
        self.done = False


class Sim:
    def __init__(self, policy="graph", victim="youngest", timeout=5, seed=1, trace=False):
        self.lm = LockManager()
        self.policy, self.victim_rule, self.timeout = policy, victim, timeout
        self.rng = random.Random(seed)
        self.trace = trace
        self.tick = 0
        self.stats = dict(commits=0, deadlocks=0, aborts=0, false_aborts=0, wasted_ops=0,
                          wait_ticks=0, max_aborts=0)
        self.log = []

    def say(self, who, text):
        if self.trace:
            self.log.append((self.tick, who, text))

    def choose_victim(self, cycle, txns):
        members = [txns[n] for n in cycle]
        if self.victim_rule == "youngest":
            return max(members, key=lambda t: t.born)
        if self.victim_rule == "oldest":
            return min(members, key=lambda t: t.born)
        return min(members, key=lambda t: (len(self.lm.held_by(t.name)), -t.born))  # fewest locks

    def abort(self, t, why):
        self.stats["aborts"] += 1
        self.stats["wasted_ops"] += t.pc
        t.aborts += 1
        self.stats["max_aborts"] = max(self.stats["max_aborts"], t.aborts)
        self.say(t.name, "ABORT ({}), releases {}".format(why, ",".join(sorted(self.lm.held_by(t.name))) or "-"))
        self.wake(self.lm.release_all(t.name))
        t.pc, t.waiting, t.waited = 0, None, 0
        t.ready_at = self.tick + 1 + self.rng.randint(0, 2)   # small random back-off, then restart

    def wake(self, granted):
        for name, res, mode in granted:
            t = self.txns[name]
            t.waiting, t.waited = None, 0
            t.pc += 1
            self.say(name, "granted {}({})".format(mode, res))

    def step_txn(self, t):
        if t.waiting:
            t.waited += 1
            self.stats["wait_ticks"] += 1
            return
        if t.pc == len(t.ops):
            self.say(t.name, "COMMIT, releases {}".format(",".join(sorted(self.lm.held_by(t.name))) or "-"))
            self.wake(self.lm.release_all(t.name))
            t.done = True
            self.stats["commits"] += 1
            return
        res, mode = t.ops[t.pc]
        if self.lm.acquire(t.name, res, mode):
            t.pc += 1
            self.say(t.name, "lock {}({})".format(mode, res))
        else:
            t.waiting = (res, mode)
            holders = ",".join(sorted(h for h in self.lm.locks[res].holders if h != t.name))
            self.say(t.name, "wait {}({}), held by {}".format(mode, res, holders))

    def detect(self, active):
        if self.policy == "graph":
            while True:
                cycle = find_cycle(self.lm.wait_for_graph())
                if not cycle:
                    return
                self.stats["deadlocks"] += 1
                v = self.choose_victim(cycle, self.txns)
                self.say("detector", "cycle {} -> {}; victim {}".format(
                    " -> ".join(cycle), cycle[0], v.name))
                self.abort(v, "deadlock victim")
        elif self.policy == "timeout":
            for t in active:
                if t.waiting and t.waited >= self.timeout:
                    cyc = find_cycle(self.lm.wait_for_graph())
                    if not cyc or t.name not in cyc:
                        self.stats["false_aborts"] += 1
                    else:
                        self.stats["deadlocks"] += 1
                    self.abort(t, "lock wait timeout after {} ticks".format(t.waited))

    def run(self, programs, mpl=None, max_ticks=20000):
        """programs: list of (name, ops). mpl limits how many run at once."""
        pending = deque(Txn(n, ops, i) for i, (n, ops) in enumerate(programs))
        self.txns = {t.name: t for t in pending}
        active = []
        mpl = mpl or len(programs)
        while (pending or active) and self.tick < max_ticks:
            self.tick += 1
            while pending and len(active) < mpl:
                active.append(pending.popleft())
            runnable = [t for t in active if t.ready_at <= self.tick]
            self.rng.shuffle(runnable)
            for t in runnable:
                if not t.done:
                    self.step_txn(t)
            active = [t for t in active if not t.done]
            self.detect(active)
            if self.policy == "none" and active and all(t.waiting for t in active):
                self.say("system", "every active transaction is waiting: stuck")
                return False
        return not active and not pending


# ----------------------------------------------------------------- workloads
def classic():
    return [("T1", [("A", "X"), ("B", "X")]), ("T2", [("B", "X"), ("A", "X")])]


def upgrade():
    return [("T1", [("A", "S"), ("A", "X")]), ("T2", [("A", "S"), ("A", "X")])]


def three_way():
    return [("T1", [("A", "X"), ("B", "X")]), ("T2", [("B", "X"), ("C", "X")]),
            ("T3", [("C", "X"), ("A", "X")])]


def random_workload(n, rows, seed, ordered=False):
    rng = random.Random(seed)
    progs = []
    for i in range(n):
        keys = rng.sample(range(rows), rng.randint(2, 4))
        if ordered:
            keys.sort()
        ops = [("r%02d" % k, "X" if rng.random() < 0.7 else "S") for k in keys]
        progs.append(("T%d" % (i + 1), ops))
    return progs


def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)).rstrip())
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) if isinstance(c, int) else str(c).ljust(w)
                        for c, w in zip(r, widths)).rstrip())


def show_trace(progs, args):
    sim = Sim(policy=args.policy, victim=args.victim, timeout=args.timeout, seed=args.seed, trace=True)
    ok = sim.run(progs)
    names = [n for n, _ in progs]
    print("Programs:")
    for n, ops in progs:
        print("  {}: {} then COMMIT".format(n, ", ".join("{}({})".format(m, r) for r, m in ops)))
    print("Policy: {}{}\n".format(args.policy, " (victim: %s)" % args.victim if args.policy == "graph"
                                  else " (%d ticks)" % args.timeout if args.policy == "timeout" else ""))
    rows = []
    for tick, who, text in sim.log:
        row = [tick] + [text if who == n else "" for n in names] + [text if who not in names else ""]
        rows.append(row)
    print_table(["tick"] + names + ["detector"], rows)
    if not ok:
        print("\nWait-for graph when stuck:")
        for w, hs in sorted(sim.lm.wait_for_graph().items()):
            print("  {} waits for {}".format(w, ", ".join(sorted(hs))))
        print("Cycle: " + " -> ".join(find_cycle(sim.lm.wait_for_graph()) or ["none"]))
    else:
        print("\nAll transactions committed by tick {}.".format(sim.tick))


def compare(args):
    configs = [
        ("graph, victim youngest", "graph", "youngest", False),
        ("graph, victim oldest", "graph", "oldest", False),
        ("graph, victim fewest locks", "graph", "fewest-locks", False),
        ("timeout 2 ticks", "timeout", "youngest", False),
        ("timeout 20 ticks", "timeout", "youngest", False),
        ("lock rows in sorted order", "graph", "youngest", True),
    ]
    rows = []
    for label, policy, victim, ordered in configs:
        timeout = 2 if "2 ticks" in label else 20
        progs = random_workload(args.txns, args.rows, args.seed, ordered)
        sim = Sim(policy=policy, victim=victim, timeout=timeout, seed=args.seed)
        ok = sim.run(progs, mpl=args.mpl)
        s = sim.stats
        rows.append([label, s["commits"], s["deadlocks"], s["aborts"], s["false_aborts"],
                     s["wasted_ops"], s["wait_ticks"], s["max_aborts"], sim.tick if ok else "stuck"])
    print("{} transactions, {} rows, {} running at once, 2-4 locks each (70% X), seed {}\n".format(
        args.txns, args.rows, args.mpl, args.seed))
    print_table(["strategy", "commits", "deadlocks", "aborts", "false aborts", "wasted ops",
                 "wait ticks", "max aborts/txn", "ticks"], rows)


def main():
    ap = argparse.ArgumentParser(description="Lock manager with wait-for graph deadlock detection.")
    ap.add_argument("--workload", choices=["classic", "upgrade", "three-way", "random"], default="classic")
    ap.add_argument("--policy", choices=["graph", "timeout", "none"], default="graph",
                    help="graph: detect cycles each tick; timeout: abort long waits; none: no detection")
    ap.add_argument("--victim", choices=["youngest", "oldest", "fewest-locks"], default="youngest")
    ap.add_argument("--timeout", type=int, default=5, help="ticks before a waiting txn is aborted")
    ap.add_argument("--txns", type=int, default=300, help="random workload: number of transactions")
    ap.add_argument("--rows", type=int, default=20, help="random workload: number of lockable rows")
    ap.add_argument("--mpl", type=int, default=8, help="random workload: transactions running at once")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.workload == "random":
        compare(args)
        return
    progs = {"classic": classic, "upgrade": upgrade, "three-way": three_way}[args.workload]()
    show_trace(progs, args)


if __name__ == "__main__":
    main()
