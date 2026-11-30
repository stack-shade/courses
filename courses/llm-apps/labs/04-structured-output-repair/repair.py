#!/usr/bin/env python3
"""Validate and repair structured output from a (simulated) model.

The task: turn a support message into a JSON ticket that matches SCHEMA.
The "model" is a seeded simulation. It knows the right ticket for each
message, but its output has the defects real models produce at some rate:
markdown fences, chatty prose, trailing commas, truncation, a missing field,
a wrong type, an invalid enum value, an extra field, an over-long string.
All defect rates are illustrative.

The pipeline under test:
  1. local cleanup  strip fences and prose, drop trailing commas (no model call)
  2. parse          json.loads
  3. validate       check against a JSON Schema subset (written below)
  4. repair         send the error list back; the model fixes each reported
                    defect with probability --fix-prob, and sometimes breaks
                    something new (--new-defect)
Steps 2 to 4 repeat until the output is valid or --max-attempts is used up.

A "blind retry" pipeline calls the model again without the errors. Format
slips are random, so a fresh sample usually fixes them. Content mistakes
often come from the input itself, so each one repeats with probability
--sticky on a blind retry.

Usage:
  python3 repair.py                         # compare pipelines on 500 messages
  python3 repair.py --trace 3               # show 3 messages attempt by attempt
  python3 repair.py --max-attempts 1        # no retries
  python3 repair.py --fix-prob 0.3          # a model that is bad at repairs
"""
from __future__ import annotations

import argparse
import json
import random
import re

SCHEMA = {
    "type": "object",
    "required": ["category", "priority", "summary", "order_id", "tags"],
    "additionalProperties": False,
    "properties": {
        "category": {"type": "string", "enum": ["billing", "shipping", "technical", "other"]},
        "priority": {"type": "integer", "minimum": 1, "maximum": 5},
        "summary": {"type": "string", "maxLength": 80},
        "order_id": {"type": ["string", "null"]},
        "tags": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
    },
}

TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def type_ok(value, t: str) -> bool:
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, TYPES[t])


