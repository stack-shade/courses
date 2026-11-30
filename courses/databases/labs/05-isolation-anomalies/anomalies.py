#!/usr/bin/env python3
"""Lab 05: reproduce isolation anomalies.

A small in-memory transactional store runs interleaved transactions under
four isolation levels:

  read-uncommitted  reads see other transactions' uncommitted writes
  read-committed    each read sees the latest committed value
  repeatable-read   snapshot isolation: every read sees the snapshot taken at
                    the transaction's first statement; a write to a row that
                    changed after the snapshot aborts (first updater wins)
  serializable      serializable snapshot isolation (SSI), simplified: snapshot
                    isolation plus tracking of read-write dependencies between
                    concurrent transactions. A transaction that has both an
                    incoming and an outgoing dependency is aborted at commit,
                    because it may sit in the middle of a cycle.

All levels take an exclusive row lock on write and hold it to commit, so dirty
writes never happen. Transactions are Python generators that yield operations;
a schedule says which transaction runs its next operation at each step.
"""
import argparse
import itertools
import random

LEVELS = ["read-uncommitted", "read-committed", "repeatable-read", "serializable"]
SHORT = {"read-uncommitted": "RU", "read-committed": "RC", "repeatable-read": "RR", "serializable": "SER"}


# ------------------------------------------------------------------ operations
class Read:
    def __init__(self, key, for_update=False):
        self.key, self.for_update = key, for_update


class Scan:
    """Read every row whose key starts with prefix (a predicate read)."""

    def __init__(self, prefix, for_update=False, lock_only=None):
        self.prefix, self.for_update, self.lock_only = prefix, for_update, lock_only


class Write:
    def __init__(self, key, value):
        self.key, self.value = key, value


class Update:
    """Atomic read-modify-write on the latest committed value: UPDATE t SET v = f(v)."""

    def __init__(self, key, fn, label):
        self.key, self.fn, self.label = key, fn, label


class Commit:
    pass


class Abort:
    pass


class Blocked(Exception):
    pass


class SerializationFailure(Exception):
    pass


# ----------------------------------------------------------------------- store
class Store:
    def __init__(self, initial):
        self.clock = 0
        self.versions = {k: [(0, v)] for k, v in initial.items()}   # key -> [(commit_ts, value)]
        self.locks = {}                                               # key -> txn name
        self.dirty = {}                                               # key -> (txn name, value)
        self.commits = []                                             # (commit_ts, txn name, keys)

    def latest(self, key, as_of=None):
        for ts, val in reversed(self.versions.get(key, [])):
            if as_of is None or ts <= as_of:
                return ts, val
        return None, None

    def keys(self):
        return sorted(self.versions)


class Txn:
    def __init__(self, name, level, program):
        self.name, self.level, self.gen = name, level, program
        self.snapshot = None
        self.writes = {}
        self.read_keys, self.read_prefixes = set(), set()
        self.held = set()
        self.status = "active"
        self.pending = None          # operation waiting to run
        self.result = None           # value to send into the generator
        self.started = False
        self.observed = []           # values this txn read, for anomaly checks
        self.commit_ts = None
        self.rw_in = set()           # T -> self: T read something self overwrote
        self.rw_out = set()          # self -> T: self read something T overwrote

    def first_op(self):
        self.pending = self.gen.send(None)
        self.started = True


