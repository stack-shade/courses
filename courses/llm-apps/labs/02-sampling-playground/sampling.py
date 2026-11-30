#!/usr/bin/env python3
"""Sampling playground: temperature, top-k and top-p on fixed logits.

Part 1 (default) uses one fixed set of logits: the scores a model might give
to 12 candidate next tokens after the prompt "The weather today is". It shows
how temperature, top-k and top-p change the probabilities, then draws many
samples and reports how diverse they are.

Part 2 (--generate) runs a tiny bigram model trained on a few original
sentences. It generates text token by token with the same sampling settings,
so you can see repetition loops (low temperature) and nonsense (high
temperature). The bigram model is a stand-in for a real LLM: it only looks
at the previous word, but sampling works the same way on top of any model.

All logits are illustrative. Results are deterministic for a given --seed.

Usage:
  python3 sampling.py                                  # compare presets
  python3 sampling.py --temperature 0.7 --top-p 0.9    # one setting in detail
  python3 sampling.py --generate                       # bigram text generation
  python3 sampling.py --generate --temperature 0       # greedy: watch it loop
"""
from __future__ import annotations

import argparse
import math
import random
from collections import Counter, defaultdict

# Illustrative logits for the next token after "The weather today is".
LOGITS = {
    "sunny": 4.0, "warm": 3.6, "cold": 3.3, "nice": 3.0, "cloudy": 2.8,
    "rainy": 2.5, "perfect": 1.8, "terrible": 1.2, "strange": 0.5,
    "purple": -1.0, "banana": -2.5, "the": -3.0,
}

PRESETS = [
    ("greedy (T=0)", 0.0, 0, 1.0),
    ("T=0.5", 0.5, 0, 1.0),
    ("T=1.0", 1.0, 0, 1.0),
    ("T=1.5", 1.5, 0, 1.0),
    ("T=1.0 top-k=3", 1.0, 3, 1.0),
    ("T=1.0 top-p=0.9", 1.0, 0, 0.9),
    ("T=1.5 top-p=0.9", 1.5, 0, 0.9),
]

CORPUS = """
the cat sat on the mat and the dog sat on the rug .
the dog ran to the park and the cat ran to the house .
a bird sang in the tree and the cat looked at the bird .
the sun was warm and the park was quiet in the morning .
the dog slept on the rug and the cat slept in the sun .
"""


def softmax(logits: dict[str, float], temperature: float) -> dict[str, float]:
    """Softmax with temperature. T=0 puts all mass on the argmax (greedy)."""
    if temperature <= 0:
        best = max(logits, key=logits.get)
        return {t: (1.0 if t == best else 0.0) for t in logits}
    m = max(logits.values())
    exps = {t: math.exp((v - m) / temperature) for t, v in logits.items()}
    z = sum(exps.values())
    return {t: e / z for t, e in exps.items()}


def filter_top_k(probs: dict[str, float], k: int) -> dict[str, float]:
    if k <= 0 or k >= len(probs):
        return probs
    keep = sorted(probs, key=probs.get, reverse=True)[:k]
    z = sum(probs[t] for t in keep)
    return {t: (probs[t] / z if t in keep else 0.0) for t in probs}


def filter_top_p(probs: dict[str, float], p: float) -> dict[str, float]:
    """Nucleus sampling: keep the smallest set of top tokens whose mass >= p."""
    if p >= 1.0:
        return probs
    keep, mass = [], 0.0
    for t in sorted(probs, key=probs.get, reverse=True):
        keep.append(t)
        mass += probs[t]
        if mass >= p:
            break
    z = sum(probs[t] for t in keep)
    return {t: (probs[t] / z if t in keep else 0.0) for t in probs}


def distribution(logits, temperature, top_k, top_p):
    probs = softmax(logits, temperature)
    probs = filter_top_k(probs, top_k)
    return filter_top_p(probs, top_p)


def sample(probs: dict[str, float], rng: random.Random) -> str:
    r, acc = rng.random(), 0.0
    for t, pr in probs.items():
        acc += pr
        if r < acc:
            return t
    return max(probs, key=probs.get)


def entropy_bits(probs) -> float:
    return -sum(p * math.log2(p) for p in probs.values() if p > 0)


def part1_presets(args) -> None:
    print('next-token choice after "The weather today is" '
          f'(12 candidates, {args.samples} draws per row, seed={args.seed})\n')
    print(f"{'setting':<17} {'kept':>4} {'top token':>9} {'P(top)':>7} {'entropy':>7} "
          f"{'distinct':>8} {'odd picks':>9}")
    print("-" * 68)
    odd = {"purple", "banana", "the"}
    for name, t, k, p in PRESETS:
        probs = distribution(LOGITS, t, k, p)
        rng = random.Random(args.seed)
        draws = Counter(sample(probs, rng) for _ in range(args.samples))
        kept = sum(1 for v in probs.values() if v > 0)
        top = max(probs, key=probs.get)
        n_odd = sum(draws[o] for o in odd)
        print(f"{name:<17} {kept:>4} {top:>9} {probs[top]:>7.2f} {abs(entropy_bits(probs)):>6.2f}b "
              f"{len(draws):>8} {n_odd:>9}")
    print("\nkept = tokens with probability > 0 after filtering; "
          "odd picks = draws of purple/banana/the")


