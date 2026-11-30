#!/usr/bin/env python3
"""Hybrid search: BM25 + a (simulated) dense retriever, fused with RRF.

Corpus: 30 short help-centre articles for a made-up shop.
Queries: 16, each labelled with the relevant article ids and a type:
  keyword     exact identifiers (error codes, product SKUs, field names)
  paraphrase  the user's words differ from the article's words
  mixed       a bit of both

Retrievers:
  bm25   lexical scoring, implemented below (k1 and b are flags)
  dense  a stand-in for an embedding model. Each word maps to a "concept"
         through a small hand-written table (money -> refund, broken ->
         damage, ...). Documents and queries become concept-count vectors and
         are compared by cosine. Like real embeddings, it matches meaning
         across different words and ignores tokens it has no meaning for,
         such as "E-4012". It is not a real embedding model.
  rrf    reciprocal rank fusion: score(d) = sum over retrievers of
         1 / (rrf_k + rank of d)
  sum    adds raw scores (BM25 + cosine) for comparison

Usage:
  python3 hybrid.py                     # recall@3 and MRR by query type
  python3 hybrid.py --show-query 7      # rankings for one query
  python3 hybrid.py --fusion-weights 1,1,0.2   # try weights in RRF
  python3 hybrid.py --b 0               # turn off BM25 length normalisation
"""
from __future__ import annotations

import argparse
import math
import re
from collections import Counter

DOCS = {
    "d01": "Refunds are issued to the original payment method within 5 business days after we receive the returned item.",
    "d02": "You can return most items within 30 days of delivery. Items must be unused and in the original packaging.",
    "d03": "Return shipping is free. Print the prepaid label from your orders page and drop the parcel at any post office.",
    "d04": "Error E-4012 means the card issuer declined the payment. Ask your bank to approve the charge or use another card.",
    "d05": "Error E-5003 appears when the checkout session expires after 30 minutes. Reload the cart and pay again.",
    "d06": "To reset your password, open the sign in page and choose forgot password. The reset link is valid for one hour.",
    "d07": "Two-factor authentication adds a code from your phone to each sign in. Turn it on under account security.",
    "d08": "Standard delivery takes 3 to 5 business days. Express delivery arrives the next business day if you order before 2 pm.",
    "d09": "Track your parcel with the link in the shipping confirmation email. Tracking updates can take 24 hours to appear.",
    "d10": "If your parcel is marked delivered but you cannot find it, check with neighbours and then contact us within 7 days.",
    "d11": "The SKU KX-220 wireless keyboard pairs over Bluetooth. Hold the connect key for five seconds to pair a new device.",
    "d12": "The SKU KX-310 keyboard uses a USB receiver. Replace the AAA batteries if keys stop responding.",
    "d13": "Gift cards never expire and can be used for any product. They cannot be exchanged for cash.",
    "d14": "We accept credit cards, debit cards and bank transfer. Cash on delivery is not available.",
    "d15": "Invoices are available as PDF from your orders page. Business customers can add a VAT number at checkout.",
    "d16": "Change your delivery address within one hour of placing the order from the orders page. After that the order is packed.",
    "d17": "Cancel an order from the orders page before it ships. Shipped orders must be returned instead.",
    "d18": "Damaged items: send a photo of the damage within 48 hours and we will send a replacement or a refund.",
    "d19": "Warranty: electronics have a two year warranty covering manufacturing faults, not accidental damage.",
    "d20": "Student discount: verify your student status once to get ten percent off full price items.",
    "d21": "Price changes after purchase are not matched. We do not offer price matching with other shops.",
    "d22": "Close your account from account settings. Your order history is deleted after 30 days.",
    "d23": "Our support team is available from 9 am to 6 pm on weekdays by chat and email.",
    "d24": "Order confirmation emails can land in spam. Add our address to your contacts to receive them.",
    "d25": "Loyalty points: earn one point per dollar and redeem 100 points for a five dollar voucher.",
    "d26": "The order number starts with ORD and has eight digits. You can find it in the confirmation email.",
    "d27": "Error E-4012 can also show when the billing address does not match the card. Check the postcode.",
    "d28": "International orders may pay import duties on delivery. The carrier collects them before handing over the parcel.",
    "d29": "Batteries and liquids cannot be shipped by air, so some items only use ground delivery.",
    "d30": "Subscriptions renew every month. Cancel the subscription anytime from account settings to stop the next charge.",
}

