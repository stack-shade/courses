#!/usr/bin/env python3
"""Train a tiny byte-level BPE tokenizer and count tokens across languages.

Byte-pair encoding (BPE) starts from raw UTF-8 bytes (256 symbols) and
repeatedly merges the most frequent adjacent pair into a new token. After
N merges the vocabulary has 256 + N tokens. Text that looks like the
training corpus compresses well; text that does not stays close to one
token per byte.

The training corpus is a short set of original English sentences that ship
with this script. It is tiny on purpose, so training takes well under a second.
Real tokenizers train on billions of words and use 30k to 200k merges, but the
mechanism is the same.

Usage:
  python3 bpe.py                         # train 300 merges, compare samples
  python3 bpe.py --merges 50             # a smaller vocabulary
  python3 bpe.py --corpus mixed          # train on English + Spanish + Hindi
  python3 bpe.py --show-merges 20        # print the first merges learned
  python3 bpe.py --encode "Hello there"  # show the tokens for your own text
"""
from __future__ import annotations

import argparse
from collections import Counter

ENGLISH = """
The model reads text as a list of tokens, not as letters or words.
A token is often a common word, a piece of a word, or a single byte.
When you send a request, the provider counts the tokens in the prompt and in the answer.
You pay for both, and the context window limits both.
The tokenizer was trained on a large corpus, so frequent words become single tokens.
Rare words, names and numbers are split into several smaller pieces.
Short prompts are cheaper and faster than long prompts.
Please summarise the following document in three short bullet points.
The customer asked for a refund because the order arrived late.
The order number is in the email, and the support team will reply within two days.
Write the answer in plain English and keep the sentences short.
The weather today is warm, and the train to the city leaves at nine.
This function returns the number of tokens in the input string.
We tested the new search feature on the support tickets from last week.
The results were better than the old keyword search for most of the questions.
""" * 3

SPANISH = """
El modelo lee el texto como una lista de tokens, no como letras ni palabras.
El cliente pidió un reembolso porque el pedido llegó tarde.
Escribe la respuesta en un lenguaje sencillo y con frases cortas.
El tren a la ciudad sale a las nueve y hoy hace calor.
""" * 3

HINDI = """
मॉडल पाठ को टोकन की सूची के रूप में पढ़ता है।
ग्राहक ने रिफंड मांगा क्योंकि ऑर्डर देर से आया।
उत्तर सरल भाषा में और छोटे वाक्यों में लिखें।
""" * 3

CORPORA = {
    "english": ENGLISH,
    "mixed": ENGLISH + SPANISH + HINDI,
}

# Held-out samples. None of these sentences appear in the corpus verbatim.
SAMPLES = [
    ("English", "The support team answered the customer within two days."),
    ("Spanish", "El equipo de soporte respondió al cliente en dos días."),
    ("German", "Das Support-Team hat dem Kunden innerhalb von zwei Tagen geantwortet."),
    ("Hindi", "सपोर्ट टीम ने दो दिनों में ग्राहक को जवाब दिया।"),
    ("Code", "def count_tokens(text): return len(encode(text))"),
    ("Numbers", "Order 48213907 cost 1299.95 on 2024-03-17."),
]


def pretokenize(text: str) -> list[bytes]:
    """Split on spaces so merges never cross a word boundary.

    The space is kept at the start of each word (like many real tokenizers),
    so ' the' and 'the' are different tokens.
    """
    words = []
    for i, w in enumerate(text.replace("\n", " ").split(" ")):
        if not w:
            continue
        words.append(((" " if i else "") + w).encode("utf-8"))
    return words


