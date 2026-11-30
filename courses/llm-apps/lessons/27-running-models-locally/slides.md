---
title: "Running models locally"
subtitle: "Module 6: Models, serving and shipping"
---

<!-- layout: title -->
# Running models locally
Will it fit, and how fast will it be? Answer both with arithmetic.

???
In this lesson we run open-weight models on a laptop or one GPU. We will compute memory for the weights and the KV cache, see what quantization does, and decide when local inference is worth it.

---

<!-- layout: numbers -->
# Same model, two downloads
- **14 GB** file at 16 bits: the laptop swaps
- **3.9 GB** file at about 4.5 bits: fluent output
- **16 GB** of laptop memory in both cases

???
Two developers download the same seven billion parameter model. One gets the sixteen-bit file and the laptop grinds to a halt. The other gets a four-bit quantized file and it runs well. The difference is bytes per weight.

---

<!-- layout: diagram -->
# Three things must fit
```mermaid
flowchart LR
    W["Weights"] --> M["Total memory"]
    K["KV cache"] --> M
    O["Overhead"] --> M
    M --> F{"Fits?"}
```
Weights are fixed; the KV cache grows with context and users.

???
Think of memory as a suitcase. The weights are a fixed size set by parameters and precision. The KV cache grows with every token in context and every request in flight. Add an allowance for the runtime. If the total does not fit in fast memory, you swap or offload, and speed collapses.

---

<!-- layout: code -->
# Weight memory
```text
weights = params × bits per weight / 8

7B  at 16 bits  = 14.0 GB     70B at 16 bits  = 140.0 GB
7B  at 8.5 bits =  7.4 GB     70B at 8.5 bits =  74.4 GB
7B  at 4.5 bits =  3.9 GB     70B at 4.5 bits =  39.4 GB

1 GB = 10^9 bytes in this lesson
```

???
Multiply parameters by bits and divide by eight. A seven billion parameter model is fourteen gigabytes at sixteen bits and under four at four and a half. A seventy billion model at sixteen bits needs one hundred and forty gigabytes, which is two large GPUs just for the weights.

---

<!-- layout: bullets -->
# How quantization works
- Map each weight onto few levels: **16 levels at 4 bits**
- Split weights into **blocks of 32**, one scale per block
- (32 × 4 + 16) / 32 = **4.5 bits per weight**
- **GGUF** is one single-file format that stores all of this

???
Quantization rounds each weight onto a small set of levels. Small blocks each keep their own scale, which protects accuracy but adds overhead. That is why a four-bit file costs about four and a half bits per weight. GGUF, used by llama.cpp, is one example of a file format that bundles weights, scales and tokenizer.

---

<!-- layout: anim -->
# Memory per quantization level
```anim
{
  "type": "bars",
  "title": "Weight memory for a 7B model",
  "unit": "GB",
  "max": 16,
  "frames": [
    { "bars": [{ "label": "16-bit", "value": 14.0 }], "caption": "At 16 bits per weight, 7 billion weights take 14 GB." },
    { "bars": [{ "label": "16-bit", "value": 14.0 }, { "label": "8.5-bit", "value": 7.4 }], "highlight": ["8.5-bit"], "caption": "8-bit blocks with scales take about 8.5 bits: 7.4 GB." },
    { "bars": [{ "label": "16-bit", "value": 14.0 }, { "label": "8.5-bit", "value": 7.4 }, { "label": "4.5-bit", "value": 3.9 }], "highlight": ["4.5-bit"], "caption": "4-bit blocks with scales take about 4.5 bits: 3.9 GB." },
    { "bars": [{ "label": "16-bit", "value": 14.0 }, { "label": "8.5-bit", "value": 7.4 }, { "label": "4.5-bit", "value": 3.9 }, { "label": "3.5-bit", "value": 3.1 }], "highlight": ["3.5-bit"], "caption": "Going lower saves less memory each step and costs more quality." }
  ]
}
```
Run your evals on the exact file you deploy.

???
Each step down saves less. Sixteen to eight and a half bits saves six point six gigabytes. Four and a half to three and a half saves under one gigabyte, and that is where quality loss usually becomes visible. Eight bits is close to the original; four to five bits is the common sweet spot.

---

<!-- layout: section -->
# The KV cache
The part that grows with every token.

???
The weights are fixed. The KV cache is the memory that scales with context length and with the number of requests running at once.

---

<!-- layout: code -->
# KV cache per token
```text
KV bytes/token = 2 × layers × kv_heads × head_dim × bytes

7B:  2 × 32 × 8 × 128 × 2 = 131,072 B  ≈ 0.13 MB
70B: 2 × 80 × 8 × 128 × 2 = 327,680 B  ≈ 0.33 MB

× tokens in context × concurrent requests
```

???
The two is one key and one value. Each layer stores them for each KV head. Our illustrative seven billion shape costs about a tenth of a megabyte per token, the seventy billion shape about a third. Multiply by context length and by how many requests are in flight.

---

<!-- layout: diagram -->
# Grouped-query attention
```mermaid
flowchart TD
    Q1["Query heads 1-4"] --> K1["KV head 1"]
    Q2["Query heads 5-8"] --> K2["KV head 2"]
    Q3["...more groups"] --> K3["...one KV head each"]
```
32 query heads, 8 KV heads: the cache is 4× smaller.

