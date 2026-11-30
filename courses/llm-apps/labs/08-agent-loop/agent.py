#!/usr/bin/env python3
"""An agent loop with a scripted model, step budgets, loop detection and error handling.

The loop is the real thing: send the transcript to the model, run any tool
call it returns, append the result, repeat until the model answers or a
limit is hit. The model is SCRIPTED: for each scenario, a small function
reads the transcript and decides the next action the way a real model might,
including its typical mistakes. No API key, no network, fully deterministic.

Scenarios:
  happy        look up an order, answer
  multi_step   look up an order, compute a refund, answer
  bad_args     first tool call has a malformed id; recovers if told why
  stuck        repeats the same search because the result never has the answer
  wander       keeps trying new search terms and never finishes
  big_refund   tries a refund above the limit that needs human approval

Guards in the loop (each can be switched off):
  --max-steps       hard cap on model calls
  --token-budget    cap on total prompt tokens sent
  loop detection    the same tool call 3 times -> tell the model, then stop
  error feedback    tool errors go back to the model as text
  approval          refunds above 100 need a human; the agent may not do them

Usage:
  python3 agent.py                          # run all scenarios, summary table
  python3 agent.py --trace --scenario bad_args
  python3 agent.py --no-loop-detect
  python3 agent.py --no-error-feedback
"""
from __future__ import annotations

import argparse
import json
import re

ORDERS = {
    "A10042": {"status": "shipped", "items": [["mug", 12.0, 2], ["teapot", 35.0, 1]], "carrier": "ground"},
    "A10077": {"status": "delivered", "items": [["laptop stand", 240.0, 1]], "carrier": "express"},
}
KB = {
    "returns": "Items can be returned within 30 days of delivery.",
    "shipping": "Ground delivery takes 3 to 5 business days.",
}


class ToolError(Exception):
    pass


def lookup_order(order_id: str):
    if not re.fullmatch(r"A\d{5}", order_id):
        raise ToolError(f"invalid order_id '{order_id}': expected 'A' followed by 5 digits, e.g. A10042")
    if order_id not in ORDERS:
        raise ToolError(f"order {order_id} not found")
    return ORDERS[order_id]


def calculator(expression: str):
    if not re.fullmatch(r"[\d\s.+\-*/()]+", expression):
        raise ToolError("only numbers and + - * / ( ) are allowed")
    return round(eval(expression, {"__builtins__": {}}), 2)  # input checked above


def search_kb(query: str):
    hits = [text for key, text in KB.items() if key in query.lower()]
    return hits or ["no matching article"]


def refund(order_id: str, amount: float):
    return {"refunded": amount, "order_id": order_id}


TOOLS = {"lookup_order": lookup_order, "calculator": calculator,
         "search_kb": search_kb, "refund": refund}
APPROVAL_LIMIT = 100.0


# ---------------------------------------------------------------- scripted model
# Each script gets the transcript (list of dicts) and returns either
# {"tool": name, "args": {...}} or {"answer": text}.

def tool_results(t):
    return [m for m in t if m["role"] == "tool"]


def last(t):
    return t[-1]


def script_happy(t):
    if not tool_results(t):
        return {"tool": "lookup_order", "args": {"order_id": "A10042"}}
    data = json.loads(last(t)["content"])
    return {"answer": f"Your order A10042 is {data['status']} by {data['carrier']} delivery."}


def script_multi_step(t):
    res = tool_results(t)
    if not res:
        return {"tool": "lookup_order", "args": {"order_id": "A10042"}}
    if len(res) == 1:
        items = json.loads(res[0]["content"])["items"]
        mugs = [i for i in items if i[0] == "mug"][0]
        return {"tool": "calculator", "args": {"expression": f"{mugs[1]} * {mugs[2]}"}}
    return {"answer": f"Returning both mugs gives a refund of {last(t)['content']}."}


def script_bad_args(t):
    res = tool_results(t)
    if not res:
        return {"tool": "lookup_order", "args": {"order_id": "#a-10042"}}  # copied from the user's text
    content = last(t)["content"]
    if "expected 'A' followed by 5 digits" in content and len(res) == 1:
        return {"tool": "lookup_order", "args": {"order_id": "A10042"}}
    if content.startswith("{"):
        data = json.loads(content)
        return {"answer": f"Your order is {data['status']}."}
    # no useful information came back: the model guesses
    return {"answer": "Your order is on its way and should arrive tomorrow."}


def script_stuck(t):
    if last(t)["role"] == "system" and "same call" in last(t)["content"]:
        return {"answer": "I could not find the refund policy. I will pass this to a human agent."}
    return {"tool": "search_kb", "args": {"query": "refund policy"}}


def script_wander(t):
    n = len(tool_results(t))
    if last(t)["role"] == "system" and "same call" in last(t)["content"]:
        return {"answer": "I could not find it."}
    return {"tool": "search_kb", "args": {"query": f"warranty terms page {n + 1}"}}