class Engine:
    def __init__(self, initial, level):
        self.store = Store(initial)
        self.level = level
        self.trace = []
        self.txns = []

    # serializable: read-write dependency tracking ----------------------------------
    @staticmethod
    def concurrent(a, b):
        """True if neither transaction committed before the other took its snapshot."""
        if a is b or a.snapshot is None or b.snapshot is None:
            return False
        if a.commit_ts is not None and a.commit_ts <= b.snapshot:
            return False
        if b.commit_ts is not None and b.commit_ts <= a.snapshot:
            return False
        return a.status != "aborted" and b.status != "aborted"

    def rw_edge(self, reader, writer):
        reader.rw_out.add(writer.name)
        writer.rw_in.add(reader.name)

    def note_read(self, txn, key):
        if self.level != "serializable":
            return
        for other in self.txns:
            if key in other.writes and self.concurrent(txn, other):
                self.rw_edge(txn, other)

    def note_write(self, txn, key):
        if self.level != "serializable":
            return
        for other in self.txns:
            reads = key in other.read_keys or any(key.startswith(p) for p in other.read_prefixes)
            if reads and self.concurrent(other, txn):
                self.rw_edge(other, txn)

    # visibility --------------------------------------------------------------
    def visible(self, txn, key):
        if key in txn.writes:
            return txn.writes[key]
        if self.level == "read-uncommitted" and key in self.store.dirty:
            return self.store.dirty[key][1]
        as_of = txn.snapshot if self.level in ("repeatable-read", "serializable") else None
        return self.store.latest(key, as_of)[1]

    def lock(self, txn, key):
        owner = self.store.locks.get(key)
        if owner not in (None, txn.name):
            raise Blocked("waits for lock on {} held by {}".format(key, owner))
        self.store.locks[key] = txn.name
        txn.held.add(key)

    def check_first_updater(self, txn, key):
        if self.level in ("repeatable-read", "serializable"):
            ts, _ = self.store.latest(key)
            if ts is not None and ts > txn.snapshot:
                raise SerializationFailure("{} changed after snapshot (concurrent update)".format(key))

    # execute one operation -------------------------------------------------------
    def execute(self, txn, op):
        if txn.snapshot is None:
            txn.snapshot = self.store.clock
        if isinstance(op, Read):
            if op.for_update:
                self.lock(txn, op.key)
                self.check_first_updater(txn, op.key)
            v = self.visible(txn, op.key)
            txn.read_keys.add(op.key)
            self.note_read(txn, op.key)
            txn.observed.append(v)
            return v, "read {}{} -> {}".format(op.key, " FOR UPDATE" if op.for_update else "", v)
        if isinstance(op, Scan):
            keys = [k for k in self._all_keys(txn) if k.startswith(op.prefix)]
            if op.for_update:
                for k in (op.lock_only or keys):
                    self.lock(txn, k)
                    self.check_first_updater(txn, k)
            rows = {k: self.visible(txn, k) for k in keys}
            rows = {k: v for k, v in rows.items() if v is not None}
            txn.read_prefixes.add(op.prefix)
            txn.read_keys.update(rows)
            for k in self._all_written_keys():
                if k.startswith(op.prefix):
                    self.note_read(txn, k)
            txn.observed.append(rows)
            how = "" if not op.for_update else " FOR UPDATE" if not op.lock_only else \
                " (lock {})".format(",".join(op.lock_only))
            return rows, "scan {}*{} -> {}".format(op.prefix, how, _fmt_rows(rows))
        if isinstance(op, Write):
            self.lock(txn, op.key)
            self.check_first_updater(txn, op.key)
            txn.writes[op.key] = op.value
            self.store.dirty[op.key] = (txn.name, op.value)
            self.note_write(txn, op.key)
            return None, "write {} = {}".format(op.key, op.value)
        if isinstance(op, Update):
            self.lock(txn, op.key)
            self.check_first_updater(txn, op.key)
            cur = txn.writes.get(op.key, self.store.latest(op.key)[1])
            new = op.fn(cur)
            txn.writes[op.key] = new
            self.store.dirty[op.key] = (txn.name, new)
            self.note_write(txn, op.key)
            return None, "update {} = {} ({} -> {})".format(op.key, op.label, cur, new)
        if isinstance(op, Commit):
            if self.level == "serializable":
                alive = {t.name for t in self.txns if t.status != "aborted"}
                rw_in, rw_out = txn.rw_in & alive, txn.rw_out & alive
                if rw_in and rw_out:
                    raise SerializationFailure("rw-dependencies {} -> {} -> {} may form a cycle".format(
                        ",".join(sorted(rw_in)), txn.name, ",".join(sorted(rw_out))))
            self.store.clock += 1
            ts = self.store.clock
            txn.commit_ts = ts
            for k, v in txn.writes.items():
                self.store.versions.setdefault(k, []).append((ts, v))
            self.store.commits.append((ts, txn.name, set(txn.writes)))
            self.finish(txn, "committed")
            return None, "COMMIT"
        if isinstance(op, Abort):
            self.finish(txn, "aborted")
            return None, "ROLLBACK"
        raise TypeError(op)

    def _all_written_keys(self):
        return {k for t in self.txns for k in t.writes}

    def _all_keys(self, txn):
        keys = set(self.store.keys()) | set(txn.writes)
        if self.level == "read-uncommitted":
            keys |= set(self.store.dirty)
        return sorted(keys)

    def finish(self, txn, status):
        txn.status = status
        for k in txn.held:
            if self.store.locks.get(k) == txn.name:
                del self.store.locks[k]
            if self.store.dirty.get(k, (None,))[0] == txn.name:
                del self.store.dirty[k]
        txn.held.clear()

    # one scheduler step --------------------------------------------------------------
    def step(self, txn):
        """Run txn's next operation. Returns False if it is blocked or finished."""
        if txn.status != "active":
            return False
        if not txn.started:
            txn.first_op()
        op = txn.pending
        try:
            value, text = self.execute(txn, op)
        except Blocked as exc:
            self.log(txn, "(" + str(exc) + ")")
            return False
        except SerializationFailure as exc:
            self.finish(txn, "aborted")
            self.log(txn, "ABORT: " + str(exc))
            return True
        self.log(txn, text)
        if txn.status == "active":
            try:
                txn.pending = txn.gen.send(value)
            except StopIteration:
                txn.pending = Commit()
        return True

    def log(self, txn, text):
        self.trace.append((txn.name, text))

    def run(self, txns, schedule):
        self.txns = list(txns)
        by_name = {t.name: t for t in txns}
        for name in schedule:
            self.step(by_name[name])
        # drain: let remaining transactions finish in round-robin order
        for _ in range(100):
            active = [t for t in txns if t.status == "active"]
            if not active:
                break
            progressed = False
            for t in active:
                progressed |= self.step(t)
            if not progressed:   # everyone blocked: a deadlock, abort the youngest
                victim = active[-1]
                self.finish(victim, "aborted")
                self.log(victim, "ABORT: deadlock victim")