# (query, relevant ids, type)
QUERIES = [
    ("E-4012", {"d04", "d27"}, "keyword"),
    ("KX-220 pairing", {"d11"}, "keyword"),
    ("E-5003", {"d05"}, "keyword"),
    ("KX-310 batteries", {"d12"}, "keyword"),
    ("VAT number on invoice", {"d15"}, "keyword"),
    ("ORD number", {"d26"}, "keyword"),
    ("how do I get my money back", {"d01"}, "paraphrase"),
    ("I forgot my login", {"d06"}, "paraphrase"),
    ("package says it arrived but it is not here", {"d10"}, "paraphrase"),
    ("can I stop my purchase before it leaves", {"d17"}, "paraphrase"),
    ("is there a deal for people at university", {"d20"}, "paraphrase"),
    ("when can I talk to a human", {"d23"}, "paraphrase"),
    ("my item came broken", {"d18"}, "paraphrase"),
    ("refund after I return something", {"d01", "d02"}, "mixed"),
    ("how fast is express", {"d08"}, "mixed"),
    ("card declined at checkout", {"d04", "d27"}, "mixed"),
]

# word -> concept, for the simulated dense retriever
CONCEPTS = {
    "refund": "money", "refunds": "money", "money": "money", "cash": "money", "reimburse": "money",
    "return": "return", "returned": "return", "returns": "return",
    "password": "login", "login": "login", "sign": "login", "authentication": "login", "forgot": "login",
    "delivered": "missing", "arrived": "missing", "find": "missing", "here": "missing", "lost": "missing",
    "cancel": "cancel", "stop": "cancel", "ships": "cancel",
    "discount": "discount", "student": "discount", "university": "discount", "deal": "price",
    "percent": "discount",
    "support": "contact", "talk": "contact", "chat": "contact", "contact": "contact",
    "team": "contact",
    "damaged": "damage", "damage": "damage", "broken": "damage", "faults": "damage", "came": "damage",
    "card": "payment", "cards": "payment", "payment": "payment", "pay": "payment", "declined": "payment",
    "charge": "payment", "bank": "payment", "billing": "payment", "checkout": "payment",
    "delivery": "shipping", "shipping": "shipping", "shipped": "shipping", "parcel": "shipping",
    "package": "shipping", "express": "shipping", "carrier": "shipping", "arrives": "shipping",
    "fast": "speed", "days": "speed", "next": "speed", "hours": "speed", "minutes": "speed",
    "keyboard": "device", "bluetooth": "device", "pair": "device", "pairs": "device",
    "pairing": "device", "device": "device", "usb": "device", "receiver": "device",
    "batteries": "battery", "battery": "battery",
    "invoice": "tax", "invoices": "tax", "vat": "tax", "pdf": "tax",
    "order": "order", "orders": "order", "purchase": "order", "item": "order", "items": "order",
    "product": "order", "something": "order", "page": "order",
    "email": "email", "emails": "email", "spam": "email", "confirmation": "email",
    "warranty": "warranty", "price": "price", "matching": "price", "matched": "price",
    "gift": "voucher", "voucher": "voucher", "points": "voucher", "loyalty": "voucher",
    "number": "identifier", "digits": "identifier",
}

STOP = set("a an the to of in on at and or is are be can it its i my me you your we our us by "
           "for from with if but not do does how when what this that there after before any "
           "most must as so some then them they once over each".split())


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()) if t not in STOP]


class BM25:
    def __init__(self, docs: dict[str, str], k1: float, b: float):
        self.k1, self.b = k1, b
        self.tf = {d: Counter(tokens(t)) for d, t in docs.items()}
        self.len = {d: sum(c.values()) for d, c in self.tf.items()}
        self.avg = sum(self.len.values()) / len(docs)
        df = Counter(w for c in self.tf.values() for w in c)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}

    def scores(self, query: str) -> dict[str, float]:
        out = {}
        for d, tf in self.tf.items():
            s = 0.0
            for w in tokens(query):
                f = tf.get(w, 0)
                if f:
                    norm = f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[d] / self.avg))
                    s += self.idf[w] * norm
            out[d] = s
        return out


class Dense:
    def __init__(self, docs: dict[str, str]):
        self.vecs = {d: self.embed(t) for d, t in docs.items()}

    @staticmethod
    def embed(text: str) -> dict[str, float]:
        c = Counter(CONCEPTS[t] for t in tokens(text) if t in CONCEPTS)
        n = math.sqrt(sum(v * v for v in c.values())) or 1.0
        return {k: v / n for k, v in c.items()}

    def scores(self, query: str) -> dict[str, float]:
        q = self.embed(query)
        return {d: sum(q.get(k, 0) * v for k, v in vec.items()) for d, vec in self.vecs.items()}


