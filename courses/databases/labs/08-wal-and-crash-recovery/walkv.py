#!/usr/bin/env python3
"""Lab 08: a key-value store with a write-ahead log and crash recovery.

Files in the store directory:
  wal.log        append-only log of framed records: [length][crc32][lsn][payload]
  snapshot.json  the data as of a checkpoint, plus the LSN it covers

Rules the store follows:
  1. Every change is appended to the log before it is applied anywhere else.
  2. COMMIT appends a commit record and fsyncs the log before it returns.
  3. Changes are applied to the in-memory table only at commit, so the
     snapshot never contains uncommitted data (no undo is needed).
  4. A checkpoint writes the table to a temporary file, fsyncs it, renames it
     over snapshot.json, then empties the log.
  5. Recovery loads the snapshot, replays committed transactions from the log
     whose LSN is newer than the snapshot, and cuts off a torn tail.

Subcommands: demo, crash-test, and _child (used by crash-test).
"""
import argparse
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib

HEADER = struct.Struct("<IIQ")        # payload length, crc32 of payload, lsn
WAL, SNAP = "wal.log", "snapshot.json"


# ------------------------------------------------------------------ crash hooks
class CrashPlan:
    """Kills the process at the nth I/O point whose label contains `match`."""

    def __init__(self, match=None, nth=None):
        self.match, self.nth, self.count = match, nth, 0

    def point(self, label, before_exit=None):
        if self.match is None or self.match not in label:
            return
        self.count += 1
        if self.count == self.nth:
            if before_exit:
                before_exit()
            print("CRASH", label, flush=True)
            os._exit(1)


NO_CRASH = CrashPlan()


# ------------------------------------------------------------------- the log
def encode(lsn, rec):
    payload = json.dumps(rec, separators=(",", ":")).encode()
    return HEADER.pack(len(payload), zlib.crc32(payload), lsn) + payload


def read_log(path, check_crc=True):
    """Return (records, good_bytes, file_bytes, why_stopped). Stops at the first bad record."""
    records = []
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return records, 0, 0, "no log"
    pos = 0
    why = "clean end"
    while pos < len(data):
        if pos + HEADER.size > len(data):
            why = "torn header"
            break
        length, crc, lsn = HEADER.unpack_from(data, pos)
        body = data[pos + HEADER.size: pos + HEADER.size + length]
        if len(body) < length:
            why = "torn payload"
            break
        if check_crc and zlib.crc32(body) != crc:
            why = "checksum mismatch"
            break
        try:
            rec = json.loads(body)
        except ValueError:
            why = "unparseable payload"
            break
        records.append((lsn, rec))
        pos += HEADER.size + length
    return records, pos, len(data), why


def fsync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# --------------------------------------------------------------------- recovery
def recover(directory, repair=True, apply_uncommitted=False, truncate_tail=True):
    """Rebuild the table from snapshot + log. Returns (table, next_lsn, report)."""
    table, snap_lsn, max_tx = {}, 0, 0
    snap_path = os.path.join(directory, SNAP)
    if os.path.exists(snap_path):
        with open(snap_path) as f:
            snap = json.load(f)
        table, snap_lsn, max_tx = snap["data"], snap["lsn"], snap["tx"]
    wal_path = os.path.join(directory, WAL)
    records, good, size, why = read_log(wal_path)
    pending = {}                      # txid -> list of ops not yet committed
    replayed = skipped = 0
    last_lsn = snap_lsn
    for lsn, rec in records:
        last_lsn = max(last_lsn, lsn)
        max_tx = max(max_tx, rec["tx"])
        if lsn <= snap_lsn:
            skipped += 1
            continue
        kind, tx = rec["t"], rec["tx"]
        if kind in ("put", "del"):
            if apply_uncommitted:     # BUG on purpose: redo without waiting for COMMIT
                _apply(table, [rec])
            else:
                pending.setdefault(tx, []).append(rec)
        elif kind == "commit":
            _apply(table, pending.pop(tx, []))
            replayed += 1
    if repair and truncate_tail and good < size:
        with open(wal_path, "r+b") as f:
            f.truncate(good)
            f.flush()
            os.fsync(f.fileno())
    report = dict(snapshot_lsn=snap_lsn, records=len(records), skipped=skipped,
                  txns_replayed=replayed, uncommitted_txns=len(pending),
                  tail_bytes_dropped=size - good, stop_reason=why, next_txn=max_tx + 1)
    return table, last_lsn + 1, report


