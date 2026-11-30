#!/usr/bin/env python3
"""At-least-once delivery meets a payment consumer.

A broker delivers "charge" messages at least once. Some deliveries are
duplicated (an ack was lost, or a consumer crashed after charging but before
acking). Some duplicates arrive at two consumers at nearly the same time.

The consumer runs in one of three modes:
  none          charge every delivery (no deduplication)
  check-then-act  look up the idempotency key, charge, then record the key
                (two concurrent duplicates can both pass the check)
  atomic        insert the key with a unique constraint first; only the
                delivery that wins the insert charges (the pattern to use)

Deterministic: same flags and --seed give the same output.

Usage:
  python3 idempotent_consumer.py                      # compare all modes
  python3 idempotent_consumer.py --dup-rate 0.10      # more redeliveries
  python3 idempotent_consumer.py --concurrent 0.0     # duplicates never overlap
  python3 idempotent_consumer.py --mode none --no-idempotency
"""
from __future__ import annotations

import argparse
import random

MODES = ["none", "check-then-act", "atomic"]


def deliveries(args):
    """Yield (message_id, amount_cents, concurrent_with_previous) per delivery."""
    rng = random.Random(args.seed)
    for msg_id in range(args.messages):
        amount = rng.randint(500, 20000)  # 5.00 to 200.00 in cents, illustrative
        yield msg_id, amount, False
        # a message can be redelivered more than once
        while rng.random() < args.dup_rate:
            yield msg_id, amount, rng.random() < args.concurrent


def run(args, mode: str):
    charged: dict[int, int] = {}       # message id -> number of charges executed
    keys: set[int] = set()             # idempotency-key table
    total_deliveries = 0
    overcharge = 0
    skipped = 0
    for msg_id, amount, concurrent in deliveries(args):
        total_deliveries += 1
        if mode == "none":
            do_charge = True
        elif mode == "check-then-act":
            # Read, charge, then write the key. A concurrent duplicate reads the
            # table before the first consumer wrote its key, so it sees "absent".
            seen = msg_id in keys and not concurrent
            do_charge = not seen
            keys.add(msg_id)
        else:  # atomic: INSERT ... ON CONFLICT DO NOTHING, charge only if inserted
            inserted = msg_id not in keys
            keys.add(msg_id)
            do_charge = inserted
        if do_charge:
            charged[msg_id] = charged.get(msg_id, 0) + 1
            if charged[msg_id] > 1:
                overcharge += amount
        else:
            skipped += 1
    doubles = sum(1 for n in charged.values() if n > 1)
    extra = sum(n - 1 for n in charged.values() if n > 1)
    return total_deliveries, sum(charged.values()), skipped, doubles, extra, overcharge


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=MODES + ["all"], default="all")
    ap.add_argument("--no-idempotency", action="store_true", help="shortcut for --mode none")
    ap.add_argument("--messages", type=int, default=100_000, help="unique charge messages")
    ap.add_argument("--dup-rate", type=float, default=0.02, help="chance a delivery is followed by a redelivery")
    ap.add_argument("--concurrent", type=float, default=0.3, help="chance a redelivery overlaps the previous delivery in time")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    modes = ["none"] if args.no_idempotency else (MODES if args.mode == "all" else [args.mode])

    print(f"messages={args.messages}  dup_rate={args.dup_rate:.0%}  concurrent duplicates={args.concurrent:.0%}")
    print()
    header = (f"{'mode':<15} {'deliveries':>10} {'charges':>8} {'deduped':>8} "
              f"{'double-charged':>15} {'extra charges':>14} {'overcharged':>12}")
    print(header)
    print("-" * len(header))
    for m in modes:
        d, c, s, doubles, extra, over = run(args, m)
        print(f"{m:<15} {d:>10} {c:>8} {s:>8} {doubles:>15} {extra:>14} {over / 100:>12,.2f}")


if __name__ == "__main__":
    main()
