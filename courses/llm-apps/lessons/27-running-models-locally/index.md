---
title: "Running models locally"
slug: "27-running-models-locally"
number: 27
module: "models-and-shipping"
summary: "Run open-weight models on a laptop or a single GPU: local runtimes, quantization, and the memory maths for weights and the KV cache."
objectives:
  - "Estimate memory for a model at a given precision"
  - "Run a quantized model with a local runtime"
  - "Decide when local inference is worth it"
prerequisites: ["03-how-generation-works", "26-choosing-a-model"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "llama.cpp repository and documentation"
    url: "https://github.com/ggml-org/llama.cpp"
  - title: "Ollama documentation"
    url: "https://github.com/ollama/ollama/tree/main/docs"
  - title: "GQA: Training Generalized Multi-Query Transformer Models from Multi-Head Checkpoints (Ainslie et al., 2023)"
    url: "https://arxiv.org/abs/2305.13245"
  - title: "Fast Transformer Decoding: One Write-Head is All You Need (Shazeer, 2019)"
    url: "https://arxiv.org/abs/1911.02150"
  - title: "LLM.int8(): 8-bit Matrix Multiplication for Transformers at Scale (Dettmers et al., 2022)"
    url: "https://arxiv.org/abs/2208.07339"
---

## Why this matters

A developer downloads an open-weight model with 7 billion parameters to try it on a laptop with 16 GB of memory. The download is 14 GB. The runtime starts, the fans spin up, the laptop starts swapping to disk, and it produces one word every few seconds.

A colleague downloads "the same model" as a 4 GB file and gets a fluent answer at a comfortable reading speed on the same laptop. The difference is **quantization**: storing each weight in about 4.5 bits instead of 16. That one choice cut the weight memory by a factor of 3.5 and, because generation speed on a laptop is limited by how fast memory can be read, made each token much faster too.

Before you run any model locally, you should be able to answer two questions with arithmetic, not trial and error: **will it fit**, and **how fast will it be**. This lesson gives you the formulas, works them for illustrative 7B and 70B models, and ends with when local inference is worth the trouble.

## Mental model

Think of memory as a suitcase. Three things must fit inside it:

1. **The weights.** Fixed size: number of parameters × bytes per parameter.
2. **The KV cache.** Grows with every token in the context, for every request in flight.
3. **Overhead.** The runtime, temporary buffers for each layer's calculations, and the operating system's share.

```mermaid
flowchart LR
    P["Parameters"] --> W["Weights = params x bytes"]
    B["Bits per weight"] --> W
    L["Layers, KV heads, head size"] --> K["KV cache"]
    T["Tokens in context"] --> K
    W --> M["Total memory"]
    K --> M
    O["Runtime overhead"] --> M
    M --> F{"Fits in GPU or RAM?"}
```

Notice that you control two dials: bits per weight shrinks the weights, and context length shrinks the KV cache. If the total does not fit in fast memory, the runtime either refuses to load, splits the model between GPU and CPU (slow), or the operating system swaps to disk (very slow).

Speed follows the same picture. To produce one token, the model reads every weight once. So, roughly:

```text
max tokens per second ≈ memory bandwidth / bytes of weights
```

A smaller file is not only easier to fit. It is faster to read.

## The weights: bytes per parameter

Each parameter is a number. How many bytes it takes depends on the format:

| Format | Bits per weight | 7B weights | 70B weights |
|---|---|---|---|
| FP32 (training) | 32 | 28.0 GB | 280.0 GB |
| FP16 or BF16 | 16 | 14.0 GB | 140.0 GB |
| 8-bit quantized | about 8.5 | 7.4 GB | 74.4 GB |
| 4-bit quantized | about 4.5 | 3.9 GB | 39.4 GB |
| 3-bit quantized | about 3.5 | 3.1 GB | 30.6 GB |

The formula is params × bits / 8. For a 7B model at 16 bits: 7 × 10⁹ × 16 / 8 = 14 × 10⁹ bytes = 14 GB. In this lesson, 1 GB means 10⁹ bytes. Hardware is often sold in GiB (2³⁰ bytes, about 7% larger), which does not change any decision here.

### How quantization works

**Quantization** stores each weight with fewer bits by mapping it onto a small set of levels. With 4 bits there are only 16 levels. To keep accuracy, weights are split into small **blocks**, for example 32 weights each, and every block stores its own scale factor. Each weight is then saved as a 4-bit integer, and the runtime multiplies it by the block's scale when it uses it.

The scale is why "4-bit" files are a little larger than 4 bits per weight. A block of 32 weights at 4 bits plus one 16-bit scale costs (32 × 4 + 16) / 32 = **4.5 bits per weight**. Formats that add more metadata or keep sensitive layers at higher precision land around 4.5 to 5 bits per weight. The same logic makes "8-bit" about 8.5.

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

Notice the shrinking returns. Going from 16 to 8.5 bits saves 6.6 GB. Going from 4.5 to 3.5 bits saves only 0.8 GB, and that is where quality usually starts to drop.

### What you lose

Quantization is lossy. As a general pattern, 8-bit weights are very close to the original, around 4 to 5 bits is a common sweet spot with a small loss, and below about 3 bits the loss usually becomes easy to notice. Research such as LLM.int8() (Dettmers et al., 2022) showed why naive 8-bit rounding can fail: a few weights and activations are outliers, and good methods treat them specially. The exact loss depends on the model, the method and your task, so run your eval set from lesson 26 on the quantized file, not only on the original.

### File formats

Quantized models are shared as files that store the weights, the quantization scheme and the tokenizer together. **GGUF** is one example: the single-file format used by llama.cpp and runtimes built on it. A GGUF file name usually includes a short code for its quantization type, so one model may be published as several files of different sizes. Other runtimes use other formats, but the trade is the same: fewer bits, smaller file, some quality loss.

## The KV cache and grouped-query attention

Lesson 3 described how a model generates one token at a time. At every step, attention compares the new token with every earlier token. To avoid recomputing the earlier tokens, the runtime stores two vectors for each token at each layer: a **key** and a **value**. This store is the **KV cache**.

The size per token is:

```text
KV bytes per token = 2 × layers × kv_heads × head_dim × bytes per value
```

The 2 is one key plus one value. Multiply by the number of tokens in the context, and by the number of requests running at once.

### Grouped-query attention

Attention is split into **heads**, each with its own query, key and value. In classic multi-head attention, every query head has its own key and value head, so the KV cache stores one key and one value per query head.

**Grouped-query attention** (GQA, Ainslie et al., 2023) lets a group of query heads share one key head and one value head. A model with 32 query heads and 8 KV heads has groups of 4. It still computes 32 different attention patterns, but stores only 8 sets of keys and values. **Multi-query attention** (Shazeer, 2019) is the extreme case: one shared KV head.

```mermaid
flowchart TD
    Q1["Query heads 1 to 4"] --> KV1["KV head 1"]
    Q2["Query heads 5 to 8"] --> KV2["KV head 2"]
    Q3["Query heads 9 to 12"] --> KV3["KV head 3"]
    Q4["...more groups"] --> KV4["...one KV head each"]
    KV1 --> C["KV cache: 8 heads, not 32"]
    KV2 --> C
    KV3 --> C
    KV4 --> C
```

Notice that the cache shrinks by the group size, here 4×, with no change to the number of query heads. That is why the `kv_heads` term in the formula is not the same as the number of attention heads, and why you should read it from the model's config file.

### Worked KV numbers

Take two illustrative shapes, similar to common open-weight models of these sizes, with 16-bit (2-byte) keys and values:

- **7B:** 32 layers, 32 query heads, 8 KV heads, head size 128.
  Per token: 2 × 32 × 8 × 128 × 2 = 131,072 bytes, about **0.13 MB**.
  Without GQA (32 KV heads) it would be 524,288 bytes, about 0.52 MB.
- **70B:** 80 layers, 64 query heads, 8 KV heads, head size 128.
  Per token: 2 × 80 × 8 × 128 × 2 = 327,680 bytes, about **0.33 MB**.
  Without GQA (64 KV heads) it would be 2,621,440 bytes, about 2.6 MB.

| Context length | 7B, GQA | 7B, no GQA | 70B, GQA | 70B, no GQA |
|---|---|---|---|---|
| 4,096 tokens | 0.54 GB | 2.15 GB | 1.34 GB | 10.7 GB |
| 8,192 tokens | 1.07 GB | 4.29 GB | 2.68 GB | 21.5 GB |
| 32,768 tokens | 4.29 GB | 17.2 GB | 10.7 GB | 85.9 GB |

Notice the last row. At a 32k context, a 7B model's KV cache is larger than its 4-bit weights. Long context is not free, even on a small model. Some runtimes can also quantize the KV cache to 8 bits, which halves these numbers at a small quality cost.

## Local runtimes

A **local runtime** loads a model file, manages memory and runs generation on your CPU, GPU or both. Two common examples:

- **llama.cpp** is a C and C++ inference engine that runs GGUF files on CPUs and many GPUs. It can **offload** a chosen number of layers to the GPU and run the rest on the CPU, which lets a model that is slightly too big still run, more slowly. It also ships a small HTTP server.
- **Ollama** wraps a local engine with a model library, a command line (`ollama pull`, `ollama run`) and a local HTTP API, by default on port 11434.

Both expose an HTTP API on your machine, so your app talks to a local model the same way it talks to a hosted one.

```mermaid
sequenceDiagram
    participant App
    participant RT as Local runtime
    participant HW as GPU or CPU
    App->>RT: POST chat request
    RT->>HW: load weights once, if not loaded
    RT->>HW: prefill prompt, fill KV cache
    loop each output token
        RT->>HW: read all weights, append to KV cache
    end
    RT-->>App: response text
```

Notice the loop: every output token reads all the weights again. That is why bandwidth sets the speed.

Here is a minimal call to a local Ollama server using only the standard library. Replace the model tag with one you have pulled.

```python
import json
import urllib.request

MODEL = "your-model-tag"   # a model you pulled with `ollama pull`
URL = "http://localhost:11434/api/chat"


def chat(prompt: str) -> str:
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read())["message"]["content"]


if __name__ == "__main__":
    print(chat("In one sentence, what is a KV cache?"))
```

Both runtimes also offer an endpoint compatible with the common chat completions request shape, so many client libraries work against them by changing the base URL. Check each runtime's docs for the current paths and options.

### How fast will it be?

During generation, each token needs one pass over all the weights. If the weights are 3.9 GB and your memory delivers 100 GB/s, the ceiling is about 100 / 3.9 ≈ **25 tokens per second**. The same model at 16 bits (14 GB) has a ceiling of about 7 tokens per second. A GPU with 1,000 GB/s raises the 4-bit ceiling to about 250. These bandwidth figures are illustrative; check your hardware's specification. Real speeds land below the ceiling.

Reading the prompt (prefill) is different. All prompt tokens are processed together, so it is limited by compute, not bandwidth. On a CPU-only machine a long prompt can take many seconds before the first token appears. Lesson 28 covers prefill and decode in depth.

## Worked example

A team wants a code-review helper that must not send source code off the machine. They have two options:

- **Laptops:** 32 GB of unified memory, shared by CPU and GPU, with illustrative bandwidth of 100 GB/s.
- **One workstation:** a GPU with 48 GB of memory and illustrative bandwidth of 800 GB/s.

Their evals (lesson 26) show a 7B model is fine for short comments, but a 70B model is much better at reviewing whole files.

**Step 1: the 7B on a laptop, 16k context, 4.5-bit weights.**

- Weights: 7 × 10⁹ × 4.5 / 8 = 3.9 GB.
- KV cache: 0.13 MB × 16,384 = 2.1 GB.
- Overhead: assume 1 GB.
- Total: about **7.1 GB**. Fits easily next to an editor and a browser.
- Speed ceiling: 100 / 3.9 ≈ 25 tokens per second.

**Step 2: the 70B at 16 bits.** Weights alone are 140 GB. That needs at least two 80 GB GPUs. Out.

**Step 3: the 70B on the workstation, 4.5-bit weights, 8k context.**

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

Notice that the weights did not change across the columns. Only the context length and KV precision did, and they decided whether the model fits.

- 8k context: 39.4 + 2.7 + 1.0 = **43.1 GB**. Fits with about 5 GB to spare.
- 32k context: 39.4 + 10.7 + 1.0 = **51.1 GB**. Does not fit.
- 32k context with an 8-bit KV cache: 39.4 + 5.4 + 1.0 = **45.8 GB**. Fits, with little room.

**Step 4: speed.** 800 / 39.4 ≈ 20 tokens per second as a ceiling for one request. A 300-token review takes at least 15 seconds of generation. Acceptable for a background review, too slow for autocomplete.

**Step 5: concurrency.** The spare 5 GB at 8k context holds about 5 GB / 0.33 MB ≈ 15,000 more tokens of KV cache, so roughly two more 8k conversations at once. For a team of 40 developers making occasional requests, that might be enough. For a busy service it is not, and you need the serving techniques in lesson 28.

**Decision.** Run the 7B locally on laptops for inline comments, and the 70B at 4.5 bits with an 8k context on the workstation for whole-file reviews. Re-run the review eval on the 4.5-bit file before rollout, because quantization loss is task-specific.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Hosted API | Strongest models, no hardware | Data leaves your machine, per-token cost | Quality matters most and data rules allow it |
| Local, 16-bit | Full original quality | 2 bytes per parameter, slow on laptops | You have GPU memory to spare |
| Local, 8-bit | Near-original quality, half the memory | Still large for big models | Quality-sensitive tasks on mid-sized hardware |
| Local, 4 to 5 bit | About a quarter of 16-bit memory, faster decode | Small quality loss, task-dependent | The common default for laptops and single GPUs |
| Local, 3 bit or less | Fits bigger models in small memory | Quality loss becomes visible | Only after your evals say it is acceptable |
| Partial GPU offload | Runs a model slightly too big for the GPU | Much slower: CPU layers bound the speed | Experiments, not latency-sensitive use |

Failure modes to plan for:

- **Swapping.** If the total exceeds RAM, the operating system pages to disk and generation slows to a crawl. Check the total before loading.
- **Context overflow.** A runtime may default to a short context and silently drop the start of long prompts. Set the context length explicitly and test with long inputs.
- **Wrong chat template.** Open-weight models are trained with a specific chat format. A mismatched template gives odd or degraded output. Use the template shipped with the model file.
- **Quality drift between files.** Two quantized files of the same model can behave differently. Pin the exact file and record its checksum.

## Common mistakes

- **Counting only the weights:** the KV cache can exceed the weights at long context. Add weights, KV cache for your real context and concurrency, and overhead.
- **Using attention heads instead of KV heads in the formula:** with GQA this overestimates the cache by the group size, often 4× to 8×. Read `kv_heads` from the model config.
- **Assuming "4-bit" means 4 bits:** block scales add overhead, so plan for about 4.5 to 5 bits per weight.
- **Judging a quantized model by a few chats:** small losses show up on specific tasks, not in casual use. Run your eval set on the exact file you will deploy.
- **Expecting server throughput from a laptop runtime:** local runtimes are built for one user or a few. For many concurrent users, use a serving engine with batching.
- **Going local to save money on bursty traffic:** idle hardware still costs money. Local pays off for privacy, offline use, or steady load.

## In an interview

This comes up as "Can we run this on our own hardware?" or "How much GPU memory do we need for a 70B model?" Interviewers want arithmetic, not guesses.

A strong answer covers: weights as params × bytes per parameter at the chosen precision; KV cache as 2 × layers × KV heads × head size × bytes × tokens × concurrent requests; GQA and why it shrinks the cache; an overhead allowance; decode speed bounded by bandwidth divided by weight bytes; and the quality check after quantization.

Likely follow-ups:

- **"Why does quantization make decoding faster, not just smaller?"** Decode is memory-bandwidth bound: each token reads every weight. Fewer bytes per weight means fewer bytes to read per token.
- **"What does GQA change?"** Several query heads share one key and value head, so the KV cache shrinks by the group size while attention keeps the same number of query heads.
- **"Why not 2-bit everything?"** Quality falls off sharply at very low bit widths, and the memory saved per step gets smaller. Measure where your task breaks.

## Practice

1. A 13B model has 40 layers, 8 KV heads and head size 128. How much memory do the 4.5-bit weights and a 16k-token, 16-bit KV cache need together, before overhead?

> [!TIP]
> **Answer:** Weights: 13 × 10⁹ × 4.5 / 8 ≈ 7.3 GB. KV per token: 2 × 40 × 8 × 128 × 2 = 163,840 bytes. Times 16,384 tokens ≈ 2.7 GB. Total about 10.0 GB before overhead.

2. A 70B model with 80 layers, 64 query heads and 8 KV heads is served with a 4k context to 10 concurrent users. How much KV cache does that need with GQA, and how much would it need without it?

> [!TIP]
> **Answer:** With GQA, 1.34 GB per 4k context × 10 = 13.4 GB. Without GQA there are 64 KV heads, eight times as many, so 10.7 GB × 10 = 107 GB.

3. Your laptop's memory bandwidth is 120 GB/s (illustrative). Estimate the decode speed ceiling for a 7B model at 16 bits and at 4.5 bits.

> [!TIP]
> **Answer:** At 16 bits the weights are 14 GB, so about 120 / 14 ≈ 8.6 tokens per second. At 4.5 bits they are 3.9 GB, so about 31 tokens per second. Real speeds are lower than these ceilings.

## Recap

- Memory = weights + KV cache + overhead. Check the total before you load anything.
- Weights = params × bits per weight / 8. A 7B model is 14 GB at 16 bits and about 3.9 GB at 4.5 bits.
- Quantized "4-bit" files cost about 4.5 to 5 bits per weight because of block scales.
- KV bytes per token = 2 × layers × KV heads × head size × bytes. Multiply by tokens and by concurrent requests.
- Grouped-query attention shares KV heads across query heads and shrinks the cache by the group size.
- Decode speed ≈ memory bandwidth / weight bytes, so quantization makes generation faster too.
- Run your eval set on the exact quantized file, and go local for privacy, offline use or steady load.

## Further reading

- [llama.cpp](https://github.com/ggml-org/llama.cpp): the inference engine and the GGUF format, with docs on quantization types, GPU offload and its HTTP server.
- [Ollama documentation](https://github.com/ollama/ollama/tree/main/docs): installing, pulling models and the local HTTP API.
- [GQA (Ainslie et al.)](https://arxiv.org/abs/2305.13245): grouped-query attention and how existing models can be converted to it.
- [Fast Transformer Decoding: One Write-Head is All You Need (Shazeer)](https://arxiv.org/abs/1911.02150): multi-query attention and why decoding is limited by memory bandwidth.
- [LLM.int8() (Dettmers et al.)](https://arxiv.org/abs/2208.07339): why outliers make naive 8-bit quantization fail, and how to handle them.
