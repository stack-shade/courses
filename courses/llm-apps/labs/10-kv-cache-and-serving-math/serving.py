#!/usr/bin/env python3
"""KV cache memory maths and a static vs continuous batching simulator.

Part 1 (memory): for a hypothetical 8-billion-parameter decoder model, compute
  weights      = parameters x bytes per weight
  KV per token = 2 (K and V) x layers x KV heads x head dim x bytes per value
  KV per seq   = KV per token x context length
  sequences    = (GPU memory - weights - reserve) / KV per sequence
The architecture numbers are typical of open models of this size but belong
to no specific model. GPU memory is a parameter (default 80 GB).

Part 2 (batching): a discrete-event simulation of one GPU serving requests.
Each decode step produces one token for every sequence in the batch and takes
  step time = base ms + per-sequence ms x batch size (+ prefill for joiners)
which mimics memory-bound decoding. All timings are illustrative.
  static      gather up to B requests (or wait --max-wait ms), run the batch
              until its LONGEST request finishes, then start the next batch
  continuous  after every step, finished requests leave and waiting
              requests join, up to B at a time

Usage:
  python3 serving.py                      # both parts with defaults
  python3 serving.py --part memory --kv-heads 32      # no grouped-query attention
  python3 serving.py --part batching --rate 12        # heavier load
  python3 serving.py --part batching --fixed-output   # every answer the same length
"""
from __future__ import annotations

import argparse
import random

GB = 1e9


def kv_bytes_per_token(layers, kv_heads, head_dim, kv_bytes) -> float:
    return 2 * layers * kv_heads * head_dim * kv_bytes