def _apply(table, ops):
    for op in ops:
        if op["t"] == "put":
            table[op["k"]] = op["v"]
        else:
            table.pop(op["k"], None)


# ----------------------------------------------------------------------- store
class Store:
    def __init__(self, directory, crash=NO_CRASH, fsync=True, apply_uncommitted=False,
                 truncate_tail=True, announce_sync=False):
        self.dir, self.crash, self.do_fsync = directory, crash, fsync
        self.announce_sync = announce_sync
        self.table, self.lsn, self.report = recover(directory, True, apply_uncommitted, truncate_tail)
        self.wal = open(os.path.join(directory, WAL), "ab")
        self.next_tx = self.report["next_txn"]      # never reuse a transaction id
        self._sync_note()

    def _sync_note(self):
        if self.announce_sync:
            print("SYNCED", os.path.getsize(os.path.join(self.dir, WAL)), flush=True)

    def _append(self, rec, label):
        frame = encode(self.lsn, rec)
        self.lsn += 1
        half = frame[: max(1, len(frame) // 2)]
        # crash with half a record on disk: a torn write
        self.crash.point(label + ": torn record", lambda: (self.wal.write(half), self.wal.flush()))
        self.wal.write(frame)
        self.wal.flush()                              # into the OS page cache, not yet durable
        self.crash.point(label + ": written, not fsynced")

    def commit(self, ops):
        """Run one transaction: log each change, log COMMIT, fsync, then apply."""
        tx = self.next_tx
        self.next_tx += 1
        for op in ops:
            self._append(dict(op, tx=tx), op["t"])
        self._append({"t": "commit", "tx": tx}, "commit")
        if self.do_fsync:
            os.fsync(self.wal.fileno())
            self._sync_note()
        self.crash.point("commit returned, not yet acknowledged")
        _apply(self.table, ops)
        return tx

    def checkpoint(self):
        tmp = os.path.join(self.dir, SNAP + ".tmp")
        with open(tmp, "w") as f:
            json.dump({"lsn": self.lsn - 1, "tx": self.next_tx - 1, "data": self.table}, f)
            f.flush()
            self.crash.point("checkpoint: temp file written")
            os.fsync(f.fileno())
        os.replace(tmp, os.path.join(self.dir, SNAP))
        fsync_dir(self.dir)
        self.crash.point("checkpoint: snapshot renamed, log not emptied")
        self.wal.truncate(0)
        self.wal.flush()
        os.fsync(self.wal.fileno())
        self._sync_note()


def random_txn(rng, keys=40):
    ops = []
    for _ in range(rng.randint(1, 3)):
        k = "k%02d" % rng.randrange(keys)
        if rng.random() < 0.85:
            ops.append({"t": "put", "k": k, "v": rng.randint(0, 999)})
        else:
            ops.append({"t": "del", "k": k})
    return ops


# ------------------------------------------------------------------- child
def child(args):
    rng = random.Random(args.seed)
    store = Store(args.dir, CrashPlan(args.crash_match, args.crash_nth), fsync=not args.no_fsync,
                  apply_uncommitted=args.apply_uncommitted, truncate_tail=not args.no_truncate_tail,
                  announce_sync=True)
    for i in range(1, args.txns + 1):
        ops = random_txn(rng)
        print("BEGIN", json.dumps(ops), flush=True)
        store.commit(ops)
        print("ACK", flush=True)
        if i % args.checkpoint_every == 0:
            store.checkpoint()
    print("DONE", flush=True)


# -------------------------------------------------------------- crash test
def apply_copy(state, ops):
    s = dict(state)
    _apply(s, ops)
    return s


def simulate_power_loss(directory, synced, rng):
    """Bytes written after the last fsync may or may not have reached the disk."""
    path = os.path.join(directory, WAL)
    size = os.path.getsize(path)
    if size > synced:
        keep = synced + rng.randint(0, size - synced)
        with open(path, "r+b") as f:
            f.truncate(keep)
        return size - keep
    return 0


def judge(recovered, start, acked, inflight):
    """Compare the recovered table with what the client was told."""
    states = [start]
    for ops in acked:
        states.append(apply_copy(states[-1], ops))
    if recovered == states[-1]:
        return "ok", 0
    if inflight is not None and recovered == apply_copy(states[-1], inflight):
        return "ok", 0                               # committed, crash came before the ACK
    for k in range(len(states) - 2, -1, -1):
        if recovered == states[k]:
            return "LOST", len(acked) - k
    if inflight is not None:
        touched = {op["k"] for op in inflight}
        diff = {k for k in set(recovered) | set(states[-1]) if recovered.get(k) != states[-1].get(k)}
        if diff and diff <= touched:
            return "PARTIAL", 0
    return "WRONG", 0


# (label substring, how many such points a round has at most); None = run to the end
CRASH_TARGETS = [
    ("torn record", lambda a: a.txns * 4),
    ("written, not fsynced", lambda a: a.txns * 4),
    ("commit returned", lambda a: a.txns),
    ("checkpoint", lambda a: max(1, 2 * (a.txns // a.checkpoint_every))),
    (None, None),
]


def crash_test(args):
    rng = random.Random(args.seed)
    script = os.path.abspath(__file__)
    verdicts, rows = {}, []
    crash_labels = {}
    for trial in range(1, args.trials + 1):
        with tempfile.TemporaryDirectory() as d:
            state = {}
            for rnd in range(1, args.rounds + 1):
                match, most = rng.choice(CRASH_TARGETS)
                cmd = [sys.executable, script, "_child", "--dir", d, "--seed", str(rng.randrange(10**9)),
                       "--txns", str(args.txns), "--checkpoint-every", str(args.checkpoint_every)]
                if match:
                    cmd += ["--crash-match", match, "--crash-nth", str(rng.randint(1, most(args)))]
                for flag in ("no_fsync", "apply_uncommitted", "no_truncate_tail"):
                    if getattr(args, flag):
                        cmd.append("--" + flag.replace("_", "-"))
                out = subprocess.run(cmd, capture_output=True, text=True)
                if out.returncode not in (0, 1) or "Traceback" in out.stderr:
                    verdicts["child error"] = verdicts.get("child error", 0) + 1
                    rows.append([trial, rnd, "child error", out.stderr.strip().splitlines()[-1][:60], "", ""])
                    break
                acked, inflight, synced, label = [], None, 0, "clean exit"
                for line in out.stdout.splitlines():
                    tag, _, rest = line.partition(" ")
                    if tag == "BEGIN":
                        inflight = json.loads(rest)
                    elif tag == "ACK":
                        acked.append(inflight)
                        inflight = None
                    elif tag == "SYNCED":
                        synced = int(rest)
                    elif tag == "CRASH":
                        label = rest
                lost_bytes = 0
                if args.power_loss and label != "clean exit":
                    lost_bytes = simulate_power_loss(d, synced, rng)
                recovered, _, rep = recover(d, repair=False, apply_uncommitted=args.apply_uncommitted)
                verdict, missing = judge(recovered, state, acked, inflight)
                verdicts[verdict] = verdicts.get(verdict, 0) + 1
                crash_labels[label] = crash_labels.get(label, 0) + 1
                note = "" if verdict == "ok" else "{} acked txns missing".format(missing) if missing else ""
                rows.append([trial, rnd, label, len(acked), rep["txns_replayed"], rep["stop_reason"],
                             rep["tail_bytes_dropped"] + lost_bytes, verdict + (" " + note if note else "")])
                state = recovered                     # next round starts from what survived
    mode = "power loss (unsynced bytes may vanish)" if args.power_loss else "process crash (OS keeps written bytes)"
    flags = [f for f in ("no_fsync", "apply_uncommitted", "no_truncate_tail") if getattr(args, f)]
    print("Crash test: {} trials x {} rounds, {} txns per round, mode: {}{}\n".format(
        args.trials, args.rounds, args.txns, mode, "; BROKEN: " + ", ".join(flags) if flags else ""))
    shown = rows[: args.show]
    print_table(["trial", "round", "crash point", "acked", "replayed", "log ended by", "bytes cut", "verdict"], shown)
    if len(rows) > len(shown):
        print("... {} more rounds not shown (use --show)".format(len(rows) - len(shown)))
    print("\nCrash points hit:")
    print_table(["crash point", "rounds"], sorted(crash_labels.items(), key=lambda x: -x[1]))
    print("\nVerdicts: " + ", ".join("{} {}".format(v, k) for k, v in sorted(verdicts.items())))


def print_table(headers, rows):
    if not rows:
        return
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).ljust(w) for h, w in zip(headers, widths)).rstrip())
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) if isinstance(c, int) else str(c).ljust(w)
                        for c, w in zip(r, widths)).rstrip())


