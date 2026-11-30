#!/usr/bin/env python3
"""Lab 10: an LSM tree from scratch.

Writes go to an in-memory memtable. A full memtable is flushed to an immutable
sorted table (an SSTable) with a Bloom filter. Compaction merges tables to keep
reads cheap and to drop overwritten values and deletes. Three strategies:

  leveled  L0 holds up to 4 overlapping tables; levels 1..n hold non-overlapping
           tables, each level 10x larger than the one above (like LevelDB/RocksDB)
  tiered   when 4 tables of a similar size exist, merge them into one
  none     never compact

"Disk" is simulated in memory; the store counts every byte written to tables
and every table it has to read, so it can report write, read and space
amplification.

Subcommands: demo, compare. Run with --help for options.
"""
import argparse
import bisect
import hashlib
import math
import random

TOMBSTONE = None
ENTRY_OVERHEAD = 8          # bytes of sequence number and lengths per entry
L0_LIMIT = 4                # leveled: compact L0 when it has this many tables
LEVEL_RATIO = 10            # leveled: each level holds 10x the one above
TIER_FANIN = 4              # tiered: merge this many similar-size tables


def entry_bytes(key, value):
    return len(key) + (len(value) if value is not None else 0) + ENTRY_OVERHEAD


# ------------------------------------------------------------------ Bloom filter
class Bloom:
    """A Bloom filter with k hash functions derived from one 128-bit digest."""

    def __init__(self, n_keys, bits_per_key):
        self.m = max(8, int(n_keys * bits_per_key))
        self.k = max(1, round(bits_per_key * math.log(2)))
        self.bits = bytearray((self.m + 7) // 8)

    def _positions(self, key):
        d = hashlib.blake2b(key.encode(), digest_size=16).digest()
        h1, h2 = int.from_bytes(d[:8], "little"), int.from_bytes(d[8:], "little") | 1
        return [(h1 + i * h2) % self.m for i in range(self.k)]

    def add(self, key):
        for p in self._positions(key):
            self.bits[p >> 3] |= 1 << (p & 7)

    def may_contain(self, key):
        return all(self.bits[p >> 3] & (1 << (p & 7)) for p in self._positions(key))


# ---------------------------------------------------------------------- SSTable
class SSTable:
    _ids = 0

    def __init__(self, items, bits_per_key):
        """items: sorted list of (key, seq, value). value None is a tombstone."""
        SSTable._ids += 1
        self.id = SSTable._ids
        self.keys = [k for k, _, _ in items]
        self.seqs = [s for _, s, _ in items]
        self.vals = [v for _, _, v in items]
        self.min, self.max = self.keys[0], self.keys[-1]
        self.max_seq = max(self.seqs)
        self.bytes = sum(entry_bytes(k, v) for k, _, v in items)
        self.bloom = None
        if bits_per_key > 0:
            self.bloom = Bloom(len(items), bits_per_key)
            for k in self.keys:
                self.bloom.add(k)

    def lookup(self, key):
        i = bisect.bisect_left(self.keys, key)
        if i < len(self.keys) and self.keys[i] == key:
            return True, self.seqs[i], self.vals[i]
        return False, None, None

    def items(self):
        return list(zip(self.keys, self.seqs, self.vals))

    def __repr__(self):
        return "T{}[{}..{}]".format(self.id, self.min, self.max)


def merge(tables, drop_tombstones):
    """Merge tables, keeping the newest version of each key."""
    newest = {}
    for t in tables:
        for k, s, v in t.items():
            if k not in newest or s > newest[k][0]:
                newest[k] = (s, v)
    out = [(k, s, v) for k, (s, v) in sorted(newest.items())
           if not (drop_tombstones and v is TOMBSTONE)]
    return out


# -------------------------------------------------------------------- the tree
class LSMTree:
    def __init__(self, memtable_entries=1000, strategy="leveled", bloom_bits=10):
        self.mem_limit, self.strategy, self.bloom_bits = memtable_entries, strategy, bloom_bits
        self.mem = {}                 # key -> (seq, value)
        self.seq = 0
        self.levels = [[]]            # leveled: levels[0] = L0 (newest last); tiered/none: one list
        self.cursor = {}              # leveled: next key to compact from each level
        self.user_bytes = 0
        self.disk_bytes_written = 0
        self.flushes = self.compactions = 0
        self.table_reads = self.bloom_checks = self.bloom_negatives = self.false_positives = 0
        self.gets = 0
        self.log = []
        self.target_table_bytes = None

    # writes ------------------------------------------------------------------
    def put(self, key, value):
        self._write(key, value)

    def delete(self, key):
        self._write(key, TOMBSTONE)

    def _write(self, key, value):
        self.seq += 1
        self.mem[key] = (self.seq, value)
        self.user_bytes += entry_bytes(key, value)
        if len(self.mem) >= self.mem_limit:
            self.flush()

    def flush(self):
        if not self.mem:
            return
        items = [(k, s, v) for k, (s, v) in sorted(self.mem.items())]
        t = SSTable(items, self.bloom_bits)
        if self.target_table_bytes is None:
            self.target_table_bytes = t.bytes
        self.disk_bytes_written += t.bytes
        self.flushes += 1
        self.mem = {}
        self.levels[0].append(t)
        self.log.append("flush memtable -> {} ({} entries)".format(t, len(t.keys)))
        self.compact()

    # compaction --------------------------------------------------------------
    def compact(self):
        if self.strategy == "leveled":
            self._compact_leveled()
        elif self.strategy == "tiered":
            self._compact_tiered()

    def _write_tables(self, items, split):
        """Turn merged items into tables of about target size. Counts bytes written."""
        tables, chunk, size = [], [], 0
        for it in items:
            chunk.append(it)
            size += entry_bytes(it[0], it[2])
            if split and size >= self.target_table_bytes:
                tables.append(SSTable(chunk, self.bloom_bits))
                chunk, size = [], 0
        if chunk:
            tables.append(SSTable(chunk, self.bloom_bits))
        self.disk_bytes_written += sum(t.bytes for t in tables)
        return tables

    def _level_limit(self, n):
        return self.target_table_bytes * L0_LIMIT * LEVEL_RATIO ** (n - 1)

    def _is_bottom(self, n):
        return all(not lvl for lvl in self.levels[n + 1:])

    def _compact_leveled(self):
        n = 0
        while n < len(self.levels):
            lvl = self.levels[n]
            if n == 0:
                over = len(lvl) >= L0_LIMIT
            else:
                over = sum(t.bytes for t in lvl) > self._level_limit(n)
            if not over:
                n += 1
                continue
            if n + 1 == len(self.levels):
                self.levels.append([])
            nxt = self.levels[n + 1]
            if n == 0:
                inputs = list(lvl)
            else:                                     # pick one table, round-robin by key
                start = self.cursor.get(n, "")
                cands = [t for t in lvl if t.min > start] or lvl
                inputs = [min(cands, key=lambda t: t.min)]
                self.cursor[n] = inputs[0].max
            lo, hi = min(t.min for t in inputs), max(t.max for t in inputs)
            overlap = [t for t in nxt if not (t.max < lo or t.min > hi)]
            merged = merge(inputs + overlap, drop_tombstones=self._is_bottom(n + 1))
            out = self._write_tables(merged, split=True)
            self.levels[n] = [t for t in lvl if t not in inputs]
            keep = [t for t in nxt if t not in overlap]
            self.levels[n + 1] = sorted(keep + out, key=lambda t: t.min)
            self.compactions += 1
            self.log.append("compact L{} {} + L{} {} -> L{} {}".format(
                n, inputs, n + 1, overlap, n + 1, out))
            # stay on this level: it may still be over its limit

    def _compact_tiered(self):
        while True:
            tables = self.levels[0]
            tiers = {}
            for t in tables:
                tier = int(math.log(max(1, t.bytes / self.target_table_bytes), TIER_FANIN) + 1e-9)
                tiers.setdefault(tier, []).append(t)
            full = [ts for _, ts in sorted(tiers.items()) if len(ts) >= TIER_FANIN]
            if not full:
                return
            inputs = full[0][:TIER_FANIN]
            # a tombstone may only go when no table outside the merge can hold an older version
            merged = merge(inputs, drop_tombstones=len(inputs) == len(tables))
            out = self._write_tables(merged, split=False)
            rest = [t for t in tables if t not in inputs]
            self.levels[0] = sorted(rest + out, key=lambda t: t.max_seq)
            self.compactions += 1
            self.log.append("merge tier {} -> {}".format(inputs, out))

    # reads -------------------------------------------------------------------
    def _candidates(self, key):
        """Tables that might hold key, in the order they must be searched (newest first)."""
        if self.strategy == "leveled":
            for t in reversed(self.levels[0]):
                if t.min <= key <= t.max:
                    yield t
            for lvl in self.levels[1:]:
                i = bisect.bisect_right([t.min for t in lvl], key) - 1
                if i >= 0 and lvl[i].max >= key:
                    yield lvl[i]
        else:
            for t in sorted(self.levels[0], key=lambda t: -t.max_seq):
                if t.min <= key <= t.max:
                    yield t

    def get(self, key):
        self.gets += 1
        if key in self.mem:
            return self.mem[key][1]
        for t in self._candidates(key):
            if t.bloom is not None:
                self.bloom_checks += 1
                if not t.bloom.may_contain(key):
                    self.bloom_negatives += 1
                    continue
            self.table_reads += 1
            found, _, v = t.lookup(key)
            if found:
                return v
            if t.bloom is not None:
                self.false_positives += 1
        return None

    def scan(self, lo, hi):
        """All live (key, value) with lo <= key < hi, newest version wins."""
        best = {}
        for t in self.tables():
            for k, s, v in t.items():
                if lo <= k < hi and (k not in best or s > best[k][0]):
                    best[k] = (s, v)
        for k, (s, v) in self.mem.items():
            if lo <= k < hi:
                best[k] = (s, v)
        return [(k, v) for k, (s, v) in sorted(best.items()) if v is not TOMBSTONE]

    # measures ----------------------------------------------------------------
    def tables(self):
        return [t for lvl in self.levels for t in lvl]

    def disk_bytes(self):
        return sum(t.bytes for t in self.tables())

    def live_bytes(self):
        latest = {}
        for t in self.tables():
            for k, s, v in t.items():
                if k not in latest or s > latest[k][0]:
                    latest[k] = (s, v)
        for k, (s, v) in self.mem.items():
            latest[k] = (s, v)
        return sum(entry_bytes(k, v) for k, (s, v) in latest.items() if v is not TOMBSTONE)

    def shape(self):
        if self.strategy == "leveled":
            return " ".join("L{}:{}".format(i, len(l)) for i, l in enumerate(self.levels) if l or i == 0)
        return "{} tables".format(len(self.levels[0]))


# --------------------------------------------------------------------- output
def print_table(headers, rows):
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  ".join(str(h).rjust(w) for h, w in zip(headers, widths)))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print("  ".join(str(c).rjust(w) for c, w in zip(r, widths)))


def workload(tree, ops, keys, value_size, delete_frac, rng):
    value = "x" * value_size
    for _ in range(ops):
        k = "user%06d" % rng.randrange(keys)
        if rng.random() < delete_frac:
            tree.delete(k)
        else:
            tree.put(k, value)
    tree.flush()


def measure(strategy, args, bloom_bits):
    rng = random.Random(args.seed)
    t = LSMTree(args.memtable, strategy, bloom_bits)
    workload(t, args.ops, args.keys, args.value_size, args.deletes, rng)
    # reads: keys that were written at least once, and keys that never existed
    t.table_reads = t.bloom_checks = t.false_positives = t.bloom_negatives = 0
    for _ in range(args.reads):
        t.get("user%06d" % rng.randrange(args.keys))
    hit_reads = t.table_reads / args.reads
    t.table_reads = t.false_positives = 0
    checks0 = t.bloom_checks
    for _ in range(args.reads):
        t.get("user%06dx" % rng.randrange(args.keys))     # never written, but inside the key range
    miss_reads = t.table_reads / args.reads
    fp_rate = (t.false_positives / (t.bloom_checks - checks0)) if bloom_bits and t.bloom_checks > checks0 else None
    return [strategy, bloom_bits, t.shape(), t.flushes, t.compactions,
            "{:.1f}".format(t.disk_bytes_written / t.user_bytes),
            "{:.2f}".format(hit_reads), "{:.2f}".format(miss_reads),
            "{:.2f}".format(t.disk_bytes() / t.live_bytes()),
            "-" if fp_rate is None else "{:.1%}".format(fp_rate)]


def cmd_compare(args):
    print("{:,} writes ({:.0%} deletes) over {:,} keys, {}-byte values, memtable {:,} entries.".format(
        args.ops, args.deletes, args.keys, args.value_size, args.memtable))
    print("Reads: {:,} gets of written keys and {:,} gets of keys never written.\n".format(args.reads, args.reads))
    rows = [measure(s, args, args.bloom_bits) for s in args.strategies]
    print_table(["strategy", "bloom bits", "shape", "flushes", "compactions", "write amp",
                 "reads/get (hit)", "reads/get (miss)", "space amp", "bloom FP"], rows)


def cmd_demo(args):
    t = LSMTree(memtable_entries=4, strategy=args.strategy, bloom_bits=10)
    rng = random.Random(args.seed)
    for i in range(args.ops):
        k = "k%02d" % rng.randrange(20)
        if rng.random() < 0.15:
            t.delete(k)
            what = "delete " + k
        else:
            t.put(k, "v%d" % i)
            what = "put {}=v{}".format(k, i)
        if t.log:
            print("{:>3}. {:<14} {}".format(i + 1, what, " | ".join(t.log)))
            print("     shape: {}".format(t.shape()))
            t.log.clear()
    print("\nMemtable: {}".format(sorted(t.mem)))
    for i, lvl in enumerate(t.levels):
        print("{}: {}".format("L%d" % i if args.strategy == "leveled" else "tables", lvl))
    print("\nLookups (memtable first, then tables newest to oldest):")
    rows = []
    for k in ("k01", "k05", "k07", "k13", "k15", "k18"):
        t.table_reads = t.bloom_checks = t.bloom_negatives = 0
        in_mem = k in t.mem
        v = t.get(k)
        rows.append([k, "deleted/absent" if v is None else v, "yes" if in_mem else "no",
                     t.bloom_checks, t.bloom_negatives, t.table_reads])
    print_table(["key", "result", "in memtable", "bloom checks", "skipped by bloom", "tables read"], rows)


def main():
    ap = argparse.ArgumentParser(description="An LSM tree with amplification counters.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="small tree: print every flush and compaction")
    d.add_argument("--ops", type=int, default=40)
    d.add_argument("--strategy", choices=["leveled", "tiered", "none"], default="leveled")
    c = sub.add_parser("compare", help="write, read and space amplification per strategy")
    c.add_argument("--strategies", nargs="+", choices=["leveled", "tiered", "none"],
                   default=["leveled", "tiered", "none"])
    c.add_argument("--ops", type=int, default=100_000)
    c.add_argument("--keys", type=int, default=20_000, help="distinct keys written")
    c.add_argument("--value-size", type=int, default=100)
    c.add_argument("--deletes", type=float, default=0.05)
    c.add_argument("--memtable", type=int, default=1000, help="entries per memtable")
    c.add_argument("--reads", type=int, default=2000)
    c.add_argument("--bloom-bits", type=int, default=10, help="bits per key; 0 disables Bloom filters")
    for p in (d, c):
        p.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    {"demo": cmd_demo, "compare": cmd_compare}[args.cmd](args)


if __name__ == "__main__":
    main()