def validate(value, schema: dict, path: str = "$") -> list[str]:
    """Return a list of human-readable errors. Empty list means valid."""
    errors = []
    types = schema.get("type")
    if types is not None:
        types = [types] if isinstance(types, str) else types
        if not any(type_ok(value, t) for t in types):
            got = type(value).__name__.replace("NoneType", "null")
            return [f"{path}: expected {' or '.join(types)}, got {got} {json.dumps(value)[:20]}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {json.dumps(value)} is not one of {schema['enum']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} is below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} is above maximum {schema['maximum']}")
    if isinstance(value, str) and "maxLength" in schema and len(value) > schema["maxLength"]:
        errors.append(f"{path}: string has {len(value)} chars, max {schema['maxLength']}")
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: {len(value)} items, max {schema['maxItems']}")
        for i, item in enumerate(value):
            errors += validate(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required field '{key}'")
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in props:
                    errors.append(f"{path}: unexpected field '{key}'")
        for key, sub in props.items():
            if key in value:
                errors += validate(value[key], sub, f"{path}.{key}")
    return errors


# ---------------------------------------------------------------- simulated model

# defect -> (probability on a first attempt, kind). Rates are illustrative.
DEFECTS = {
    "fence": (0.20, "format"),       # ```json ... ```
    "prose": (0.12, "format"),       # "Sure! Here is the ticket:" before the JSON
    "trailing_comma": (0.06, "syntax"),
    "truncated": (0.03, "syntax"),   # output stopped mid-object
    "missing_field": (0.08, "schema"),
    "wrong_type": (0.08, "schema"),  # priority "high" instead of 2
    "bad_enum": (0.08, "schema"),    # category "refund"
    "extra_field": (0.06, "schema"),
    "too_long": (0.05, "schema"),    # summary over 80 chars
}
CONTENT_DEFECTS = [d for d, (_, k) in DEFECTS.items() if k == "schema"]

# which error text tells the model about which defect
SIGNATURES = {
    "missing_field": "missing required", "wrong_type": "expected integer",
    "bad_enum": "is not one of", "extra_field": "unexpected field", "too_long": "chars, max",
}

CATEGORIES = ["billing", "shipping", "technical", "other"]
WORDS = "refund late parcel login error invoice charge password broken missing app address".split()


def truth(rng: random.Random, i: int) -> dict:
    words = rng.sample(WORDS, 3)
    return {
        "category": rng.choice(CATEGORIES),
        "priority": rng.randint(1, 5),
        "summary": f"Customer reports {words[0]} and {words[1]} issue",
        "order_id": rng.choice([f"A{rng.randint(10000, 99999)}", None]),
        "tags": words[:rng.randint(1, 3)],
    }


def render(obj: dict, defects: set[str]) -> str:
    """Turn the ticket plus a set of defects into the text the model 'emits'."""
    o = dict(obj)
    if "missing_field" in defects:
        o.pop("order_id", None)
    if "wrong_type" in defects:
        o["priority"] = ["urgent", "high", "medium", "low", "low"][obj["priority"] - 1]
    if "bad_enum" in defects:
        o["category"] = "refund" if obj["category"] == "billing" else obj["category"].title()
    if "extra_field" in defects:
        o["confidence"] = 0.9
    if "too_long" in defects:
        o["summary"] = obj["summary"] + ", and they would like a detailed reply as soon as possible today"
    text = json.dumps(o, indent=2)
    if "trailing_comma" in defects:
        text = text[:-2] + ",\n}"
    if "truncated" in defects:
        text = text[: len(text) * 2 // 3]
    if "fence" in defects:
        text = "```json\n" + text + "\n```"
    if "prose" in defects:
        text = "Sure! Here is the ticket:\n" + text + "\nLet me know if you need anything else."
    return text


class SimModel:
    def __init__(self, rng: random.Random, fix_prob: float, new_defect: float, sticky: float):
        self.rng, self.fix_prob, self.new_defect, self.sticky = rng, fix_prob, new_defect, sticky

    def first(self) -> set[str]:
        return {d for d, (p, _) in DEFECTS.items() if self.rng.random() < p}

    def repair(self, defects: set[str], errors: list[str] | None) -> set[str]:
        """Re-generate after feedback. errors=None means a blind retry."""
        if errors is None:
            # Blind retry: a fresh sample. Format slips are random, but content
            # mistakes are often caused by the input itself, so each one comes
            # back with probability `sticky`.
            fresh = self.first()
            for d in defects:
                if DEFECTS[d][1] == "schema" and self.rng.random() < self.sticky:
                    fresh.add(d)
            return fresh
        text = " ".join(errors)
        out = set()
        for d in defects:
            kind = DEFECTS[d][1]
            told = ("parse error" in text) if kind in ("format", "syntax") else SIGNATURES[d] in text
            if told and self.rng.random() < self.fix_prob:
                continue  # fixed
            out.add(d)
        if self.rng.random() < self.new_defect:
            out.add(self.rng.choice(CONTENT_DEFECTS))
        return out


# ---------------------------------------------------------------- pipeline

def cleanup(text: str) -> str:
    """Cheap local fixes that need no model call."""
    text = re.sub(r"```(?:json)?", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start:end + 1]
    return re.sub(r",\s*([}\]])", r"\1", text)


def run_one(model: SimModel, obj: dict, args, use_cleanup: bool, use_validate: bool,
            feedback: bool, trace=None):
    """Return (status, calls). status: valid | invalid_accepted | failed."""
    defects = model.first()
    for attempt in range(1, args.max_attempts + 1):
        text = render(obj, defects)
        if use_cleanup:
            text = cleanup(text)
        try:
            value = json.loads(text)
            errors = validate(value, SCHEMA) if use_validate else []
        except json.JSONDecodeError as exc:
            errors = [f"parse error: {exc.msg} (char {exc.pos})"]
        if trace is not None:
            trace.append((attempt, sorted(defects), errors))
        if not errors:
            really_valid = not validate(value, SCHEMA)
            return ("valid" if really_valid else "invalid_accepted"), attempt
        if attempt < args.max_attempts:
            defects = model.repair(defects, errors if feedback else None)
    return "failed", args.max_attempts


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--messages", type=int, default=500, help="support messages to process (default 500)")
    ap.add_argument("--max-attempts", type=int, default=3,
                    help="model calls allowed per message, including the first (default 3)")
    ap.add_argument("--fix-prob", type=float, default=0.8,
                    help="chance the model fixes a defect it was told about (default 0.8)")
    ap.add_argument("--new-defect", type=float, default=0.1,
                    help="chance a repair introduces a new schema defect (default 0.1)")
    ap.add_argument("--sticky", type=float, default=0.7,
                    help="chance a content mistake repeats on a blind retry (default 0.7)")
    ap.add_argument("--trace", type=int, default=0, metavar="N",
                    help="print the first N messages attempt by attempt (full pipeline)")
    ap.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    args = ap.parse_args()

    if args.trace:
        rng = random.Random(args.seed)
        shown = 0
        i = 0
        while shown < args.trace:
            obj = truth(rng, i)
            model = SimModel(random.Random(args.seed * 100003 + i), args.fix_prob, args.new_defect,
                             args.sticky)
            i += 1
            trace = []
            status, calls = run_one(model, obj, args, True, True, True, trace)
            if len(trace) == 1 and not trace[0][1]:
                continue  # skip clean first tries; they are not interesting
            shown += 1
            print(f"message {i}: {status} after {calls} call(s)")
            for attempt, defects, errors in trace:
                print(f"  attempt {attempt}: defects={defects or '-'}")
                for e in errors or ["valid"]:
                    print(f"      {e}")
            print()
        return

    pipelines = [
        ("parse only", False, False, False, 1),
        ("cleanup + parse", True, False, False, 1),
        ("cleanup + validate", True, True, False, 1),
        ("cleanup + validate + blind retry", True, True, False, args.max_attempts),
        ("cleanup + validate + repair", True, True, True, args.max_attempts),
        ("validate + repair, no cleanup", False, True, True, args.max_attempts),
    ]
    print(f"messages={args.messages}  max attempts={args.max_attempts}  fix prob={args.fix_prob}  "
          f"new defect={args.new_defect}  seed={args.seed}\n")
    print(f"{'pipeline':<33} {'valid':>6} {'bad but used':>12} {'failed':>7} {'calls/msg':>9}")
    print("-" * 71)
    for name, cl, va, fb, attempts in pipelines:
        rng = random.Random(args.seed)  # same messages for every pipeline
        saved = args.max_attempts
        args.max_attempts = attempts
        counts = {"valid": 0, "invalid_accepted": 0, "failed": 0}
        calls = 0
        for i in range(args.messages):
            # one model RNG per message, so every pipeline sees the same first output
            model = SimModel(random.Random(args.seed * 100003 + i), args.fix_prob, args.new_defect,
                             args.sticky)
            status, c = run_one(model, truth(rng, i), args, cl, va, fb)
            counts[status] += 1
            calls += c
        args.max_attempts = saved
        n = args.messages
        print(f"{name:<33} {counts['valid'] / n:>6.1%} {counts['invalid_accepted'] / n:>12.1%} "
              f"{counts['failed'] / n:>7.1%} {calls / n:>9.2f}")
    print("\nbad but used = parsed, skipped validation, and is wrong for the schema "
          "(a silent downstream bug)")


if __name__ == "__main__":
    main()
