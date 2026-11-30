#!/usr/bin/env python3
"""A small eval harness: run two prompt variants over an eval set and score them.

The eval set is 24 questions for a support assistant of a made-up online shop,
each with a reference answer, accepted aliases and a plausible wrong answer.

There is no real model. Each prompt variant is a seeded simulation that, for
every question, returns one of four kinds of answer:
  terse    the reference answer, bare            ("30 days")
  verbose  the right answer inside a sentence    ("Thanks for asking! ...")
  wrong    the plausible wrong answer            ("14 days")
  hedge    a non-answer                          ("I'm not sure, ...")
Variant A (a short prompt) is often terse but more often wrong.
Variant B (a prompt with the policy text) is right more often but chattier.
Some questions are "hard": both variants are more likely to be wrong on them.
All rates are illustrative.

Three scorers:
  exact   normalised output equals the reference or an alias
  fuzzy   an alias appears in the output, or token F1 >= --fuzzy
  rubric  all checks pass: correct fact, no wrong fact, <= --max-words words,
          no hedging

Usage:
  python3 evals.py                       # compare A and B on all 24 cases
  python3 evals.py --show-cases          # per-case outputs and scores
  python3 evals.py --cases 6 --seed 3    # a tiny eval set
  python3 evals.py --fuzzy 0.5           # a lax fuzzy threshold
"""
from __future__ import annotations

import argparse
import random
import re

# (question, reference, aliases, wrong answer, hard?)
CASES = [
    ("How long do I have to return an item?", "30 days", ["thirty days", "30-day"], "14 days", False),
    ("Do you ship to Canada?", "yes", ["we ship to canada"], "no", False),
    ("What is the standard delivery time?", "3 to 5 business days", ["3-5 business days"], "1 to 2 business days", False),
    ("Is express shipping available?", "yes", ["express shipping is available"], "no", False),
    ("How much is standard shipping?", "free over 50 dollars", ["free for orders over 50 dollars"], "free over 100 dollars", True),
    ("Can I change my delivery address after ordering?", "within 1 hour", ["within one hour"], "within 24 hours", True),
    ("Which payment methods do you accept?", "card and bank transfer", ["cards and bank transfer"], "card only", False),
    ("Do gift cards expire?", "no", ["they do not expire", "gift cards do not expire"], "after 12 months", False),
    ("How do I reset my password?", "use the forgot password link", ["forgot password link"], "contact support", False),
    ("Can I cancel an order?", "before it ships", ["until it ships"], "within 30 days", True),
    ("Who pays for return shipping?", "the shop", ["we do", "we pay"], "the customer", True),
    ("How long does a refund take?", "5 business days", ["five business days"], "10 business days", False),
    ("Do you price match?", "no", ["we do not price match"], "yes", False),
    ("Is there a warranty on electronics?", "2 years", ["two years", "24 months"], "1 year", False),
    ("Can I buy without an account?", "yes", ["guest checkout is available"], "no", False),
    ("What is the minimum order?", "no minimum", ["there is no minimum"], "10 dollars", False),
    ("Do you ship to PO boxes?", "no", ["we do not ship to po boxes"], "yes", True),
    ("How do I track my order?", "use the link in the shipping email", ["link in the shipping email"], "call support", False),
    ("Can I return a sale item?", "yes within 14 days", ["within 14 days"], "no", True),
    ("Do you offer student discounts?", "10 percent", ["10%", "ten percent"], "15 percent", False),
    ("Is my card stored?", "only if you choose to save it", ["only if you save it"], "always", True),
    ("What time does support open?", "9 am", ["9am", "9:00"], "8 am", False),
    ("Can I order by phone?", "no", ["phone orders are not available"], "yes", False),
    ("How many items can I return at once?", "no limit", ["there is no limit"], "5 items", False),
]

# Probabilities of (terse, verbose, wrong, hedge). Illustrative.
VARIANTS = {
    "A": {"easy": (0.70, 0.05, 0.17, 0.08), "hard": (0.45, 0.05, 0.40, 0.10)},
    "B": {"easy": (0.30, 0.55, 0.10, 0.05), "hard": (0.20, 0.40, 0.30, 0.10)},
}
KINDS = ("terse", "verbose", "wrong", "hedge")
HEDGES = ("not sure", "contact support", "i cannot")


def respond(case, variant: str, rng: random.Random) -> tuple[str, str]:
    q, ref, aliases, wrong, hard = case
    probs = VARIANTS[variant]["hard" if hard else "easy"]
    kind = rng.choices(KINDS, probs)[0]
    if kind == "terse":
        return kind, ref.capitalize() + "."
    if kind == "verbose":
        return kind, f"Thanks for asking! Under our policy the answer is {ref}. Anything else?"
    if kind == "wrong":
        return kind, wrong.capitalize() + "."
    return kind, "I'm not sure about that. Please contact support for help."


def norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9% ]", " ", s.lower()).split())


def token_f1(a: str, b: str) -> float:
    ta, tb = norm(a).split(), norm(b).split()
    common = sum(min(ta.count(t), tb.count(t)) for t in set(ta))
    if not common:
        return 0.0
    p, r = common / len(ta), common / len(tb)
    return 2 * p * r / (p + r)


def contains(text: str, phrase: str) -> bool:
    return re.search(r"\b" + re.escape(norm(phrase)) + r"\b", norm(text)) is not None