# --------------------------------------------------------------------- demo
def demo(args):
    with tempfile.TemporaryDirectory() as d:
        s = Store(d)
        s.commit([{"t": "put", "k": "alice", "v": 100}, {"t": "put", "k": "bob", "v": 50}])
        s.commit([{"t": "put", "k": "alice", "v": 70}, {"t": "put", "k": "bob", "v": 80}])
        s.checkpoint()
        s.commit([{"t": "del", "k": "bob"}])
        s.commit([{"t": "put", "k": "carol", "v": 5}])
        # a transaction that logs one change and then the process dies before COMMIT
        s._append({"t": "put", "k": "alice", "v": 0, "tx": 99}, "put")
        # and a torn record at the very end
        frame = encode(s.lsn, {"t": "put", "k": "dave", "v": 1, "tx": 100})
        s.wal.write(frame[:9])
        s.wal.flush()
        s.wal.close()
        print("Snapshot ({}): {}".format(SNAP, open(os.path.join(d, SNAP)).read()))
        print("\nLog ({}), {} bytes:".format(WAL, os.path.getsize(os.path.join(d, WAL))))
        recs, good, size, why = read_log(os.path.join(d, WAL))
        print_table(["lsn", "txn", "record"], [[lsn, r["tx"], _describe(r)] for lsn, r in recs])
        print("then {} bytes that do not form a record ({})".format(size - good, why))
        table, nxt, rep = recover(d)
        print("\nRecovery report:")
        print_table(["field", "value"], [[k, v] for k, v in rep.items()])
        print("\nRecovered table: {}".format(json.dumps(table, sort_keys=True)))
        print("Log after recovery: {} bytes (torn tail cut off)".format(os.path.getsize(os.path.join(d, WAL))))