def _fmt_rows(rows):
    return "{" + ", ".join("{}={}".format(k.split(":")[-1], v) for k, v in sorted(rows.items())) + "}"


# ------------------------------------------------------------------ scenarios
def sc_dirty_read(fix):
    def t1():
        yield Write("balance", 0)            # withdraw everything ...
        yield Abort()                        # ... then the payment fails
    def t2():
        yield Read("balance")
        yield Commit()

    def check(e, t):
        seen = t["T2"].observed[0]
        return ("T2 read balance={}, a value that was never committed".format(seen)
                if seen != 100 else None)
    return {"initial": {"balance": 100}, "txns": {"T1": t1, "T2": t2},
            "schedule": ["T1", "T2", "T2", "T1"], "check": check,
            "story": "T1 withdraws all 100 then rolls back; T2 reads the balance in between."}


def sc_non_repeatable(fix):
    def t1():
        yield Read("price")
        yield Read("price")
        yield Commit()
    def t2():
        yield Write("price", 120)
        yield Commit()

    def check(e, t):
        a, b = t["T1"].observed
        return "T1 read price twice and got {} then {}".format(a, b) if a != b else None
    return {"initial": {"price": 100}, "txns": {"T1": t1, "T2": t2},
            "schedule": ["T1", "T2", "T2", "T1", "T1"], "check": check,
            "story": "T1 reads a price twice; T2 changes it in between."}


def sc_phantom(fix):
    def t1():
        yield Scan("oncall:")
        yield Scan("oncall:")
        yield Commit()
    def t2():
        yield Write("oncall:carol", 1)       # INSERT a new row matching T1's predicate
        yield Commit()

    def check(e, t):
        a, b = t["T1"].observed
        return ("T1 ran the same query twice: {} rows then {}".format(len(a), len(b))
                if len(a) != len(b) else None)
    return {"initial": {"oncall:alice": 1, "oncall:bob": 1}, "txns": {"T1": t1, "T2": t2},
            "schedule": ["T1", "T2", "T2", "T1", "T1"], "check": check,
            "story": "T1 lists on-call doctors twice; T2 inserts a new doctor in between."}


def sc_lost_update(fix):
    def make():
        def t():
            if fix == "atomic":
                yield Update("counter", lambda v: v + 1, "counter + 1")
            else:
                v = yield Read("counter", for_update=(fix == "for-update"))
                yield Write("counter", v + 1)
            yield Commit()
        return t

    def check(e, t):
        final = e.store.latest("counter")[1]
        committed = sum(1 for x in t.values() if x.status == "committed")
        if final != 10 + committed:
            return "{} increments committed but counter is {} (expected {})".format(
                committed, final, 10 + committed)
        return None
    steps = ["T1", "T2", "T2", "T1", "T1", "T2"] if fix == "atomic" else \
        ["T1", "T2", "T1", "T1", "T2", "T2"]
    return {"initial": {"counter": 10}, "txns": {"T1": make(), "T2": make()},
            "schedule": steps, "check": check,
            "story": "T1 and T2 each add 1 to a counter that starts at 10."}


def sc_write_skew(fix):
    def make(me, other):
        def t():
            if fix == "for-update":
                rows = yield Scan("oncall:", for_update=True)
            elif fix == "lock-own-row":
                rows = yield Scan("oncall:", for_update=True, lock_only=["oncall:" + me])
            else:
                rows = yield Scan("oncall:")
            if sum(rows.values()) >= 2:          # someone else is still on call
                yield Write("oncall:" + me, 0)
            yield Commit()
        return t

    def check(e, t):
        oncall = sum(e.store.latest(k)[1] for k in e.store.keys())
        return "nobody is on call (rule: at least 1)" if oncall == 0 else None
    return {"initial": {"oncall:alice": 1, "oncall:bob": 1},
            "txns": {"T1": make("alice", "bob"), "T2": make("bob", "alice")},
            "schedule": ["T1", "T2", "T1", "T2", "T1", "T2"], "check": check,
            "story": "Alice (T1) and Bob (T2) each go off call if someone else is still on call."}


