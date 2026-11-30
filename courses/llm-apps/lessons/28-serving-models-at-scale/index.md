---
title: "Serving models at scale"
slug: "28-serving-models-at-scale"
number: 28
module: "models-and-shipping"
summary: "How serving engines turn one GPU into many concurrent conversations: prefill and decode, the KV cache, continuous batching, paged attention, speculative decoding and fleet sizing."
objectives:
  - "Explain prefill, decode and the KV cache"
  - "Explain how continuous batching raises throughput"
  - "Size a GPU fleet for a target load"
prerequisites: ["05-cost-and-latency", "27-running-models-locally"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Efficient Memory Management for Large Language Model Serving with PagedAttention (Kwon et al., 2023)"
    url: "https://arxiv.org/abs/2309.06180"
  - title: "Orca: A Distributed Serving System for Transformer-Based Generative Models (Yu et al., OSDI 2022)"
    url: "https://www.usenix.org/conference/osdi22/presentation/yu"
  - title: "Fast Inference from Transformers via Speculative Decoding (Leviathan et al., 2023)"
    url: "https://arxiv.org/abs/2211.17192"
  - title: "Accelerating Large Language Model Decoding with Speculative Sampling (Chen et al., 2023)"
    url: "https://arxiv.org/abs/2302.01318"
  - title: "vLLM documentation"
    url: "https://docs.vllm.ai/"
---

## Why this matters

A team self-hosts a 7B model for an internal assistant on one GPU with 80 GB of memory. Their first server is a simple loop: take a request, generate the answer, take the next request. One user gets about 100 tokens per second, which feels fast.

Then 200 people start using it at 9 a.m. Each answer is about 300 tokens, so each request holds the GPU for about 3 seconds. The server can finish about 20 requests a minute. By 9:05 the queue is hundreds deep and people wait minutes for a reply.

The odd part: the GPU's compute units are mostly idle during all this. Generating one token for one user reads all 14 GB of weights from memory and does very little maths with them. Reading the weights once and using them for 64 users at the same step costs almost the same time as using them for one.

That gap, between "busy" and "doing useful work", is what serving engines close. This lesson explains how: the two phases of a request, the KV cache that limits how many users fit, continuous batching, paged attention, speculative decoding, and how to size a fleet from a load test.

## Mental model

Think of the GPU as a bus on a fixed loop. Each decode step is one trip around the loop, and the trip time is set mostly by the route (reading all the weights), not by the passengers. One passenger or 60, the trip takes about the same time. So you want the bus full.

Two things limit how full it gets:

1. **Seats.** Each passenger needs memory for their KV cache, and it grows with every token they generate. Memory, not compute, usually caps the batch.
2. **Boarding.** If passengers can only board at the depot, seats go empty while the bus finishes a long trip. Letting people on and off at every stop is continuous batching.

```mermaid
flowchart LR
    Q["Request queue"] --> S["Scheduler"]
    S --> P["Prefill: whole prompt at once"]
    P --> KV["KV cache blocks"]
    KV --> D["Decode step for whole batch"]
    D --> KV
    D --> O["Stream tokens to users"]
    D -->|"request done"| F["Free its KV blocks"]
    F --> S
```

Notice the loop between decode and the KV cache. Every step adds one token per running request to the cache, and every finished request gives memory back to the scheduler, which can then admit someone from the queue.

## Prefill, decode and the KV cache

A request has two phases with very different costs.

### Prefill

**Prefill** processes the whole prompt in one forward pass. All prompt tokens go through the model together, so the GPU does many multiplications for each weight it reads. Prefill is **compute-bound**: the arithmetic units are the bottleneck. It writes the key and value vectors for every prompt token into the KV cache, and produces the first output token. Its duration is most of your **time to first token** (TTFT), and it grows with prompt length.

### Decode

**Decode** produces the remaining tokens, one per step. Each step reads all the weights and the request's KV cache, but does work for only one new token per request. Decode is **memory-bandwidth-bound**. The time between tokens is the **time per output token** (TPOT), also called inter-token latency.

| | Prefill | Decode |
|---|---|---|
| Tokens per pass | The whole prompt | One per running request |
| Bottleneck | Compute | Memory bandwidth |
| User-facing metric | Time to first token | Time per output token |
| Grows with | Prompt length | Output length, batch size |
| Benefit of batching | Small; already busy | Large; weights read once for all |

### The KV cache grows every step

From lesson 27, the KV cache needs 2 × layers × KV heads × head size × bytes per token. For our illustrative 7B shape (32 layers, 8 KV heads, head size 128, 16-bit), that is 131,072 bytes, about 0.13 MB per token. Watch four requests share one GPU:

```anim
{
  "type": "bars",
  "title": "KV cache of four requests in one batch",
  "unit": "MB",
  "max": 500,
  "frames": [
    { "bars": [{ "label": "A 3,000 prompt", "value": 393 }, { "label": "B 1,000 prompt", "value": 131 }, { "label": "C 500 prompt", "value": 66 }, { "label": "D 2,000 prompt", "value": 262 }], "caption": "Prefill writes each whole prompt into the cache at once." },
    { "bars": [{ "label": "A 3,000 prompt", "value": 427 }, { "label": "B 1,000 prompt", "value": 165 }, { "label": "C 500 prompt", "value": 99 }, { "label": "D 2,000 prompt", "value": 296 }], "caption": "After 256 decode steps, each request has grown by 34 MB." },
    { "bars": [{ "label": "A 3,000 prompt", "value": 460 }, { "label": "B 1,000 prompt", "value": 198 }, { "label": "C 500 prompt", "value": 133 }, { "label": "D 2,000 prompt", "value": 329 }], "highlight": ["C 500 prompt"], "caption": "After 512 steps, C finishes its answer." },
    { "bars": [{ "label": "A 3,000 prompt", "value": 460 }, { "label": "B 1,000 prompt", "value": 198 }, { "label": "E 1,500 prompt", "value": 197 }, { "label": "D 2,000 prompt", "value": 329 }], "highlight": ["E 1,500 prompt"], "caption": "C's memory is freed, and new request E takes the space." }
  ]
}
```

Notice two things. The cache size depends mostly on prompt length, so one long-prompt user costs as much memory as several short ones. And memory comes back only when a request ends, so how the server admits new requests decides how well memory is used.

How many requests fit? On an 80 GB GPU, the 16-bit weights take 14 GB. If the engine may use 90% of memory, about 72 − 14 = 58 GB is left for KV cache. At 0.13 MB per token that is about 440,000 tokens. With 4,096 tokens per request (prompt plus output), about **108 requests** fit at once. Without grouped-query attention (0.52 MB per token), only about 27 would.

## Batching: static versus continuous

A batch is the set of requests the GPU advances together in one step.

**Static batching** collects a batch, runs it until every request in it is done, then starts the next. Requests finish at different times, because answers have different lengths. Finished requests leave idle slots that cannot be refilled until the longest request ends, and new arrivals wait at the door.

**Continuous batching**, introduced as iteration-level scheduling in the Orca paper (Yu et al., 2022), makes the scheduling decision at every step. When a request finishes, its slot is refilled at the next step from the queue.

Here are eight queued requests with output lengths of 2, 5, 3, 1, 2, 3, 1 and 2 tokens, on a server with four slots:

```anim
{
  "type": "table",
  "title": "Static versus continuous batching, 4 slots",
  "columns": ["step", "slot 1", "slot 2", "slot 3", "slot 4"],
  "frames": [
    { "rows": [["1", "R1", "R2", "R3", "R4"], ["2", "R1", "R2", "R3", "idle"], ["3", "idle", "R2", "R3", "idle"], ["4", "idle", "R2", "idle", "idle"], ["5", "idle", "R2", "idle", "idle"]], "highlightRows": [3, 4], "caption": "Static: the first batch runs until R2, its longest, finishes at step 5." },
    { "rows": [["1", "R1", "R2", "R3", "R4"], ["2", "R1", "R2", "R3", "idle"], ["3", "idle", "R2", "R3", "idle"], ["4", "idle", "R2", "idle", "idle"], ["5", "idle", "R2", "idle", "idle"], ["6", "R5", "R6", "R7", "R8"], ["7", "R5", "R6", "idle", "R8"], ["8", "idle", "R6", "idle", "idle"]], "caption": "Static: 8 steps in total, with 13 of 32 slot-steps idle." },
    { "rows": [["1", "R1", "R2", "R3", "R4"], ["2", "R1", "R2", "R3", "R5"], ["3", "R6", "R2", "R3", "R5"]], "highlight": [[1, 4], [2, 1]], "caption": "Continuous: R5 takes R4's slot at step 2, R6 takes R1's at step 3." },
    { "rows": [["1", "R1", "R2", "R3", "R4"], ["2", "R1", "R2", "R3", "R5"], ["3", "R6", "R2", "R3", "R5"], ["4", "R6", "R2", "R7", "R8"], ["5", "R6", "R2", "idle", "R8"]], "highlightRows": [4], "caption": "Continuous: all eight finish in 5 steps, with 1 idle slot-step." }
  ]
}
```

Notice that both schedules do the same 19 token-steps of useful work. Static batching needs 8 steps (59% of slots busy). Continuous batching needs 5 (95% busy). Short requests also finish sooner, because they no longer wait behind a long one.

The same comparison in code:

```python
from collections import deque


def static_batching(lengths: list[int], slots: int) -> int:
    """Steps to finish when each batch waits for its longest request."""
    steps = 0
    for i in range(0, len(lengths), slots):
        steps += max(lengths[i:i + slots])
    return steps


def continuous_batching(lengths: list[int], slots: int) -> int:
    """Steps to finish when a free slot is refilled at the next step."""
    queue = deque(lengths)
    running: list[int] = []          # tokens left for each running request
    steps = 0
    while queue or running:
        while queue and len(running) < slots:
            running.append(queue.popleft())
        running = [left - 1 for left in running]   # one decode step for all
        running = [left for left in running if left > 0]
        steps += 1
    return steps


# output lengths in tokens for eight queued requests
lengths = [2, 5, 3, 1, 2, 3, 1, 2]
useful = sum(lengths)
for name, fn in [("static", static_batching), ("continuous", continuous_batching)]:
    steps = fn(lengths, slots=4)
    print(f"{name:>10}: {steps} steps, slot use {useful / (steps * 4):.0%}")
```

It prints:

```text
    static: 8 steps, slot use 59%
continuous: 5 steps, slot use 95%
```

This model ignores prefill. In a real engine, a joining request's prefill shares the GPU with other requests' decode steps, and a long prompt can briefly slow everyone's next token. Many engines split long prefills into chunks and mix them with decode steps to smooth this out.

## Paged attention: memory without waste

Continuous batching needs memory to come and go quickly. Early serving systems reserved one contiguous region of KV memory per request, sized for the maximum possible output length, because they could not know the real length in advance.

That wastes memory three ways: space reserved for tokens that are never generated, gaps between regions of different sizes (fragmentation), and duplicate copies when several outputs share the same prompt. Kwon et al. (2023) measured existing systems and found that only about 20% to 38% of KV cache memory held actual token data.

**PagedAttention**, from the same paper, borrows the idea of virtual memory pages from operating systems. The KV cache is split into fixed-size **blocks**, for example 16 tokens each. A request's cache is a list of blocks that need not be next to each other. A **block table** maps each request's logical blocks to physical blocks, and the attention kernel follows that table.

```mermaid
flowchart LR
    L0["A block 0: tokens 1-16"]
    L1["A block 1: tokens 17-32"]
    L2["A block 2: tokens 33-40"]
    BT["Block table for A"]
    L0 --> BT
    L1 --> BT
    L2 --> BT
    BT --> P7["Physical block 7"]
    BT --> P2["Physical block 2"]
    BT --> P9["Physical block 9"]
```

Notice that block 2 is only half full. The waste per request is at most one partial block, not a whole maximum-length reservation. New blocks are allocated only when a request needs them, and freed the moment it ends.

Two more benefits follow:

- **Sharing.** Requests that start with the same prompt can point at the same physical blocks. A block is copied only when one request needs to write something different (copy-on-write). This helps when you sample several answers to one prompt, and when many requests share a long system prompt.
- **Bigger batches.** Less waste means more requests fit, which means more throughput from the same GPU.

The paper reports under 4% KV memory waste with this scheme, and 2 to 4 times the throughput of the systems it compared against, at similar latency. These figures come from the authors' own benchmarks; your gain depends on your prompt and output lengths. The open-source engine from that paper, vLLM, is one example of a serving engine built on these ideas.

## Speculative decoding

Batching raises total throughput. It does not make one user's answer arrive faster. **Speculative decoding** targets that per-user latency.

The idea: a small, fast **draft model** guesses the next few tokens, say 4. The large **target model** then checks all 4 in a single forward pass, which costs about the same as generating one token, because decode is bound by reading the weights, not by the number of positions. The target keeps the longest prefix of guesses it agrees with, plus one token of its own.

```mermaid
sequenceDiagram
    participant Draft as Draft model
    participant Target as Target model
    participant Out as Output
    Draft->>Draft: guess 4 tokens, fast
    Draft->>Target: proposed tokens t1 to t4
    Target->>Target: score all 4 in one pass
    Target->>Out: accept t1, t2, t3
    Target->>Out: replace t4 with its own token
    Note over Draft,Target: 4 tokens for about one target step
```

Notice that the output always comes from the target's judgement. With the acceptance rule in Leviathan et al. (2023) and Chen et al. (2023), the output follows the same distribution as the target model alone. You get the same quality, faster, when the draft guesses well.

The catch: speed-up depends on how often the draft is right, which varies by task (predictable text like code or boilerplate accepts more). And at large batch sizes the GPU is already busy, so the extra verification work competes with other requests. Speculative decoding helps most for latency-sensitive traffic at small or moderate batch sizes.

## Throughput versus latency

You cannot maximise both. A bigger batch reads the weights once for more requests, so total tokens per second rise. But each step does more work, so every user waits longer between tokens.

Here is the shape of a typical load test for one replica. The numbers are illustrative; measure your own.

| Batch size | Step time | Per-user speed | Total output throughput |
|---|---|---|---|
| 1 | 8 ms | 125 tokens/s | 125 tokens/s |
| 16 | 10 ms | 100 tokens/s | 1,600 tokens/s |
| 64 | 16 ms | 63 tokens/s | 4,000 tokens/s |
| 128 | 26 ms | 38 tokens/s | 4,900 tokens/s |

Notice the diminishing returns: from 64 to 128, total throughput rises by about 23% while each user slows by 40%. The right operating point comes from your latency target, not from the maximum throughput.

Useful terms:

- **Throughput:** total tokens or requests per second across all users.
- **Latency:** what one user sees: TTFT and TPOT, at p50 and p95.
- **Goodput:** requests per second that meet the latency target. This is the number to size by.

## Worked example

A company serves a chat assistant on its own GPUs. Size the fleet.

**Assumptions (illustrative):**

- Peak load: 40 requests per second.
- Average prompt: 1,500 tokens. Average output: 300 tokens.
- Targets: p95 TTFT under 1 s, p95 TPOT under 50 ms (at least 20 tokens per second per user).
- Model: the illustrative 7B shape at 16 bits, one 80 GB GPU per replica, continuous batching and paged KV cache.

**Step 1: total work at peak.**

- Output tokens: 40 × 300 = 12,000 tokens per second.
- Prompt tokens to prefill: 40 × 1,500 = 60,000 tokens per second.

**Step 2: measure goodput per replica.** Run a load test with your real prompt and output length mix. Raise the request rate until p95 TTFT or p95 TPOT breaks its target. Suppose one replica holds both targets up to **9 requests per second** and breaks at 10.

**Step 3: replicas for peak.** 40 / 9 = 4.4, so 5 replicas at full goodput. Running at the edge leaves no room for spikes or a failed GPU, so plan to run at 70% of goodput: 40 / (9 × 0.7) = 6.3, so **7 replicas**.

**Step 4: check memory with Little's law.** Concurrency = arrival rate × time in system. Each request spends about 0.5 s in prefill and queueing plus 300 × 40 ms = 12 s decoding, so about 12.5 s. That gives 40 × 12.5 = 500 requests in flight across the fleet, or about 72 per replica.

- KV per request: (1,500 + 300) × 0.13 MB ≈ 236 MB.
- KV per replica: 72 × 236 MB ≈ 17 GB, well inside the 58 GB KV budget.
- Cross-check throughput: 72 requests each getting a token every 40 ms is 72 / 0.04 = 1,800 tokens per second per replica. Across 7 replicas that is 12,600, just above the 12,000 needed.

The check passes, so this fleet is limited by step time, not memory. Without GQA, KV per replica would be 4 × 17 ≈ 68 GB, over budget, and memory would cap the batch instead. That is why the KV maths belongs in every sizing exercise.

**Step 5: cost.** At a hypothetical $2 per GPU-hour, 7 GPUs for 730 hours a month cost 7 × 2 × 730 = **$10,220 a month**, whether the traffic is at peak or not. If off-peak traffic is low, autoscaling down to 2 replicas at night cuts that, at the cost of a few minutes of model loading time when scaling back up.

```mermaid
flowchart LR
    U["Users"] --> LB["Load balancer"]
    LB --> R["Router: least loaded"]
    R --> G1["Replica 1"]
    R --> G2["Replica 2"]
    R --> G3["Replicas 3 to 7"]
    G1 --> M["Metrics: queue, TTFT, TPOT, KV use"]
    G2 --> M
    G3 --> M
    M --> AS["Autoscaler"]
```

Notice that the router balances on load, not round-robin. Requests differ wildly in prompt and output length, so equal request counts do not mean equal work. Route by queue depth or KV memory use.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| One request at a time | Simplest, lowest per-user latency | Wastes most of the GPU | Prototypes and single users |
| Static batching | Higher throughput, simple | Idle slots, head-of-line waiting | Offline batch jobs with similar lengths |
| Continuous batching | High slot use, short requests finish early | Scheduler complexity, prefill interference | Any online serving |
| Paged KV cache | Near-zero memory waste, prefix sharing | Custom attention kernels | Almost always, via a serving engine |
| Speculative decoding | Lower per-user latency, same output distribution | Extra draft model, gain varies by task | Latency-sensitive traffic, small batches |
| Larger max batch | More total throughput | Higher TPOT per user | Throughput matters more than speed per user |

Failure modes to plan for:

- **KV exhaustion.** A burst of long prompts fills the cache. Engines then pause or evict requests and recompute later, which spikes latency. Cap prompt length and admit by memory, not count.
- **Prefill storms.** Many long prompts arriving together stall decode for everyone. Chunked prefill and per-tenant limits smooth it.
- **Cold starts.** Loading 14 GB to 140 GB of weights takes from seconds to minutes. Autoscaling must start early, and you need warm spare capacity.
- **Averages hide tails.** A fleet that meets average latency may miss p95 under real length distributions. Load test with real traffic shapes.

## Common mistakes

- **Sizing from single-request speed:** one user's tokens per second says nothing about capacity under batching. Size from measured goodput at your latency target.
- **Ignoring the KV cache in capacity plans:** memory often caps the batch before compute does. Compute KV per request and concurrency by Little's law.
- **Round-robin load balancing:** requests vary by 100× in work. Route by queue depth or KV use.
- **Testing with short synthetic prompts:** TTFT and memory both scale with prompt length. Replay real prompt and output length distributions.
- **Expecting speculative decoding to raise throughput:** it targets per-user latency, and at high batch sizes it may not help. Measure both before enabling it.
- **Running at 100% of goodput:** any spike or failed GPU breaks the latency target. Keep headroom, typically 20% to 30%, plus a spare replica.

## In an interview

This comes up as "How would you serve an open-weight model to 10,000 users?" or "Why is our GPU at 30% utilisation but users wait?"

A strong answer covers: prefill is compute-bound and sets TTFT, decode is bandwidth-bound and sets TPOT; batching amortises the weight reads; the KV cache limits batch size, with the per-token formula and GQA; continuous batching refills slots every step; paged KV memory removes fragmentation and allows prefix sharing; speculative decoding for latency; and sizing from goodput, Little's law and headroom.

Likely follow-ups:

- **"Why does batching help decode but not prefill much?"** Decode does little maths per weight read, so sharing one read across many requests is nearly free. Prefill already does lots of maths per weight, so the GPU is already busy.
- **"What limits batch size?"** Usually KV cache memory, and the TPOT target: larger batches slow every step.
- **"Does speculative decoding change the output?"** With the standard acceptance rule, no: the output follows the target model's distribution. It changes only speed.

## Practice

1. A model has 40 layers, 8 KV heads and head size 128, with 16-bit KV. A GPU leaves 40 GB for KV cache. How many requests of 3,000 tokens each fit at once?

> [!TIP]
> **Answer:** KV per token: 2 × 40 × 8 × 128 × 2 = 163,840 bytes. Per request: 163,840 × 3,000 ≈ 0.49 GB. 40 / 0.49 ≈ 81 requests.

2. With four slots and requests of output lengths 4, 1, 1, 1, 4, 1, 1, 1 tokens, how many steps does static batching take, and how many does continuous batching take?

> [!TIP]
> **Answer:** Static: two batches, each limited by its 4-token request, so 4 + 4 = 8 steps. Continuous: the three 1-token slots are refilled each step, so the second 4-token request starts at step 2 and finishes at step 5, and the six short requests are done by step 3. Total: 5 steps.

3. A replica meets your latency targets up to 6 requests per second. Peak load is 50 requests per second, and you want to run at 75% of goodput. How many replicas do you need?

> [!TIP]
> **Answer:** 50 / (6 × 0.75) = 11.1, so 12 replicas. Add one spare if a single failure must not break the target.

## Recap

- Prefill processes the prompt at once, is compute-bound, and sets time to first token.
- Decode makes one token per step, is memory-bandwidth-bound, and sets time per output token.
- The KV cache grows every step and usually caps how many requests fit on a GPU.
- Continuous batching refills free slots every step, raising slot use and cutting queueing.
- Paged attention stores KV in small blocks with a block table, removing most waste and allowing prefix sharing.
- Speculative decoding uses a draft model to cut per-user latency without changing the output distribution.
- Size fleets from measured goodput at your latency target, check memory with Little's law, and keep headroom.

## Further reading

- [Efficient Memory Management for LLM Serving with PagedAttention (Kwon et al.)](https://arxiv.org/abs/2309.06180): the paged KV cache, its block table and the vLLM engine.
- [Orca (Yu et al., OSDI 2022)](https://www.usenix.org/conference/osdi22/presentation/yu): iteration-level scheduling, the idea behind continuous batching.
- [Fast Inference from Transformers via Speculative Decoding (Leviathan et al.)](https://arxiv.org/abs/2211.17192): the draft-and-verify method and its acceptance rule.
- [Accelerating LLM Decoding with Speculative Sampling (Chen et al.)](https://arxiv.org/abs/2302.01318): an independent version of the same idea applied to a large model.
- [vLLM documentation](https://docs.vllm.ai/): a serving engine's options for batching, memory and parallelism.
