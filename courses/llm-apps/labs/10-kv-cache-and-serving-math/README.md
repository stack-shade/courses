---
title: "KV cache and serving maths"
slug: "10-kv-cache-and-serving-math"
number: 10
afterLesson: "28-serving-models-at-scale"
summary: "Compute model and KV cache memory, then simulate static versus continuous batching for throughput and latency."
estimatedMinutes: 30
status: "review"
---

## Goal

When you serve a model yourself, two numbers decide how many users one GPU can handle: how much memory each active conversation needs, and how well the server keeps the GPU busy. Both can be worked out on paper before you buy hardware. In this lab you will:

- compute the memory for model weights and for the **KV cache**, per token and per sequence;
- see how grouped-query attention, an 8-bit KV cache, 4-bit weights and longer contexts change how many sequences fit;
- simulate a GPU serving a stream of requests with **static batching** and with **continuous batching**;
- compare throughput, time to first token and latency under the same load;
- connect the two parts: batch size is limited by KV cache memory.

This lab goes with [Serving models at scale](../../lessons/28-serving-models-at-scale/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/10-kv-cache-and-serving-math
python3 serving.py --help
```

**Part 1, memory.** The model is a hypothetical 8-billion-parameter decoder with 32 layers, 32 query heads, 8 KV heads and head dimension 128. Those numbers are typical of open models of this size but belong to no specific model. The GPU has 80 GB (`--gpu-gb`), and 10% is reserved for activations and the runtime (`--reserve`, illustrative).

- `weights = parameters x bytes per weight` (2 bytes at 16-bit, 0.5 bytes at 4-bit)
- `KV per token = 2 (K and V) x layers x KV heads x head dim x bytes per value`
- `KV per sequence = KV per token x context length`
- `sequences that fit = (GPU memory - reserve - weights) / KV per sequence`

For the default: `2 x 32 x 8 x 128 x 2 bytes = 131,072 bytes = 128 KiB` per token, and 8,192 tokens make 1 GiB (1.07 GB) per sequence.

**Part 2, batching.** A discrete-event simulation of one GPU. 400 requests arrive at random (Poisson) at 3 per second. Answers are mostly short with a long tail (median 128 tokens, longest 678). Each decode step produces one token for every sequence in the batch and takes `15 ms + 0.5 ms x batch size`, plus prefill time for requests that join. This shape mimics decoding, which is limited by memory bandwidth: a bigger batch costs only a little more per step. All timings are illustrative.

```mermaid
flowchart LR
    Q["Request queue"] --> S{"Scheduler"}
    S -->|"static: fill a batch, run to the longest"| B1["Batch of 16"]
    S -->|"continuous: refill a slot every step"| B2["Rolling batch of 16"]
    B1 --> G["GPU decode step"]
    B2 --> G
```

- **static:** collect up to 16 requests (or wait at most 200 ms), run the batch until its *longest* request finishes, then start the next. Finished requests keep their slot as padding.
- **continuous:** after every step, finished requests leave and waiting requests take their slots.

## Steps

1. **Run both parts.**

   ```bash
   python3 serving.py
   ```

   ```text
   model: 8B params, 32 layers, 32 query heads, head dim 128; GPU 80 GB, 10% reserved

   configuration                weights  KV/token    KV/seq  KV room   seqs
                                     GB       KiB        GB       GB    fit
   ------------------------------------------------------------------------
   MHA (32 KV heads), 16-bit       16.0       512      4.29     56.0     13
   GQA (8 KV heads), 16-bit        16.0       128      1.07     56.0     52
   GQA + 8-bit KV cache            16.0        64      0.54     56.0    104
   GQA + 4-bit weights              4.0       128      1.07     68.0     63
   GQA, context 32k                16.0       128      4.29     56.0     13

   context 8,192 tokens per sequence unless stated; seqs fit = sequences at full context that fit at once

   400 requests, 3 req/s (Poisson), batch size 16, output tokens median 128 max 678
   step = 15 ms + 0.5 ms x batch; prefill 500 tokens x 0.02 ms; static max wait 200 ms

   mode        tokens/s  TTFT p50  TTFT p95  latency p50  latency p95  slot use
   ----------------------------------------------------------------------------
   static           231    68.37s   141.33s       72.03s      143.91s       34%
   continuous       467     0.04s     0.21s        2.72s       10.03s       59%

   slot use = real tokens / (batch size x decode steps); the rest is padding or empty slots
   ```

   **Memory.** The weights take 16 GB, a fifth of the GPU. The rest is for the KV cache, and that decides concurrency. With one KV head per query head (MHA), each sequence at 8k context needs 4.29 GB, so only 13 fit. Sharing each KV head across 4 query heads (GQA) cuts that to 1.07 GB and 52 sequences. An 8-bit KV cache doubles it again. Quantising the weights to 4-bit frees 12 GB, but that only adds 11 sequences. A 4x longer context costs exactly 4x the memory per sequence, back to 13.

   **Batching.** Same GPU, same requests. Static batching delivers 231 tokens per second, which is less than the 3 requests per second need, so the queue grows all run and users wait over a minute for the first token. Only 34% of its slots produce real tokens. The rest is padding while the batch waits for its longest answer. Continuous batching delivers 467 tokens per second (all that was asked for) with a median time to first token of 40 ms.

2. **Check the arithmetic by hand.** In the static run, a batch of 16 runs until its longest answer ends. With this long-tail distribution, the longest of 16 answers is often 3 to 4 times the median. Every step costs `15 + 0.5 x 16 = 23 ms` whether a slot is useful or not. Continuous batching pays the same 23 ms per step at most, but almost every slot does useful work while there is a queue.

## Break it

1. **Make every answer the same length.**

   ```bash
   python3 serving.py --part batching --fixed-output
   ```

   ```text
   400 requests, 3 req/s (Poisson), batch size 16, output tokens median 170 max 170
   step = 15 ms + 0.5 ms x batch; prefill 500 tokens x 0.02 ms; static max wait 200 ms

   mode        tokens/s  TTFT p50  TTFT p95  latency p50  latency p95  slot use
   ----------------------------------------------------------------------------
   static           496     2.45s     4.33s        6.34s        8.22s       74%
   continuous       507     0.04s     1.34s        3.67s        5.29s       66%
   ```

   With equal lengths, no slot waits for a long neighbour, and static batching nearly matches continuous on throughput. The gain from continuous batching comes from variance in answer length, which real chat traffic has a lot of. Continuous still wins on time to first token, because a new request joins at the next step instead of waiting for a batch to finish.

2. **Double the load.**

   ```bash
   python3 serving.py --part batching --rate 6
   python3 serving.py --part batching --rate 6 --batch-size 48
   ```

   ```text
   mode        tokens/s  TTFT p50  TTFT p95  latency p50  latency p95  slot use
   ----------------------------------------------------------------------------
   static           231   103.24s   204.57s      106.96s      207.62s       34%
   continuous       627    10.53s    27.82s       15.24s       32.59s       91%

   with --batch-size 48:
   static           290    70.98s   125.10s       74.93s      139.65s       24%
   continuous       846     0.06s     0.08s        3.95s       13.65s       50%
   ```

   (Header lines omitted.) At 6 requests per second, a batch of 16 is not enough even for continuous batching: it peaks at about 630 tokens per second and the queue grows. A batch of 48 handles the load, because one step for 48 sequences (39 ms) costs much less than three steps for 16 (69 ms). But check part 1: 48 sequences at full 8k context need 48 x 1.07 = 51 GB of KV cache, which fits in the 56 GB available only because this model uses GQA. With MHA, at most 13 fit. Memory sets the ceiling on batch size, and batch size sets throughput.

3. **Use a smaller GPU.**

   ```bash
   python3 serving.py --part memory --gpu-gb 24
   ```

   ```text
   configuration                weights  KV/token    KV/seq  KV room   seqs
   ------------------------------------------------------------------------
   MHA (32 KV heads), 16-bit       16.0       512      4.29      5.6      1
   GQA (8 KV heads), 16-bit        16.0       128      1.07      5.6      5
   GQA + 8-bit KV cache            16.0        64      0.54      5.6     10
   GQA + 4-bit weights              4.0       128      1.07     17.6     16
   GQA, context 32k                16.0       128      4.29      5.6      1
   ```

   (Header lines omitted.) On a 24 GB card the 16-bit weights fill most of the memory, and only 5 sequences at 8k context fit. Here 4-bit weights matter a lot: they triple the room for the KV cache. Which optimisation helps most depends on whether weights or KV cache dominate your memory.

## Questions

1. Why does the KV cache grow with context length but the weights do not?
2. Grouped-query attention cut KV memory by 4x in step 1. Where does the factor of 4 come from?
3. Static batching wasted 66% of its slots in step 1. Why does waiting for a full batch also hurt time to first token?
4. Real servers often allocate KV cache in fixed-size blocks as a sequence grows, instead of reserving the full context up front. Using part 1, why does that let many more sequences run at once?
5. You must serve 10 requests per second with a 2-second p95 time to first token. Which flags would you change in the simulation to find out what that needs?

## Solution notes

1. Weights are fixed: every token uses the same matrices. The KV cache stores a key and a value vector for every past token in every layer, so the model can attend to them without recomputing. One more token in the context means one more set of vectors, in every layer.
2. The model has 32 query heads but only 8 KV heads, so each KV head is shared by 4 query heads. The cache stores only the KV heads: 8 instead of 32. The trade is a small loss of model capacity, which model designers accept because of this memory saving.
3. A request that arrives just after a batch starts must wait for the whole batch to finish, including its longest answer, before it can even start prefill. With continuous batching it joins at the next decode step, a few tens of milliseconds later.
4. Part 1 assumes every sequence reserves its full 8k context. Most conversations are much shorter (a 500-token prompt plus a 150-token answer here, about 650 tokens). Allocating blocks on demand means a typical sequence uses about 8% of the reserved amount, so many more sequences fit, and memory is not lost to fragmentation. This is the idea behind paged KV cache management in open-source serving engines.
5. Set `--rate 10`, then raise `--batch-size` until TTFT p95 is under 2 seconds. Then check in part 1 whether that many sequences fit for your context length (`--context`), and change `--kv-heads`, 8-bit KV or the GPU size if not. If no setting works on one GPU, you need more replicas, and the simulation tells you roughly how many.

Further reading:

- [Efficient Memory Management for Large Language Model Serving with PagedAttention](https://arxiv.org/abs/2309.06180): Kwon et al. (2023), on paged KV cache management.
- [Orca: A Distributed Serving System for Transformer-Based Generative Models](https://www.usenix.org/conference/osdi22/presentation/yu): Yu et al. (OSDI 2022), which introduced iteration-level (continuous) batching.
- [GQA: Training Generalized Multi-Query Transformer Models from Multi-Head Checkpoints](https://arxiv.org/abs/2305.13245): Ainslie et al. (2023), on grouped-query attention.
- [Fast Transformer Decoding: One Write-Head is All You Need](https://arxiv.org/abs/1911.02150): Shazeer (2019), on multi-query attention.