???
In classic multi-head attention, every query head has its own key and value. Grouped-query attention lets a group of query heads share one key and value head. The model still computes all its attention patterns, but stores far fewer keys and values. Read kv heads from the model config, not the attention head count.

---

<!-- layout: numbers -->
# Long context is not free
- **1.07 GB** KV for a 7B at 8k tokens with GQA
- **4.29 GB** at 32k tokens, more than its 4-bit weights
- **21.5 GB** for a 70B at 8k without GQA
- **2.68 GB** for the same 70B with GQA

???
At a thirty-two thousand token context, a small model's KV cache outgrows its quantized weights. Without grouped-query attention, a seventy billion model would need over twenty gigabytes for one eight thousand token conversation. With it, under three.

---

<!-- layout: section -->
# Local runtimes
Load a file, manage memory, serve an API.

???
Now let's run something. Local runtimes turn a model file into an HTTP endpoint on your machine.

---

<!-- layout: compare -->
# Two common runtimes
## llama.cpp
- C and C++ engine for GGUF files
- CPU, GPU, or split between them
- Ships a small HTTP server
## Ollama
- Model library and command line
- `ollama pull`, `ollama run`
- Local HTTP API, default port 11434

???
These are examples of a category. llama.cpp is the engine, with fine control over layers on the GPU and context size. Ollama wraps an engine with a model library and a simple API. Both let your app call a local model much like a hosted one.

---

<!-- layout: statement -->
# Decode speed ≈ bandwidth ÷ weight bytes
100 GB/s ÷ 3.9 GB ≈ 25 tokens per second, at best.

???
Every output token reads all the weights once. So the ceiling is memory bandwidth divided by the size of the weights. That is why quantization makes generation faster, not just smaller. The bandwidth figure here is illustrative; real speeds land below the ceiling.

---

<!-- layout: anim -->
# Does a 70B fit in 48 GB?
```anim
{
  "type": "table",
  "title": "Does a 70B model fit in 48 GB?",
  "columns": ["item", "8k context", "32k context", "32k, 8-bit KV"],
  "frames": [
    { "rows": [["weights 4.5-bit", "39.4 GB", "39.4 GB", "39.4 GB"]], "caption": "70 billion weights at 4.5 bits take 39.4 GB in every case." },
    { "rows": [["weights 4.5-bit", "39.4 GB", "39.4 GB", "39.4 GB"], ["KV cache", "2.7 GB", "10.7 GB", "5.4 GB"]], "highlight": [[1, 2]], "caption": "The KV cache grows to 10.7 GB at 32k tokens with 16-bit values." },
    { "rows": [["weights 4.5-bit", "39.4 GB", "39.4 GB", "39.4 GB"], ["KV cache", "2.7 GB", "10.7 GB", "5.4 GB"], ["overhead", "1.0 GB", "1.0 GB", "1.0 GB"]], "caption": "Add about 1 GB for the runtime and buffers." },
    { "rows": [["weights 4.5-bit", "39.4 GB", "39.4 GB", "39.4 GB"], ["KV cache", "2.7 GB", "10.7 GB", "5.4 GB"], ["overhead", "1.0 GB", "1.0 GB", "1.0 GB"], ["total", "43.1 GB", "51.1 GB", "45.8 GB"]], "highlightRows": [3], "caption": "8k fits, 32k does not, 32k with an 8-bit KV cache just fits." }
  ]
}
```

???
The weights are the same in every column. At eight thousand tokens the total is forty-three gigabytes and fits. At thirty-two thousand it is fifty-one and does not. Quantizing the KV cache to eight bits brings it back to about forty-six, which just fits.

---

<!-- layout: bullets -->
# When local is worth it
- Data **must not leave** the machine or network
- **Offline** or air-gapped use
- **Steady load** that keeps hardware busy
- Not for bursty traffic or **many concurrent users**

???
Go local for privacy, offline use, or a steady workload. Idle hardware still costs money, so bursty traffic usually belongs on an API. And local runtimes serve one user or a few; many concurrent users need a serving engine with batching, which is next lesson.

---

<!-- layout: quiz -->
# A model has 32 attention heads and 8 KV heads. You use 32 in the KV formula. What happens?
- You overestimate the KV cache by 4× (correct)
- You underestimate the KV cache by 4×
- The estimate is correct; heads do not matter
- You overestimate the weight memory

???
With grouped-query attention, only the KV heads are cached. Using the query head count multiplies the estimate by the group size, here four. The weights are a separate calculation.

---

<!-- layout: recap -->
# Recap
- Memory = weights + KV cache + overhead
- Weights = params × bits / 8; "4-bit" is about 4.5
- KV = 2 × layers × KV heads × head size × bytes × tokens
- GQA shrinks the cache by the group size
- Decode speed ≈ bandwidth ÷ weight bytes
- Eval the exact quantized file before you ship it

???
You can now answer "will it fit" and "how fast" with arithmetic. Quantization shrinks and speeds up the weights, grouped-query attention shrinks the cache, and long context can still blow your budget. Always re-run your evals on the exact file you deploy.