def score_exact(out, case, args) -> bool:
    return norm(out) in {norm(case[1])} | {norm(a) for a in case[2]}


def score_fuzzy(out, case, args) -> bool:
    golds = [case[1]] + case[2]
    return any(contains(out, g) for g in golds) or \
        max(token_f1(out, g) for g in golds) >= args.fuzzy


def score_rubric(out, case, args) -> bool:
    golds = [case[1]] + case[2]
    correct = any(contains(out, g) for g in golds)
    no_wrong = not contains(out, case[3]) or any(contains(case[3], g) for g in golds)
    short = len(out.split()) <= args.max_words
    no_hedge = not any(h in out.lower() for h in HEDGES)
    return correct and no_wrong and short and no_hedge


SCORERS = [("exact", score_exact), ("fuzzy", score_fuzzy), ("rubric", score_rubric)]


def run(cases, variant, args, seed):
    rng = random.Random(f"{seed}-{variant}")
    rows = []
    for case in cases:
        kind, out = respond(case, variant, rng)
        rows.append((kind, out, {n: f(out, case, args) for n, f in SCORERS}))
    return rows


def bootstrap_diff(a: list[bool], b: list[bool], seed: int, n: int = 2000):
    """Paired bootstrap: 95% interval for mean(b) - mean(a)."""
    rng = random.Random(seed)
    idx = range(len(a))
    diffs = []
    for _ in range(n):
        s = [rng.choice(idx) for _ in idx]
        diffs.append(sum(b[i] - a[i] for i in s) / len(s))
    diffs.sort()
    return diffs[int(0.025 * n)], diffs[int(0.975 * n)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cases", type=int, default=len(CASES), help=f"use the first N cases (default {len(CASES)})")
    ap.add_argument("--fuzzy", type=float, default=0.8, help="token F1 threshold for fuzzy match (default 0.8)")
    ap.add_argument("--max-words", type=int, default=25, help="rubric length limit in words (default 25)")
    ap.add_argument("--show-cases", action="store_true", help="print every case with both outputs")
    ap.add_argument("--seeds", type=int, default=1, help="repeat the whole eval with N seeds (default 1)")
    ap.add_argument("--seed", type=int, default=2, help="random seed (default 2)")
    args = ap.parse_args()
    cases = CASES[:args.cases]

    if args.seeds > 1:
        print(f"{len(cases)} cases, rubric pass rate per seed\n")
        print(f"{'seed':>4} {'A':>6} {'B':>6} {'B - A':>7}  winner")
        print("-" * 34)
        for s in range(args.seed, args.seed + args.seeds):
            a = [r[2]["rubric"] for r in run(cases, "A", args, s)]
            b = [r[2]["rubric"] for r in run(cases, "B", args, s)]
            pa, pb = sum(a) / len(a), sum(b) / len(b)
            win = "B" if pb > pa else "A" if pa > pb else "tie"
            print(f"{s:>4} {pa:>6.0%} {pb:>6.0%} {pb - pa:>+7.0%}  {win}")
        return

    ra, rb = run(cases, "A", args, args.seed), run(cases, "B", args, args.seed)

    if args.show_cases:
        print(f"{'#':>2} {'kind A':<7} {'E F R':<5}  {'kind B':<7} {'E F R':<5}  question")
        print("-" * 78)
        for i, (case, a, b) in enumerate(zip(cases, ra, rb), 1):
            fa = " ".join("Y" if a[2][n] else "." for n, _ in SCORERS)
            fb = " ".join("Y" if b[2][n] else "." for n, _ in SCORERS)
            print(f"{i:>2} {a[0]:<7} {fa:<5}  {b[0]:<7} {fb:<5}  {case[0]}")
        print("\nE F R = exact, fuzzy, rubric (Y = pass)\n")

    print(f"{len(cases)} cases, seed={args.seed}, fuzzy F1 >= {args.fuzzy}, "
          f"rubric max {args.max_words} words\n")
    print(f"{'scorer':<7} {'A':>6} {'B':>6} {'B - A':>7} {'95% CI of B - A':>18}  verdict")
    print("-" * 62)
    for name, _ in SCORERS:
        a = [r[2][name] for r in ra]
        b = [r[2][name] for r in rb]
        pa, pb = sum(a) / len(a), sum(b) / len(b)
        lo, hi = bootstrap_diff(a, b, args.seed)
        verdict = "B better" if lo > 0 else "A better" if hi < 0 else "unclear"
        print(f"{name:<7} {pa:>6.0%} {pb:>6.0%} {pb - pa:>+7.0%} {f'[{lo:+.0%}, {hi:+.0%}]':>18}  {verdict}")

    ta = sum(r[0] in ("terse", "verbose") for r in ra) / len(ra)
    tb = sum(r[0] in ("terse", "verbose") for r in rb) / len(rb)
    print(f"{'truth':<7} {ta:>6.0%} {tb:>6.0%} {tb - ta:>+7.0%}  (share of answers that are actually right)")

    print("\nwhat each variant actually said (hidden truth of the simulation)")
    print(f"{'variant':<8}" + "".join(f"{k:>8}" for k in KINDS))
    for v, rows in (("A", ra), ("B", rb)):
        print(f"{v:<8}" + "".join(f"{sum(r[0] == k for r in rows):>8}" for k in KINDS))


if __name__ == "__main__":
    main()