def ranking(scores: dict[str, float]) -> list[str]:
    """Rank by score; documents with score 0 are not retrieved at all."""
    return [d for d, s in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])) if s > 0]


def rrf(rankings: list[list[str]], k: int, weights: list[float]) -> list[str]:
    fused: dict[str, float] = {}
    for w, r in zip(weights, rankings):
        for rank, d in enumerate(r, 1):
            fused[d] = fused.get(d, 0.0) + w / (k + rank)
    return ranking(fused)


def recall_at(r: list[str], rel: set[str], k: int) -> float:
    return len(set(r[:k]) & rel) / len(rel)


def mrr(r: list[str], rel: set[str]) -> float:
    for i, d in enumerate(r, 1):
        if d in rel:
            return 1 / i
    return 0.0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--k", type=int, default=3, help="cut-off for recall@k (default 3)")
    ap.add_argument("--rrf-k", type=float, default=60, help="RRF constant (default 60)")
    ap.add_argument("--k1", type=float, default=1.2, help="BM25 term-frequency saturation (default 1.2)")
    ap.add_argument("--b", type=float, default=0.75, help="BM25 length normalisation 0..1 (default 0.75)")
    ap.add_argument("--fusion-weights", default="1,1",
                    help="RRF weights for bm25,dense (default 1,1)")
    ap.add_argument("--show-query", type=int, metavar="N", help="print the top 5 of every method for query N")
    args = ap.parse_args()

    bm25, dense = BM25(DOCS, args.k1, args.b), Dense(DOCS)
    weights = [float(x) for x in args.fusion_weights.split(",")][:2]

    def run(q: str) -> dict[str, list[str]]:
        sb, sd = bm25.scores(q), dense.scores(q)
        rb, rd = ranking(sb), ranking(sd)
        return {
            "bm25": rb,
            "dense": rd,
            "sum": ranking({d: sb[d] + sd[d] for d in DOCS}),
            "rrf": rrf([rb, rd], args.rrf_k, weights),
        }

    if args.show_query:
        q, rel, kind = QUERIES[args.show_query - 1]
        print(f'query {args.show_query}: "{q}"  ({kind}; relevant: {", ".join(sorted(rel))})\n')
        res = run(q)
        sb, sd = bm25.scores(q), dense.scores(q)
        for name, r in res.items():
            items = []
            for d in r[:5]:
                mark = "*" if d in rel else " "
                if name == "bm25":
                    items.append(f"{d}{mark}({sb[d]:.1f})")
                elif name == "dense":
                    items.append(f"{d}{mark}({sd[d]:.2f})")
                else:
                    items.append(f"{d}{mark}")
            print(f"{name:<6} " + "  ".join(items) if items else f"{name:<6} (nothing retrieved)")
        print("\n* = relevant; numbers are raw scores")
        return

    methods = ["bm25", "dense", "sum", "rrf"]
    kinds = ["keyword", "paraphrase", "mixed"]
    totals = {m: {k: [] for k in kinds + ["all"]} for m in methods}
    mrrs = {m: [] for m in methods}
    print(f"{len(DOCS)} docs, {len(QUERIES)} queries, recall@{args.k}, BM25 k1={args.k1} b={args.b}, "
          f"RRF k={args.rrf_k:g} weights={args.fusion_weights}\n")
    print(f"{'#':>2} {'type':<10} {'bm25':>5} {'dense':>5} {'sum':>5} {'rrf':>5}  query")
    print("-" * 70)
    for i, (q, rel, kind) in enumerate(QUERIES, 1):
        res = run(q)
        row = []
        for m in methods:
            r = recall_at(res[m], rel, args.k)
            totals[m][kind].append(r)
            totals[m]["all"].append(r)
            mrrs[m].append(mrr(res[m], rel))
            row.append(f"{r:>5.2f}")
        print(f"{i:>2} {kind:<10} {' '.join(row)}  {q}")

    print(f"\n{'method':<7}" + "".join(f"{k:>11}" for k in kinds) + f"{'all':>8}{'MRR':>7}")
    print("-" * 55)
    for m in methods:
        cells = "".join(f"{sum(v) / len(v):>11.2f}" for k, v in totals[m].items() if k != "all")
        a = totals[m]["all"]
        print(f"{m:<7}{cells}{sum(a) / len(a):>8.2f}{sum(mrrs[m]) / len(mrrs[m]):>7.2f}")
    print(f"\ncells are mean recall@{args.k}; MRR = mean of 1/rank of the first relevant doc")


if __name__ == "__main__":
    main()