def memory_row(name, args, kv_heads, kv_bytes, w_bytes, context):
    weights = args.params * 1e9 * w_bytes
    per_tok = kv_bytes_per_token(args.layers, kv_heads, args.head_dim, kv_bytes)
    per_seq = per_tok * context
    free = args.gpu_gb * GB * (1 - args.reserve) - weights
    seqs = max(0, int(free // per_seq))
    return (f"{name:<28} {weights / GB:>7.1f} {per_tok / 1024:>9.0f} {per_seq / GB:>9.2f} "
            f"{max(free, 0) / GB:>8.1f} {seqs:>6}")


def part_memory(args) -> None:
    print(f"model: {args.params:g}B params, {args.layers} layers, {args.heads} query heads, "
          f"head dim {args.head_dim}; GPU {args.gpu_gb:g} GB, {args.reserve:.0%} reserved\n")
    print(f"{'configuration':<28} {'weights':>7} {'KV/token':>9} {'KV/seq':>9} {'KV room':>8} {'seqs':>6}")
    print(f"{'':<28} {'GB':>7} {'KiB':>9} {'GB':>9} {'GB':>8} {'fit':>6}")
    print("-" * 72)
    c = args.context
    rows = [
        (f"MHA ({args.heads} KV heads), 16-bit", args.heads, 2, 2, c),
        (f"GQA ({args.kv_heads} KV heads), 16-bit", args.kv_heads, 2, 2, c),
        ("GQA + 8-bit KV cache", args.kv_heads, 1, 2, c),
        ("GQA + 4-bit weights", args.kv_heads, 2, 0.5, c),
        (f"GQA, context {c * 4 // 1024}k", args.kv_heads, 2, 2, c * 4),
    ]
    for name, kvh, kvb, wb, ctx in rows:
        print(memory_row(name, args, kvh, kvb, wb, ctx))
    print(f"\ncontext {c:,} tokens per sequence unless stated; seqs fit = sequences at full "
          "context that fit at once")


def make_requests(args, rng):
    t, reqs = 0.0, []
    for i in range(args.requests):
        t += rng.expovariate(args.rate) * 1000  # ms
        if args.fixed_output:
            out = args.out_min + args.out_mean  # same mean as the long-tail case
        else:
            # mostly short answers, some long ones (illustrative long tail)
            out = int(min(args.out_max, args.out_min + rng.expovariate(1 / args.out_mean)))
        reqs.append({"id": i, "arrive": t, "out": out, "prompt": args.prompt_tokens})
    return reqs


def step_ms(args, batch: int, joiners: int) -> float:
    return args.base_ms + args.per_seq_ms * batch + joiners * args.prompt_tokens * args.prefill_ms_per_tok


def simulate(reqs, args, mode: str):
    waiting = []
    pending = list(reqs)
    active = []
    t = 0.0
    busy_slots = used_slots = 0
    while pending or waiting or active:
        while pending and pending[0]["arrive"] <= t:
            waiting.append(pending.pop(0))
        if not active:
            if not waiting:
                t = pending[0]["arrive"]
                continue
            if mode == "static" and len(waiting) < args.batch_size and pending:
                # wait for a full batch, but not longer than max-wait for the oldest
                deadline = waiting[0]["arrive"] + args.max_wait
                if pending[0]["arrive"] < deadline:
                    t = pending[0]["arrive"]
                    continue
                t = max(t, deadline)
        joiners = []
        if mode == "continuous" or not active:
            while waiting and len(active) < args.batch_size:
                r = waiting.pop(0)
                r["left"] = r["out"]
                active.append(r)
                joiners.append(r)
        width = args.batch_size if mode == "static" else len(active)  # static pads to full batch
        t += step_ms(args, width, len(joiners))
        busy_slots += args.batch_size
        for r in active:
            if r["left"] > 0:
                if r["left"] == r["out"]:
                    r["first"] = t
                r["left"] -= 1
                used_slots += 1
                if r["left"] == 0:
                    r["done"] = t
        if mode == "continuous":
            active = [r for r in active if r["left"] > 0]
        elif all(r["left"] == 0 for r in active):
            active = []
    lat = sorted(r["done"] - r["arrive"] for r in reqs)
    ttft = sorted(r["first"] - r["arrive"] for r in reqs)
    tokens = sum(r["out"] for r in reqs)
    span = max(r["done"] for r in reqs) - reqs[0]["arrive"]
    return {
        "tok_s": tokens / (span / 1000),
        "ttft_p50": ttft[len(ttft) // 2], "ttft_p95": ttft[int(len(ttft) * 0.95)],
        "lat_p50": lat[len(lat) // 2], "lat_p95": lat[int(len(lat) * 0.95)],
        "util": used_slots / busy_slots if busy_slots else 0.0,
    }


def part_batching(args) -> None:
    rng = random.Random(args.seed)
    base = make_requests(args, rng)
    outs = sorted(r["out"] for r in base)
    print(f"{args.requests} requests, {args.rate:g} req/s (Poisson), batch size {args.batch_size}, "
          f"output tokens median {outs[len(outs) // 2]} max {outs[-1]}")
    print(f"step = {args.base_ms:g} ms + {args.per_seq_ms:g} ms x batch; prefill "
          f"{args.prompt_tokens} tokens x {args.prefill_ms_per_tok:g} ms; static max wait {args.max_wait:g} ms\n")
    print(f"{'mode':<11} {'tokens/s':>8} {'TTFT p50':>9} {'TTFT p95':>9} {'latency p50':>12} "
          f"{'latency p95':>12} {'slot use':>9}")
    print("-" * 76)
    for mode in ("static", "continuous"):
        reqs = [dict(r) for r in base]
        m = simulate(reqs, args, mode)
        print(f"{mode:<11} {m['tok_s']:>8.0f} {m['ttft_p50'] / 1000:>8.2f}s {m['ttft_p95'] / 1000:>8.2f}s "
              f"{m['lat_p50'] / 1000:>11.2f}s {m['lat_p95'] / 1000:>11.2f}s {m['util']:>9.0%}")
    print("\nslot use = real tokens / (batch size x decode steps); the rest is padding or empty slots")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--part", choices=["memory", "batching", "both"], default="both")
    g = ap.add_argument_group("memory (hypothetical 8B model)")
    g.add_argument("--params", type=float, default=8, help="parameters in billions (default 8)")
    g.add_argument("--layers", type=int, default=32, help="default 32")
    g.add_argument("--heads", type=int, default=32, help="query heads (default 32)")
    g.add_argument("--kv-heads", type=int, default=8, help="KV heads with GQA (default 8)")
    g.add_argument("--head-dim", type=int, default=128, help="default 128")
    g.add_argument("--context", type=int, default=8192, help="tokens per sequence (default 8192)")
    g.add_argument("--gpu-gb", type=float, default=80, help="GPU memory in GB (default 80)")
    g.add_argument("--reserve", type=float, default=0.1,
                   help="share of GPU memory kept for activations and runtime (default 0.1)")
    s = ap.add_argument_group("batching simulation (illustrative timings)")
    s.add_argument("--requests", type=int, default=400, help="default 400")
    s.add_argument("--rate", type=float, default=3, help="arrivals per second (default 3)")
    s.add_argument("--batch-size", type=int, default=16, help="max sequences per batch (default 16)")
    s.add_argument("--out-min", type=int, default=20, help="shortest answer in tokens (default 20)")
    s.add_argument("--out-mean", type=int, default=150, help="mean extra tokens above the minimum (default 150)")
    s.add_argument("--out-max", type=int, default=1000, help="longest answer in tokens (default 1000)")
    s.add_argument("--fixed-output", action="store_true",
                   help="every answer is out-min + out-mean tokens long")
    s.add_argument("--prompt-tokens", type=int, default=500, help="prompt length (default 500)")
    s.add_argument("--base-ms", type=float, default=15, help="fixed cost per decode step (default 15)")
    s.add_argument("--per-seq-ms", type=float, default=0.5, help="extra cost per sequence per step (default 0.5)")
    s.add_argument("--prefill-ms-per-tok", type=float, default=0.02, help="prefill cost (default 0.02)")
    s.add_argument("--max-wait", type=float, default=200, help="static batching: max wait to fill a batch, ms")
    s.add_argument("--seed", type=int, default=1, help="random seed (default 1)")
    args = ap.parse_args()

    if args.part in ("memory", "both"):
        part_memory(args)
    if args.part == "both":
        print()
    if args.part in ("batching", "both"):
        part_batching(args)


if __name__ == "__main__":
    main()