SCENARIOS = {
    "dirty-read": sc_dirty_read,
    "non-repeatable-read": sc_non_repeatable,
    "phantom": sc_phantom,
    "lost-update": sc_lost_update,
    "write-skew": sc_write_skew,
}
FIXES = {"none", "for-update", "atomic", "lock-own-row"}


def run_scenario(name, level, fix="none", schedule=None):
    sc = SCENARIOS[name](fix)
    engine = Engine(sc["initial"], level)
    txns = [Txn(n, level, f()) for n, f in sc["txns"].items()]
    engine.run(txns, schedule or sc["schedule"])
    by_name = {t.name: t for t in txns}
    anomaly = sc["check"](engine, by_name)
    aborted = [t.name for t in txns if t.status == "aborted" and not _chose_abort(name, t.name)]
    return engine, sc, anomaly, aborted


def _chose_abort(scenario, txn):
    return scenario == "dirty-read" and txn == "T1"    # T1 rolls back on purpose


def verdict(anomaly, aborted):
    if anomaly:
        return "ANOMALY"
    if aborted:
        return "safe, {} aborted".format("+".join(aborted))
    return "safe"


def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)).rstrip())
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, widths)).rstrip())


def matrix(fix):
    rows = []
    for name in SCENARIOS:
        row = [name]
        for level in LEVELS:
            _, _, anomaly, aborted = run_scenario(name, level, fix)
            row.append(verdict(anomaly, aborted))
        rows.append(row)
    print("Fix: {}. Each cell runs the scenario's fixed schedule at that level.\n".format(fix))
    print_table(["scenario"] + LEVELS, rows)


def trace(name, level, fix):
    engine, sc, anomaly, aborted = run_scenario(name, level, fix)
    print("Scenario: {}  level: {}  fix: {}".format(name, level, fix))
    print(sc["story"])
    print("Initial: {}\n".format(", ".join("{}={}".format(k, v) for k, v in sc["initial"].items())))
    rows = []
    for i, (who, text) in enumerate(engine.trace, 1):
        rows.append([i, text if who == "T1" else "", text if who == "T2" else ""])
    print_table(["step", "T1", "T2"], rows)
    final = ", ".join("{}={}".format(k, engine.store.latest(k)[1]) for k in engine.store.keys())
    print("\nFinal committed state: " + final)
    print("Result: " + (("ANOMALY: " + anomaly) if anomaly else verdict(anomaly, aborted)))


def interleavings(seq_a, seq_b, rng, n):
    """n random merges of two step sequences, keeping each one's order."""
    out = []
    for _ in range(n):
        slots = ["T1"] * len(seq_a) + ["T2"] * len(seq_b)
        rng.shuffle(slots)
        out.append(slots)
    return out


def random_runs(n, seed, fix):
    rng = random.Random(seed)
    print("{} random interleavings per cell (seed {}), fix: {}.".format(n, seed, fix))
    print("Each cell: % of runs with the anomaly / % with an abort / % clean.\n")
    rows = []
    for name in ("lost-update", "write-skew"):
        sc = SCENARIOS[name](fix)
        n_ops = 3 if fix != "atomic" else 2
        schedules = interleavings(range(n_ops), range(n_ops), rng, n)
        row = [name]
        for level in LEVELS:
            bad = abort = 0
            for s in schedules:
                _, _, anomaly, aborted = run_scenario(name, level, fix, schedule=s)
                bad += bool(anomaly)
                abort += bool(aborted) and not anomaly
            row.append("{:>3.0f}% / {:>3.0f}% / {:>3.0f}%".format(
                100 * bad / n, 100 * abort / n, 100 * (n - bad - abort) / n))
        rows.append(row)
    print_table(["scenario"] + LEVELS, rows)


def main():
    ap = argparse.ArgumentParser(description="Simulate isolation anomalies under four isolation levels.")
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), help="trace one scenario step by step")
    ap.add_argument("--level", choices=LEVELS, default="read-committed")
    ap.add_argument("--fix", choices=sorted(FIXES), default="none",
                    help="application-level fix: SELECT FOR UPDATE, atomic UPDATE, or locking only your own row")
    ap.add_argument("--random", type=int, metavar="N", help="run N random interleavings of the two write scenarios")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.random:
        random_runs(args.random, args.seed, args.fix)
    elif args.scenario:
        trace(args.scenario, args.level, args.fix)
    else:
        matrix(args.fix)


if __name__ == "__main__":
    main()