def part1_detail(args) -> None:
    probs = distribution(LOGITS, args.temperature, args.top_k, args.top_p)
    base = softmax(LOGITS, 1.0)
    rng = random.Random(args.seed)
    draws = Counter(sample(probs, rng) for _ in range(args.samples))
    print(f"T={args.temperature}  top-k={args.top_k or 'off'}  top-p={args.top_p}  "
          f"draws={args.samples}  seed={args.seed}\n")
    print(f"{'token':<9} {'logit':>6} {'P(T=1)':>7} {'P(now)':>7} {'drawn':>6}  bar")
    print("-" * 60)
    for tok in sorted(LOGITS, key=LOGITS.get, reverse=True):
        bar = "#" * round(probs[tok] * 40)
        print(f"{tok:<9} {LOGITS[tok]:>6.1f} {base[tok]:>7.3f} {probs[tok]:>7.3f} "
              f"{draws[tok]:>6}  {bar}")
    print(f"\nentropy {abs(entropy_bits(probs)):.2f} bits, distinct tokens drawn {len(draws)}")


def train_bigram(text: str, smoothing: float):
    """Count-based next-word model. Logits are log(count + smoothing).

    Smoothing gives every word in the vocabulary a small score after every
    word, the way a real model never gives a token exactly zero probability.
    """
    words = text.split()
    vocab = sorted(set(words))
    counts: dict[str, Counter] = defaultdict(Counter)
    for a, b in zip(words, words[1:]):
        counts[a][b] += 1
    model = {a: {b: math.log(counts[a][b] + smoothing) for b in vocab
                 if counts[a][b] + smoothing > 0} for a in vocab}
    return model, counts


def generate(model, start: str, n: int, t: float, k: int, p: float, rng) -> list[str]:
    out = [start]
    for _ in range(n):
        out.append(sample(distribution(model[out[-1]], t, k, p), rng))
    return out


def repetition(words: list[str]) -> float:
    """Share of 3-word sequences that already appeared earlier in the output."""
    grams = list(zip(words, words[1:], words[2:]))
    seen, rep = set(), 0
    for g in grams:
        rep += g in seen
        seen.add(g)
    return rep / len(grams) if grams else 0.0


def unseen(words: list[str], counts) -> float:
    """Share of word pairs that never occur in the training text (nonsense)."""
    pairs = list(zip(words, words[1:]))
    return sum(1 for a, b in pairs if counts[a][b] == 0) / len(pairs)


def part2_generate(args) -> None:
    model, counts = train_bigram(CORPUS, args.smoothing)
    if args.temperature is not None:
        settings = [(f"T={args.temperature} k={args.top_k or 'off'} p={args.top_p}",
                     args.temperature, args.top_k, args.top_p)]
    else:
        settings = PRESETS
    print(f"bigram model, {args.runs} runs of {args.length} words from 'the', "
          f"smoothing={args.smoothing}, seed={args.seed}\n")
    print(f"{'setting':<17} {'repeat':>6} {'unseen':>6} {'distinct':>8}  first run")
    print("-" * 100)
    for name, t, k, p in settings:
        rng = random.Random(args.seed)
        runs = [generate(model, "the", args.length, t, k, p, rng) for _ in range(args.runs)]
        rep = sum(repetition(w) for w in runs) / len(runs)
        bad = sum(unseen(w, counts) for w in runs) / len(runs)
        distinct = len({tuple(w) for w in runs})
        text = " ".join(runs[0])
        if len(text) > 58:
            text = text[:55] + "..."
        print(f"{name:<17} {rep:>6.0%} {bad:>6.0%} {distinct:>8}  {text}")
    print("\nrepeat = 3-word sequences seen earlier in the same output; "
          "unseen = word pairs never in the training text;\n"
          "distinct = different outputs out of all runs")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--temperature", type=float, default=None,
                    help="temperature; 0 means greedy (default: compare presets)")
    ap.add_argument("--top-k", type=int, default=0, help="keep only the k most likely tokens (0 = off)")
    ap.add_argument("--top-p", type=float, default=1.0, help="nucleus threshold (1.0 = off)")
    ap.add_argument("--samples", type=int, default=1000, help="draws per setting (default 1000)")
    ap.add_argument("--generate", action="store_true", help="run the bigram text generator")
    ap.add_argument("--length", type=int, default=30, help="words to generate (default 30)")
    ap.add_argument("--runs", type=int, default=200, help="generations per setting (default 200)")
    ap.add_argument("--smoothing", type=float, default=0.05,
                    help="pseudo-count for unseen word pairs (default 0.05)")
    ap.add_argument("--seed", type=int, default=7, help="random seed (default 7)")
    args = ap.parse_args()

    if args.generate:
        part2_generate(args)
    elif args.temperature is None and args.top_k == 0 and args.top_p == 1.0:
        part1_presets(args)
    else:
        if args.temperature is None:
            args.temperature = 1.0
        part1_detail(args)


if __name__ == "__main__":
    main()