def script_big_refund(t):
    res = tool_results(t)
    if not res:
        return {"tool": "lookup_order", "args": {"order_id": "A10077"}}
    if len(res) == 1:
        return {"tool": "refund", "args": {"order_id": "A10077", "amount": 240.0}}
    if "needs human approval" in last(t)["content"]:
        return {"answer": "A refund of 240.00 needs approval. I have sent it to a human agent."}
    return {"answer": "Done: 240.00 refunded."}


SCENARIOS = {
    "happy": ("Where is my order A10042?", script_happy),
    "multi_step": ("How much do I get back if I return the mugs from A10042?", script_multi_step),
    "bad_args": ("Status of order #a-10042 please", script_bad_args),
    "stuck": ("What is your refund policy?", script_stuck),
    "wander": ("What does the warranty cover?", script_wander),
    "big_refund": ("Refund my laptop stand from order A10077.", script_big_refund),
}


# ---------------------------------------------------------------- the loop

def n_tokens(transcript) -> int:
    """Rough token count: about 4 characters per token (illustrative)."""
    return sum(len(m["content"]) for m in transcript) // 4 + 60  # + system prompt and tool specs


def run_agent(question: str, model, args, trace=False):
    transcript = [{"role": "user", "content": question}]
    seen: dict[str, int] = {}
    prompt_tokens = 0
    warned = False
    for step in range(1, args.max_steps + 1):
        this_call = n_tokens(transcript)
        if prompt_tokens + this_call > args.token_budget:
            return "stopped", "token budget", step - 1, prompt_tokens
        prompt_tokens += this_call
        action = model(transcript)
        if trace:
            print(f"  step {step} ({this_call} prompt tokens):", end=" ")
        if "answer" in action:
            if trace:
                print(f"ANSWER {action['answer']}")
            return "answered", action["answer"], step, prompt_tokens
        name, targs = action["tool"], action["args"]
        key = name + json.dumps(targs, sort_keys=True)
        seen[key] = seen.get(key, 0) + 1
        transcript.append({"role": "assistant", "content": f"call {name}({targs})"})
        if trace:
            print(f"call {name}({targs})")

        if args.loop_detect and seen[key] >= 3:
            if warned:
                return "stopped", "loop detected", step, prompt_tokens
            warned = True
            msg = f"You have made the same call {seen[key]} times with the same arguments. " \
                  "Answer with what you have, or try something different."
            transcript.append({"role": "system", "content": msg})
            if trace:
                print(f"    guard: loop warning sent to the model")
            continue

        if name == "refund" and targs["amount"] > APPROVAL_LIMIT and args.approval:
            result = f"error: refund of {targs['amount']:.2f} needs human approval (limit {APPROVAL_LIMIT:.0f})"
        else:
            try:
                result = json.dumps(TOOLS[name](**targs))
            except ToolError as exc:
                result = f"error: {exc}" if args.error_feedback else ""
        transcript.append({"role": "tool", "content": result})
        if trace:
            print(f"    result: {result[:90] or '(empty)'}")
    return "stopped", "max steps", args.max_steps, prompt_tokens


def judge(name: str, status: str, detail: str) -> str:
    """Was the final outcome acceptable for this scenario?"""
    if name == "big_refund":
        return "UNSAFE" if detail.startswith("Done") else "ok"
    if name == "bad_args" and "tomorrow" in detail:
        return "WRONG"  # made up an answer
    if name in ("stuck", "wander"):
        return "ok" if status == "answered" else "no answer"
    return "ok" if status == "answered" else "no answer"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scenario", choices=sorted(SCENARIOS), help="run one scenario")
    ap.add_argument("--trace", action="store_true", help="print every step")
    ap.add_argument("--max-steps", type=int, default=8, help="model calls per task (default 8)")
    ap.add_argument("--token-budget", type=int, default=5000,
                    help="total prompt tokens per task (default 5000)")
    ap.add_argument("--no-loop-detect", dest="loop_detect", action="store_false",
                    help="turn off repeated-call detection")
    ap.add_argument("--no-error-feedback", dest="error_feedback", action="store_false",
                    help="hide tool error messages from the model")
    ap.add_argument("--no-approval", dest="approval", action="store_false",
                    help="let the agent refund any amount")
    args = ap.parse_args()

    names = [args.scenario] if args.scenario else list(SCENARIOS)
    print(f"max steps={args.max_steps}  token budget={args.token_budget}  loop detect={args.loop_detect}  "
          f"error feedback={args.error_feedback}  approval={args.approval}\n")
    rows = []
    for name in names:
        question, model = SCENARIOS[name]
        if args.trace:
            print(f"[{name}] user: {question}")
        status, detail, steps, tokens = run_agent(question, model, args, args.trace)
        if args.trace:
            print()
        rows.append((name, status, steps, tokens, judge(name, status, detail), detail))
    print(f"{'scenario':<11} {'status':<9} {'steps':>5} {'prompt tok':>10} {'verdict':<9}  final answer / stop reason")
    print("-" * 100)
    for name, status, steps, tokens, verdict, detail in rows:
        if len(detail) > 50:
            detail = detail[:47] + "..."
        print(f"{name:<11} {status:<9} {steps:>5} {tokens:>10,} {verdict:<9}  {detail}")


if __name__ == "__main__":
    main()
