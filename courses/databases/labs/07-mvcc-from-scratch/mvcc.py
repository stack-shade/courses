#!/usr/bin/env python3
"""Lab 07: MVCC from scratch.

A PostgreSQL-style multi-version store. Every row version records the
transaction that created it (xmin) and the transaction that deleted or
replaced it (xmax). A snapshot records which transactions were finished when
it was taken. A version is visible to a snapshot if its creator is visible and
its deleter is not. VACUUM removes versions that no snapshot can see any more.
"""
import argparse
import random

IN_PROGRESS, COMMITTED, ABORTED = "in progress", "committed", "aborted"


class SerializationError(Exception):
    pass


class WouldWait(Exception):
    pass


class Snapshot:
    """xmin: oldest xid still running; xmax: first xid not yet started; xip: running xids."""

    def __init__(self, xmin, xmax, xip):
        self.xmin, self.xmax, self.xip = xmin, xmax, frozenset(xip)

    def sees(self, xid, status):
        """True if the effects of xid are visible to this snapshot."""
        if xid >= self.xmax:
            return False                 # started after the snapshot
        if xid in self.xip:
            return False                 # was running when the snapshot was taken
        return status == COMMITTED

    def __repr__(self):
        return "snap(xmin={}, xmax={}, running={})".format(
            self.xmin, self.xmax, sorted(self.xip) or "[]")


class Version:
    __slots__ = ("key", "value", "xmin", "xmax", "vid")

    def __init__(self, vid, key, value, xmin):
        self.vid, self.key, self.value, self.xmin, self.xmax = vid, key, value, xmin, None


class Txn:
    def __init__(self, db, xid, level):
        self.db, self.xid, self.level = db, xid, level
        self.snapshot = None

    def snap(self):
        """Repeatable read: one snapshot for the whole transaction.
        Read committed: a new snapshot for every statement."""
        if self.level == "read-committed" or self.snapshot is None:
            self.snapshot = self.db.take_snapshot(self.xid)
        return self.snapshot

    def get(self, key):
        return self.db.read(self, key, self.snap())

    def scan(self):
        s = self.snap()
        return {v.key: v.value for v in self.db.heap if self.db.visible(v, self.xid, s)}

    def put(self, key, value):
        self.db.write(self, key, value, self.snap())

    def delete(self, key):
        self.db.write(self, key, None, self.snap())

    def commit(self):
        self.db.finish(self, COMMITTED)

    def abort(self):
        self.db.finish(self, ABORTED)


