---
title: "Serving models at scale"
subtitle: "Module 6: Models, serving and shipping"
---

<!-- layout: title -->
# Serving models at scale
Turn one GPU into many conversations at once.

???
In this lesson we look inside a serving engine. We will split a request into prefill and decode, see why the KV cache limits concurrency, and learn how continuous batching, paged attention and speculative decoding help. Then we size a fleet.

---

<!-- layout: numbers -->
# A fast model, a slow service
- **100 tokens/s** for one user
- **3 s** per 300-token answer, one at a time
- **20 requests a minute** total capacity
- **200 users** arrive at 9 a.m.

???
A simple loop that serves one request at a time feels fast for one person. But it finishes only twenty answers a minute, so the queue explodes when a team logs on. Meanwhile, the GPU's maths units sit mostly idle.

---

<!-- layout: statement -->
# A decode step costs about the same for 1 user or 60
Each step reads all the weights; sharing that read is nearly free.

???
Think of the GPU as a bus on a fixed loop. The trip time is set by reading the weights, not by how many passengers ride. So the goal is a full bus. Two things limit that: seats, which are KV cache memory, and boarding, which is how the scheduler admits new requests.

---

<!-- layout: compare -->
# Two phases, two bottlenecks
## Prefill
- Whole prompt in one pass
- Compute-bound
- Sets time to first token
## Decode
- One token per request per step
- Memory-bandwidth-bound
- Sets time per output token

???
Prefill processes the prompt all at once, so the GPU does lots of maths for each weight it reads. Decode makes one token at a time and spends its time reading memory. That is why batching helps decode so much, and why long prompts hurt time to first token.

---

<!-- layout: anim -->
# The KV cache grows every step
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
Illustrative 7B shape: about 0.13 MB per token.

???
Each request's cache starts at its prompt size and grows by one token per step. Request A, with a three thousand token prompt, uses about six times the memory of C. When C finishes, its memory returns to the pool and a waiting request can join. Long prompts are expensive seats.

---

<!-- layout: numbers -->
# How many requests fit on one GPU
- **80 GB** GPU, 90% usable: **72 GB**
- **14 GB** for 16-bit 7B weights
- **58 GB** left for KV cache, about **440,000 tokens**
- **108 requests** at 4,096 tokens each; **27** without GQA

???
Subtract the weights from usable memory, divide by KV bytes per token, then by tokens per request. With grouped-query attention, about a hundred requests fit. Without it, only twenty-seven. Memory, not compute, usually sets the batch size.

---

<!-- layout: section -->
# Batching
Keep every seat filled.

???
Now the scheduler. Batching decides which requests the GPU advances together, and when new ones can join.

---

<!-- layout: anim -->
# Static versus continuous batching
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
Same 19 token-steps of work: 59% versus 95% slot use.

???
Static batching runs each batch until its longest request ends, so short requests leave idle slots and newcomers wait. Continuous batching, from the Orca paper's iteration-level scheduling, refills a slot at the very next step. The same work finishes in five steps instead of eight.

---

<!-- layout: diagram -->
# Paged attention: KV in blocks
```mermaid
flowchart LR
    L0["A block 0"] --> BT["Block table"]
    L1["A block 1"] --> BT
    L2["A block 2, half full"] --> BT
    BT --> P7["Physical 7"]
    BT --> P2["Physical 2"]
    BT --> P9["Physical 9"]
```
Waste is at most one partial block per request.

???
Older systems reserved one contiguous region per request, sized for the longest possible answer. Kwon and colleagues measured that only about twenty to thirty-eight percent of that memory held real tokens. PagedAttention splits the cache into small blocks, like operating system pages, allocated on demand and mapped through a block table.

---

<!-- layout: bullets -->
# What paging buys you
- Allocate blocks **on demand**, free them at once
- **Share prompt blocks** across requests, copy on write
- Paper reports **under 4%** KV waste
- And **2 to 4×** throughput over the systems it compared

