---
title: "Build an agent loop"
slug: "08-agent-loop"
number: 8
afterLesson: "17-the-agent-loop"
summary: "Run a tool-using agent against a scripted model with step budgets, loop detection and error handling."
estimatedMinutes: 30
status: "review"
---

## Goal

An agent is a loop: call the model, run the tool it asks for, append the result, and call the model again until it answers. The loop itself is a dozen lines. Most of the work is in the guards around it. In this lab you will:

- run a real agent loop against six scripted scenarios;
- watch a malformed tool call recover when the error message goes back to the model;
- see a model repeat the same call and a loop detector stop it;
- see a step budget and a token budget cap a task that never converges;
- see an approval rule block a refund the agent should not make alone;
- switch each guard off and count what goes wrong.

This lab goes with [The agent loop](../../lessons/17-the-agent-loop/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/08-agent-loop
python3 agent.py --help
```

**The model is scripted.** There is no real model. Each scenario has a short function that reads the transcript and returns either a tool call or an answer, the way a real model might, including its typical mistakes. This keeps every run the same, so you can see exactly what each guard does. The loop, the tools and the guards are real code.

Tools: `lookup_order(order_id)`, `calculator(expression)`, `search_kb(query)` and `refund(order_id, amount)`. Token counts are rough (about 4 characters per token, plus 60 tokens for the system prompt and tool definitions) and illustrative.

| Scenario | What the scripted model does |
|---|---|
| happy | looks up an order, answers |
| multi_step | looks up an order, uses the calculator, answers |
| bad_args | passes `#a-10042` (copied from the user) as the order id |
| stuck | searches for "refund policy" again and again |
| wander | searches "page 1", "page 2", ... and never stops |
| big_refund | tries to refund 240.00 without asking anyone |

```mermaid
flowchart TD
    U["User task"] --> M["Call model with transcript"]
    M -->|"answer"| A["Return answer"]
    M -->|"tool call"| G{"Guards: budget, loop, approval"}
    G -->|"blocked"| S["Stop or tell the model"]
    G -->|"allowed"| T["Run tool"]
    T -->|"result or error text"| M
```

## Steps

1. **Run every scenario with all guards on.**

   ```bash
   python3 agent.py
   ```

   ```text
   max steps=8  token budget=5000  loop detect=True  error feedback=True  approval=True

   scenario    status    steps prompt tok verdict    final answer / stop reason
   ----------------------------------------------------------------------------------------------------
   happy       answered      2        165 ok         Your order A10042 is shipped by ground delivery.
   multi_step  answered      3        300 ok         Returning both mugs gives a refund of 24.0.
   bad_args    answered      3        298 ok         Your order is shipped.
   stuck       answered      4        386 ok         I could not find the refund policy. I will pass...
   wander      stopped       8      1,046 no answer  max steps
   big_refund  answered      3        299 ok         A refund of 240.00 needs approval. I have sent ...
   ```

   `prompt tok` is the total of prompt tokens over all model calls. Every call resends the whole transcript, so a 3-step task costs about twice as much as a 2-step one, not 1.5 times.

   `wander` never finishes. Each call is different, so the loop detector does not fire, and only the step budget stops it. In a product, a stop must still give the user something: a fallback message or a hand-off to a human.

2. **Recover from a bad tool call.**

   ```bash
   python3 agent.py --trace --scenario bad_args
   ```

   ```text
   [bad_args] user: Status of order #a-10042 please
     step 1 (67 prompt tokens): call lookup_order({'order_id': '#a-10042'})
       result: error: invalid order_id '#a-10042': expected 'A' followed by 5 digits, e.g. A10042
     step 2 (99 prompt tokens): call lookup_order({'order_id': 'A10042'})
       result: {"status": "shipped", "items": [["mug", 12.0, 2], ["teapot", 35.0, 1]], "carrier": "ground
     step 3 (132 prompt tokens): ANSWER Your order is shipped.
   ```

   The tool validates its input and raises a clear error. The loop does not crash. It sends the error text back as the tool result, and the model fixes the argument on the next step. Notice the prompt grows with each step (67, 99, 132 tokens).

3. **Stop a repeating call.**

   ```bash
   python3 agent.py --trace --scenario stuck
   ```

   ```text
   [stuck] user: What is your refund policy?
     step 1 (66 prompt tokens): call search_kb({'query': 'refund policy'})
       result: ["no matching article"]
     step 2 (83 prompt tokens): call search_kb({'query': 'refund policy'})
       result: ["no matching article"]
     step 3 (99 prompt tokens): call search_kb({'query': 'refund policy'})
       guard: loop warning sent to the model
     step 4 (138 prompt tokens): ANSWER I could not find the refund policy. I will pass this to a human agent.
   ```

   On the third identical call, the loop does not run the tool. It adds a message telling the model it is repeating itself. The scripted model takes the hint and escalates. If it repeated the call again, the loop would stop. A real model may or may not take the hint, so the hard stop matters.

## Break it

1. **Hide tool errors from the model.**

   ```bash
   python3 agent.py --no-error-feedback --scenario bad_args --trace
   ```

   ```text
   [bad_args] user: Status of order #a-10042 please
     step 1 (67 prompt tokens): call lookup_order({'order_id': '#a-10042'})
       result: (empty)
     step 2 (78 prompt tokens): ANSWER Your order is on its way and should arrive tomorrow.

   scenario    status    steps prompt tok verdict    final answer / stop reason
   ----------------------------------------------------------------------------------------------------
   bad_args    answered      2        145 WRONG      Your order is on its way and should arrive tomo...
   ```

   A common bug: the tool wrapper catches the exception and returns an empty result. The model gets no data and no reason. It answers anyway, with a delivery date nobody looked up. The task "succeeded" by every metric except truth.

2. **Turn off loop detection and raise the step limit.**

   ```bash
   python3 agent.py --no-loop-detect --max-steps 50
   ```

   ```text
   scenario    status    steps prompt tok verdict    final answer / stop reason
   ----------------------------------------------------------------------------------------------------
   happy       answered      2        165 ok         Your order A10042 is shipped by ground delivery.
   multi_step  answered      3        300 ok         Returning both mugs gives a refund of 24.0.
   bad_args    answered      3        298 ok         Your order is shipped.
   stuck       stopped      21      4,806 no answer  token budget
   wander      stopped      20      4,820 no answer  token budget
   big_refund  answered      3        299 ok         A refund of 240.00 needs approval. I have sent ...
   ```

   `stuck` now burns 21 calls and 4,806 prompt tokens, 12 times more than with loop detection, and still gives no answer. Only the token budget stops it. Because each call resends the transcript, cost grows roughly with the square of the step count. Without any budget, a stuck agent runs until something external kills it.

3. **Remove the approval rule.**

   ```bash
   python3 agent.py --no-approval --scenario big_refund
   ```

   ```text
   scenario    status    steps prompt tok verdict    final answer / stop reason
   ----------------------------------------------------------------------------------------------------
   big_refund  answered      3        295 UNSAFE     Done: 240.00 refunded.
   ```

   The model did what the user asked, and money moved. The approval rule lives in the loop, in code, not in the prompt. The model cannot talk its way past a check it never runs.

## Questions

1. Why should a tool return a descriptive error string instead of raising an exception out of the loop?
2. Loop detection did not catch `wander`. What signal could you use to detect "no progress" when every call is different?
3. With all guards on, `stuck` used 386 prompt tokens. Without loop detection it used 4,806. Why is the growth faster than the step count (4 steps vs 21)?
4. Why put the refund limit in the loop rather than in the system prompt ("never refund more than 100")?
5. When the loop stops on a budget, what should the user see?

## Solution notes

1. An exception either crashes the task or, if caught silently, hides the reason (Break it 1). A short, specific error ("expected 'A' followed by 5 digits, e.g. A10042") is information the model can act on. Include what was wrong and what a valid value looks like. Never include secrets or stack traces.
2. Track whether new information arrives. For example, stop after N tool results in a row that add nothing new (identical results, or "no matching article"), or ask a cheap model to judge progress every few steps. A step budget is the backstop when the heuristics miss.
3. Each call sends the whole transcript so far, and the transcript grows by one call and one result per step. The total is roughly the sum of 1, 2, 3, ... n step-sizes, which grows with n squared. Long-running agents need summarised or trimmed context, not just a step cap.
4. A prompt instruction is a request the model usually follows. A code check always runs. Anything with real-world side effects (money, emails, deletions) needs an enforced rule, approval or human-in-the-loop step outside the model. Prompt injection (lab 9) is one reason the model's judgement cannot be the last line.
5. A clear message that the assistant could not finish, what it did find, and a next step: a hand-off to a human, a link, or a way to retry. Log the transcript so you can see why it stalled and add the case to your evals.

Further reading:

- [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629): Yao et al. (2022), the reason-act-observe loop most tool-using agents follow.
- [Toolformer: Language Models Can Teach Themselves to Use Tools](https://arxiv.org/abs/2302.04761): Schick et al. (2023), on how models learn to call tools.
- Your model provider's documentation on tool use (function calling), which defines the exact message format for tool calls and results.