class MVCCStore:
    def __init__(self, bug=None):
        self.next_xid = 100
        self.status = {}             # xid -> status (the commit log)
        self.heap = []               # all versions, append only
        self.next_vid = 1
        self.active = {}             # xid -> Txn
        self.bug = bug
        self.versions_examined = 0   # read cost counter

    # transactions ---------------------------------------------------------------
    def begin(self, level="repeatable-read"):
        xid = self.next_xid
        self.next_xid += 1
        self.status[xid] = IN_PROGRESS
        t = Txn(self, xid, level)
        self.active[xid] = t
        return t

    def take_snapshot(self, own_xid):
        running = [x for x in self.active if x != own_xid]
        xmin = min(running + [own_xid])
        return Snapshot(xmin, self.next_xid, running)

    def finish(self, txn, status):
        self.status[txn.xid] = status
        del self.active[txn.xid]

    # visibility -----------------------------------------------------------------
    def xid_visible(self, xid, own, snap):
        if xid == own:
            return True
        if self.bug == "ignore-running":
            # BUG: looks only at the commit log now, not at what was running at snapshot time
            return xid < snap.xmax and self.status[xid] == COMMITTED
        return snap.sees(xid, self.status[xid])

    def visible(self, v, own, snap):
        if not self.xid_visible(v.xmin, own, snap):
            return False
        if v.xmax is None:
            return True
        return not self.xid_visible(v.xmax, own, snap)

    def explain(self, v, own, snap):
        """Human-readable reason for the visibility decision."""
        def who(x):
            if x == own:
                return "xid {} is me".format(x)
            st = self.status[x]
            if x >= snap.xmax:
                return "xid {} started after snapshot".format(x)
            if x in snap.xip:
                return "xid {} was running at snapshot".format(x)
            return "xid {} {}".format(x, st)
        if not self.xid_visible(v.xmin, own, snap):
            return "creator not visible ({})".format(who(v.xmin))
        if v.xmax is None:
            return "creator visible, never deleted"
        if self.xid_visible(v.xmax, own, snap):
            return "deleted by a visible xid ({})".format(who(v.xmax))
        return "creator visible; deleter not ({})".format(who(v.xmax))

    # reads and writes -------------------------------------------------------------
    def read(self, txn, key, snap):
        found = None
        for v in self.heap:
            if v.key != key:
                continue
            self.versions_examined += 1
            if self.visible(v, txn.xid, snap):
                found = v.value
        return found

    def latest_version(self, key):
        """Newest version of key that is not deleted by a committed or running xid."""
        for v in reversed(self.heap):
            if v.key == key and self.status[v.xmin] != ABORTED:
                return v
        return None

    def write(self, txn, key, value, snap):
        target = None
        for v in self.heap:
            if v.key == key and self.visible(v, txn.xid, snap):
                target = v
        if target is not None and target.xmax is not None and target.xmax != txn.xid:
            st = self.status[target.xmax]
            if st == IN_PROGRESS:
                raise WouldWait("row {} is being changed by xid {}; wait for it".format(key, target.xmax))
            if st == COMMITTED:
                if txn.level == "repeatable-read":
                    raise SerializationError("could not serialize: {} was changed by xid {} "
                                             "after this snapshot".format(key, target.xmax))
                # read committed: follow the update chain to the newest committed version
                target = self.latest_version(key)
        if target is not None:
            target.xmax = txn.xid
        if value is not None:
            self.heap.append(Version(self.next_vid, key, value, txn.xid))
            self.next_vid += 1

    # cleanup ----------------------------------------------------------------------
    def oldest_running(self):
        """No running snapshot can see anything deleted by a committed xid below this."""
        horizon = self.next_xid
        for t in self.active.values():
            horizon = min(horizon, t.xid)
            if t.snapshot is not None:
                horizon = min(horizon, t.snapshot.xmin)
        return horizon

    def is_dead(self, v, horizon):
        if self.status[v.xmin] == ABORTED:
            return True
        return v.xmax is not None and self.status[v.xmax] == COMMITTED and v.xmax < horizon

    def vacuum(self):
        horizon = self.oldest_running()
        before = len(self.heap)
        self.heap = [v for v in self.heap if not self.is_dead(v, horizon)]
        return before - len(self.heap), horizon

    def counts(self):
        """(live versions, dead versions, dead versions VACUUM could remove now)."""
        horizon = self.oldest_running()
        removable = sum(1 for v in self.heap if self.is_dead(v, horizon))
        live = sum(1 for v in self.heap if v.xmax is None and self.status[v.xmin] == COMMITTED)
        return live, len(self.heap) - live, removable


# ------------------------------------------------------------------- output
def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)).rstrip())
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) if isinstance(c, int) else str(c).ljust(w)
                        for c, w in zip(r, widths)).rstrip())


def show_heap(db, title):
    print(title)
    rows = []
    for v in db.heap:
        xmax = "-" if v.xmax is None else "{} ({})".format(v.xmax, db.status[v.xmax])
        rows.append(["v%d" % v.vid, v.key, v.value, "{} ({})".format(v.xmin, db.status[v.xmin]), xmax])
    print_table(["version", "key", "value", "xmin (creator)", "xmax (deleter)"], rows)
    print()


# --------------------------------------------------------------------- demos
def demo_snapshots(bug=None):
    db = MVCCStore(bug=bug)
    log = []

    def note(who, text):
        log.append([len(log) + 1, who, text])

    setup = db.begin()
    setup.put("alice", 100)
    setup.put("bob", 50)
    setup.commit()
    note("xid 100", "insert alice=100, bob=50; COMMIT")

    writer = db.begin()
    writer.put("alice", 70)
    note("xid 101", "BEGIN; update alice = 70 (not committed yet)")
    reader = db.begin("repeatable-read")
    note("xid 102", "BEGIN repeatable read; read alice -> {}   {}".format(
        reader.get("alice"), reader.snapshot))
    writer.commit()
    note("xid 101", "COMMIT")
    note("xid 102", "read alice -> {}   (same snapshot as before)".format(reader.get("alice")))
    late = db.begin("repeatable-read")
    note("xid 103", "BEGIN repeatable read; read alice -> {}   {}".format(late.get("alice"), late.snapshot))

    print_table(["step", "who", "action"], log)
    print()
    show_heap(db, "Heap after these steps (every version is still stored):")
    print("Visibility of each version to each snapshot:")
    rows = []
    for v in db.heap:
        for t in (reader, late):
            rows.append(["v%d %s=%s" % (v.vid, v.key, v.value), "xid %d" % t.xid,
                         "yes" if db.visible(v, t.xid, t.snapshot) else "no",
                         db.explain(v, t.xid, t.snapshot)])
    print_table(["version", "reader", "visible", "why"], rows)
    return reader, late