???
Because blocks are small and allocated as needed, almost no memory is wasted. Requests with the same prefix can share blocks until one writes something different. Less waste means bigger batches, which means more throughput. These figures are from the authors' own benchmarks; your gain depends on your workload.

---

<!-- layout: diagram -->
# Speculative decoding
```mermaid
sequenceDiagram
    participant D as Draft model
    participant T as Target model
    D->>T: guess t1 to t4
    T->>T: check all 4 in one pass
    T-->>D: accept t1 to t3, fix t4
```
Same output distribution, fewer slow steps.

???
A small draft model guesses a few tokens. The big model checks them all in one pass, which costs about one normal step. It keeps the agreed prefix and adds its own token. With the standard acceptance rule, the output follows the big model's distribution. It cuts per-user latency, most at small batch sizes.

---

<!-- layout: section -->
# Throughput versus latency
You cannot maximise both.

???
Bigger batches mean more tokens per second in total, and slower tokens for each user. The right operating point comes from your latency target.

---

<!-- layout: numbers -->
# One replica under load, illustrative
- **Batch 1:** 125 tokens/s per user, 125 total
- **Batch 16:** 100 per user, 1,600 total
- **Batch 64:** 63 per user, 4,000 total
- **Batch 128:** 38 per user, 4,900 total

???
These numbers are illustrative, from the shape of a typical load test. Going from sixty-four to one hundred and twenty-eight adds about twenty-three percent throughput while each user slows by forty percent. Size by goodput: requests per second that still meet your latency target.

---

<!-- layout: code -->
# Sizing a fleet
```text
peak: 40 req/s, 1,500 prompt + 300 output tokens
target: p95 TTFT < 1 s, p95 TPOT < 50 ms

load test goodput  = 9 req/s per replica
replicas at 70%    = 40 / (9 × 0.7) = 6.3  -> 7
in flight (Little) = 40 × 12.5 s = 500 -> ~72 per replica
KV per replica     = 72 × 236 MB ≈ 17 GB  (budget 58 GB)
cost               = 7 × $2/h × 730 h = $10,220/month
```
Hypothetical GPU price.

???
Measure goodput on one replica with your real traffic shape. Divide peak load by goodput at seventy percent to leave headroom. Then check memory: Little's law gives about seventy-two requests in flight per replica, which needs about seventeen gigabytes of KV cache, well within budget. Without grouped-query attention it would be about sixty-eight and memory would be the limit.

---

<!-- layout: bullets -->
# Failure modes
- **KV exhaustion:** admit by memory, cap prompt length
- **Prefill storms:** chunk long prefills
- **Cold starts:** loading weights takes minutes; keep warm spares
- **Round-robin routing:** route by queue depth or KV use

???
A burst of long prompts can fill the cache and force evictions. Long prefills stall everyone's next token unless chunked. Scaling up is slow because weights must load. And requests vary hugely in size, so route by load, not by count.

---

<!-- layout: quiz -->
# Users wait, but GPU compute sits at 30%. Most likely cause?
- The model is too small
- Requests are served one at a time or in static batches (correct)
- The KV cache is too large to matter
- Prefill is memory-bandwidth-bound

???
Decode with a small batch spends its time reading weights, so the maths units idle while users queue. Continuous batching fills those idle slots. Prefill is compute-bound, not bandwidth-bound, so the last option has it backwards.

---

<!-- layout: recap -->
# Recap
- Prefill sets TTFT; decode sets time per token
- KV cache memory usually caps the batch
- Continuous batching refills slots every step
- Paged KV removes waste and shares prefixes
- Speculative decoding cuts per-user latency
- Size from goodput, Little's law and headroom

???
A serving engine keeps the bus full. It fits as many requests as memory allows, admits new ones every step, wastes almost no KV memory, and can speculate to cut latency. You size the fleet from measured goodput, then check memory and leave headroom.
