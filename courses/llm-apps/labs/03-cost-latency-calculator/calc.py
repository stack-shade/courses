#!/usr/bin/env python3
"""Cost and latency calculator for LLM requests.

Models one request type (a fixed prompt prefix + a variable part + an answer)
and prints cost per request, cost per month, time to first token (TTFT) and
total latency. Then it compares the savings from prompt caching, a shorter
answer, a smaller model and an offline batch discount.

ALL PRICES ARE HYPOTHETICAL and all speeds are illustrative. They are round
numbers chosen to make the arithmetic easy to follow. Look up your provider's
current prices and measure your own latency before you rely on any result.

Latency model (simplified):
  TTFT  = overhead + uncached input tokens / prefill speed
  total = TTFT + output tokens / decode speed
Cached prefix tokens are treated as free to prefill (illustrative).

Cost model:
  input  = uncached tokens * input price
         + cached tokens   * input price * cache-read multiplier
         + on a cache miss, the prefix is charged at the cache-write multiplier
  output = output tokens * output price

Usage:
  python3 calc.py                              # default scenario table
  python3 calc.py --model large                # the larger hypothetical model
  python3 calc.py --cache-hit 0.1              # caching rarely hits
  python3 calc.py --output-tokens 2000         # long answers
  python3 calc.py --sweep output               # latency vs answer length
"""
from __future__ import annotations

import argparse

# Hypothetical prices (dollars per million tokens) and illustrative speeds.
MODELS = {
    "small": {"in": 0.20, "out": 0.80, "prefill_tps": 20000, "decode_tps": 150},
    "large": {"in": 3.00, "out": 15.00, "prefill_tps": 5000, "decode_tps": 50},
}


def request(m: dict, prefix: int, variable: int, output: int, cache_hit: float,
            cache_read: float, cache_write: float, overhead_ms: float, discount: float = 0.0):
    """Return expected cost ($) and latency (ms) for one request.

    cache_hit is the probability that the prefix is already cached.
    """
    p_in, p_out = m["in"] / 1e6, m["out"] / 1e6
    if cache_hit > 0:
        prefix_cost = prefix * p_in * (cache_hit * cache_read + (1 - cache_hit) * cache_write)
        prefill_tokens = variable + (1 - cache_hit) * prefix
    else:
        prefix_cost = prefix * p_in
        prefill_tokens = variable + prefix
    in_cost = prefix_cost + variable * p_in
    out_cost = output * p_out
    cost = (in_cost + out_cost) * (1 - discount)
    ttft = overhead_ms + prefill_tokens / m["prefill_tps"] * 1000
    total = ttft + output / m["decode_tps"] * 1000
    return {"in": in_cost * (1 - discount), "out": out_cost * (1 - discount),
            "cost": cost, "ttft": ttft, "total": total}


def money(x: float) -> str:
    return f"${x:,.0f}" if x >= 100 else f"${x:,.2f}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", choices=sorted(MODELS), default="small",
                    help="hypothetical model tier (default small)")
    ap.add_argument("--prefix-tokens", type=int, default=3000,
                    help="shared prompt prefix: instructions, examples, tools (default 3000)")
    ap.add_argument("--input-tokens", type=int, default=1000,
                    help="per-request input: user message, retrieved text (default 1000)")
    ap.add_argument("--output-tokens", type=int, default=400, help="answer length (default 400)")
    ap.add_argument("--short-output", type=int, default=150,
                    help="answer length in the 'shorter answer' scenario (default 150)")
    ap.add_argument("--requests-per-day", type=int, default=50000, help="default 50000")
    ap.add_argument("--cache-hit", type=float, default=0.9,
                    help="share of requests whose prefix is already cached (default 0.9)")
    ap.add_argument("--cache-read", type=float, default=0.1,
                    help="price multiplier for cached input tokens (hypothetical, default 0.1)")
    ap.add_argument("--cache-write", type=float, default=1.25,
                    help="price multiplier when the prefix is written to cache (hypothetical, default 1.25)")
    ap.add_argument("--batch-discount", type=float, default=0.5,
                    help="discount for offline batch jobs (hypothetical, default 0.5)")
    ap.add_argument("--overhead-ms", type=float, default=300,
                    help="network + queueing time before prefill starts (default 300)")
    ap.add_argument("--sweep", choices=["output", "input"],
                    help="print latency and cost as one size grows")
    args = ap.parse_args()

    m = MODELS[args.model]
    common = dict(cache_read=args.cache_read, cache_write=args.cache_write,
                  overhead_ms=args.overhead_ms)
    month = args.requests_per_day * 30

    print(f"model={args.model} (hypothetical: ${m['in']:.2f} in / ${m['out']:.2f} out per 1M tokens, "
          f"prefill {m['prefill_tps']:,} tok/s, decode {m['decode_tps']} tok/s)")
    print(f"request: prefix {args.prefix_tokens:,} + input {args.input_tokens:,} -> output "
          f"{args.output_tokens:,} tokens; {args.requests_per_day:,} requests/day "
          f"({month:,}/month)")

    if args.sweep:
        key = "output_tokens" if args.sweep == "output" else "input_tokens"
        sizes = [50, 100, 200, 400, 800, 1600, 3200] if args.sweep == "output" else \
            [500, 2000, 8000, 32000, 64000, 128000]
        print(f"\nsweep of {args.sweep} tokens (no caching)\n")
        print(f"{args.sweep + ' tok':>11} {'$/request':>10} {'$/month':>10} {'TTFT ms':>8} {'total ms':>9}")
        print("-" * 52)
        for n in sizes:
            v = vars(args).copy()
            v[key] = n
            r = request(m, v["prefix_tokens"], v["input_tokens"], v["output_tokens"], 0.0, **common)
            print(f"{n:>11,} {r['cost']:>10.5f} {money(r['cost'] * month):>10} "
                  f"{r['ttft']:>8.0f} {r['total']:>9.0f}")
        return

    other = "small" if args.model == "large" else "large"
    scenarios = [
        ("baseline", m, args.output_tokens, 0.0, 0.0),
        (f"prompt caching ({args.cache_hit:.0%} hit)", m, args.output_tokens, args.cache_hit, 0.0),
        (f"shorter answer ({args.short_output})", m, args.short_output, 0.0, 0.0),
        (f"{other} model", MODELS[other], args.output_tokens, 0.0, 0.0),
        (f"batch ({args.batch_discount:.0%} off, offline)", m, args.output_tokens, 0.0,
         args.batch_discount),
        ("caching + shorter answer", m, args.short_output, args.cache_hit, 0.0),
    ]
    base = None
    print()
    print(f"{'scenario':<30} {'in $/req':>9} {'out $/req':>9} {'$/month':>9} {'vs base':>7} "
          f"{'TTFT ms':>8} {'total ms':>9}")
    print("-" * 87)
    for name, mm, out, hit, disc in scenarios:
        r = request(mm, args.prefix_tokens, args.input_tokens, out, hit, discount=disc, **common)
        if base is None:
            base = r["cost"]
        ratio = r["cost"] / base
        lat = ("hours", "hours") if disc else (f"{r['ttft']:.0f}", f"{r['total']:.0f}")
        print(f"{name:<30} {r['in']:>9.5f} {r['out']:>9.5f} {money(r['cost'] * month):>9} "
              f"{ratio:>6.2f}x {lat[0]:>8} {lat[1]:>9}")
    print("\nvs base = cost as a multiple of baseline; batch jobs finish within hours, not interactively")


if __name__ == "__main__":
    main()