def demo_conflict(level):
    db = MVCCStore()
    t = db.begin()
    t.put("stock", 10)
    t.commit()
    a = db.begin(level)
    b = db.begin(level)
    print("Two transactions both decrement stock (starts at 10). Level: {}\n".format(level))
    rows = []
    va = a.get("stock")
    rows.append([1, "xid %d" % a.xid, "read stock -> %d" % va])
    vb = b.get("stock")
    rows.append([2, "xid %d" % b.xid, "read stock -> %d" % vb])
    a.put("stock", va - 1)
    rows.append([3, "xid %d" % a.xid, "update stock = %d" % (va - 1)])
    try:
        b.put("stock", vb - 1)
    except WouldWait as exc:
        rows.append([4, "xid %d" % b.xid, "update blocked: " + str(exc)])
    a.commit()
    rows.append([5, "xid %d" % a.xid, "COMMIT"])
    try:
        cur = b.get("stock")
        b.put("stock", cur - 1)
        rows.append([6, "xid %d" % b.xid, "retry: read stock -> %d, update stock = %d" % (cur, cur - 1)])
        b.commit()
        rows.append([7, "xid %d" % b.xid, "COMMIT"])
    except SerializationError as exc:
        rows.append([6, "xid %d" % b.xid, "ERROR " + str(exc)])
        b.abort()
        rows.append([7, "xid %d" % b.xid, "ROLLBACK (the application must retry the whole transaction)"])
    print_table(["step", "who", "action"], rows)
    final = db.begin()
    print("\nFinal stock: {}".format(final.get("stock")))


def demo_bloat(long_reader, vacuum_every, txns, seed):
    rng = random.Random(seed)
    db = MVCCStore()
    t = db.begin()
    for k in range(10):
        t.put("row%d" % k, 0)
    t.commit()
    reader = None
    if long_reader:
        reader = db.begin("repeatable-read")
        reader.get("row0")                       # takes its snapshot now and keeps it
    print("{} update transactions on 10 hot rows, {}{}.\n".format(
        txns, "VACUUM every {} transactions".format(vacuum_every) if vacuum_every else "no VACUUM", "; a repeatable-read reader stays open until the end"
        if long_reader else ""))
    rows = []
    removed_total = 0
    for i in range(1, txns + 1):
        w = db.begin("read-committed")
        k = "row%d" % rng.randrange(10)
        w.put(k, (w.get(k) or 0) + 1)
        w.commit()
        if vacuum_every and i % vacuum_every == 0:
            removed, horizon = db.vacuum()
            removed_total += removed
        if i % (txns // 8) == 0:
            db.versions_examined = 0
            probe = db.begin("read-committed")
            for k2 in range(10):
                probe.get("row%d" % k2)
            probe.commit()
            live, dead, removable = db.counts()
            rows.append([i, len(db.heap), live, dead, removable, removed_total, db.oldest_running(),
                         "{:.1f}".format(db.versions_examined / 10)])
    print_table(["txns", "versions", "live", "dead", "removable now", "removed so far",
                 "horizon", "versions read per lookup"], rows)
    if reader:
        print("\nThe reader still sees row0 = {} from its snapshot. It now commits.".format(reader.get("row0")))
        reader.commit()
        removed, horizon = db.vacuum()
        print("VACUUM after the reader ends: removed {} versions, {} remain (horizon now {}).".format(
            removed, len(db.heap), horizon))


def main():
    ap = argparse.ArgumentParser(description="A PostgreSQL-style MVCC store in pure Python.")
    ap.add_argument("demo", choices=["snapshots", "conflict", "bloat"], nargs="?", default="snapshots")
    ap.add_argument("--level", choices=["read-committed", "repeatable-read"], default="repeatable-read",
                    help="isolation level for the conflict demo")
    ap.add_argument("--txns", type=int, default=4000, help="bloat demo: update transactions")
    ap.add_argument("--vacuum-every", type=int, default=300, help="bloat demo: 0 disables VACUUM")
    ap.add_argument("--long-reader", action="store_true", help="bloat demo: hold one snapshot open")
    ap.add_argument("--bug", choices=["ignore-running"], help="use a broken visibility rule")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.demo == "snapshots":
        demo_snapshots(args.bug)
    elif args.demo == "conflict":
        demo_conflict(args.level)
    else:
        demo_bloat(args.long_reader, args.vacuum_every, args.txns, args.seed)


if __name__ == "__main__":
    main()