def train(text: str, n_merges: int):
    """Return the ordered list of merges: [((a, b), new_id), ...]."""
    word_counts = Counter(pretokenize(text))
    # each word is a tuple of token ids, starting from its bytes
    words = {tuple(w): c for w, c in word_counts.items()}
    vocab: dict[int, bytes] = {i: bytes([i]) for i in range(256)}
    merges = []
    for step in range(n_merges):
        pairs: Counter = Counter()
        for toks, c in words.items():
            for a, b in zip(toks, toks[1:]):
                pairs[(a, b)] += c
        if not pairs:
            break
        (a, b), freq = max(pairs.items(), key=lambda kv: (kv[1], -kv[0][0], -kv[0][1]))
        if freq < 2:
            break  # nothing left worth merging
        new_id = 256 + step
        vocab[new_id] = vocab[a] + vocab[b]
        merges.append(((a, b), new_id, freq))
        new_words = {}
        for toks, c in words.items():
            out, i = [], 0
            while i < len(toks):
                if i + 1 < len(toks) and toks[i] == a and toks[i + 1] == b:
                    out.append(new_id)
                    i += 2
                else:
                    out.append(toks[i])
                    i += 1
            new_words[tuple(out)] = new_words.get(tuple(out), 0) + c
        words = new_words
    return merges, vocab


def encode(text: str, merges) -> list[int]:
    """Apply merges in the order they were learned (the standard BPE rule)."""
    rank = {pair: (r, nid) for r, (pair, nid, _) in enumerate(merges)}
    ids: list[int] = []
    for w in pretokenize(text):
        toks = list(w)
        while len(toks) > 1:
            best = None
            for i, pair in enumerate(zip(toks, toks[1:])):
                if pair in rank and (best is None or rank[pair][0] < best[0]):
                    best = (rank[pair][0], i, rank[pair][1])
            if best is None:
                break
            _, i, nid = best
            toks[i:i + 2] = [nid]
        ids.extend(toks)
    return ids


def show(tok: bytes) -> str:
    s = tok.decode("utf-8", errors="replace")
    if "�" in s:
        return "<" + tok.hex() + ">"  # a partial UTF-8 character
    return s.replace(" ", "_")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--merges", type=int, default=300, help="number of merges to learn (default 300)")
    p.add_argument("--corpus", choices=sorted(CORPORA), default="english",
                   help="training corpus (default english)")
    p.add_argument("--show-merges", type=int, default=0, metavar="N",
                   help="print the first N merges")
    p.add_argument("--encode", metavar="TEXT", help="tokenize your own text and print each token")
    args = p.parse_args()

    merges, vocab = train(CORPORA[args.corpus], args.merges)
    print(f"corpus={args.corpus}  corpus bytes={len(CORPORA[args.corpus].encode('utf-8'))}  "
          f"merges learned={len(merges)}  vocab size={len(vocab)}")

    if args.show_merges:
        print(f"\nfirst {args.show_merges} merges (_ = space)")
        print(f"{'#':>3}  {'pair':<22} {'new token':<14} {'count':>5}")
        for r, ((a, b), nid, freq) in enumerate(merges[:args.show_merges]):
            pair = f"{show(vocab[a])} + {show(vocab[b])}"
            print(f"{r + 1:>3}  {pair:<22} {show(vocab[nid]):<14} {freq:>5}")

    if args.encode:
        ids = encode(args.encode, merges)
        print(f"\n{len(ids)} tokens for {len(args.encode)} characters "
              f"({len(args.encode.encode('utf-8'))} bytes):")
        print(" | ".join(show(vocab[i]) for i in ids))
        return

    print()
    print(f"{'sample':<8} {'chars':>5} {'bytes':>5} {'tokens':>6} {'chars/tok':>9} {'tok/word':>8}")
    print("-" * 46)
    for name, text in SAMPLES:
        ids = encode(text, merges)
        n_words = len(text.split())
        print(f"{name:<8} {len(text):>5} {len(text.encode('utf-8')):>5} {len(ids):>6} "
              f"{len(text) / len(ids):>9.2f} {len(ids) / n_words:>8.2f}")
    print()
    name, text = SAMPLES[0]
    ids = encode(text, merges)
    print(f"{name} split: " + " | ".join(show(vocab[i]) for i in ids))
    name, text = SAMPLES[5]
    ids = encode(text, merges)
    print(f"{name} split: " + " | ".join(show(vocab[i]) for i in ids))


if __name__ == "__main__":
    main()