def _describe(r):
    if r["t"] == "put":
        return "put {} = {}".format(r["k"], r["v"])
    if r["t"] == "del":
        return "delete {}".format(r["k"])
    return "COMMIT"


def main():
    ap = argparse.ArgumentParser(description="Write-ahead log, crashes and recovery.")
    sub = ap.add_subparsers(dest="cmd", required=True, metavar="{demo,crash-test}")
    sub.add_parser("demo", help="write a few transactions, show the log, recover")
    ct = sub.add_parser("crash-test", help="crash a child process at random points and verify recovery")
    ch = sub.add_parser("_child")
    for p in (ct, ch):
        p.add_argument("--txns", type=int, default=30, help="transactions per round (default 30)")
        p.add_argument("--checkpoint-every", type=int, default=10, help="checkpoint every N transactions")
        p.add_argument("--no-fsync", action="store_true", help="BREAK: acknowledge commits without fsync")
        p.add_argument("--apply-uncommitted", action="store_true",
                       help="BREAK: recovery replays changes even without a COMMIT record")
        p.add_argument("--no-truncate-tail", action="store_true",
                       help="BREAK: recovery leaves a torn tail in the log and appends after it")
        p.add_argument("--seed", type=int, default=42)
    ct.add_argument("--trials", type=int, default=20)
    ct.add_argument("--rounds", type=int, default=3, help="crash/recover cycles per trial")
    ct.add_argument("--power-loss", action="store_true", help="also drop a random part of unsynced log bytes")
    ct.add_argument("--show", type=int, default=12, help="rows of detail to print")
    ch.add_argument("--dir", required=True)
    ch.add_argument("--crash-match")
    ch.add_argument("--crash-nth", type=int)
    args = ap.parse_args()
    if args.cmd == "demo":
        demo(args)
    elif args.cmd == "crash-test":
        crash_test(args)
    else:
        child(args)


if __name__ == "__main__":
    main()
