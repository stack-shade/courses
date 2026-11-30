---
title: "Fine-tuning and adaptation"
slug: "29-fine-tuning-and-adaptation"
number: 29
module: "models-and-shipping"
summary: "When to reach for prompting, retrieval or fine-tuning, how LoRA and QLoRA adapt a model cheaply, and how distillation and preference tuning fit in."
objectives:
  - "Choose between prompting, RAG and fine-tuning"
  - "Explain how LoRA adapts a model cheaply"
  - "Plan the data and evals a fine-tune needs"
prerequisites: ["10-eval-driven-iteration", "15-building-and-evaluating-rag", "27-running-models-locally"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "LoRA: Low-Rank Adaptation of Large Language Models (Hu et al., 2021)"
    url: "https://arxiv.org/abs/2106.09685"
  - title: "QLoRA: Efficient Finetuning of Quantized LLMs (Dettmers et al., 2023)"
    url: "https://arxiv.org/abs/2305.14314"
  - title: "Distilling the Knowledge in a Neural Network (Hinton, Vinyals and Dean, 2015)"
    url: "https://arxiv.org/abs/1503.02531"
  - title: "Training language models to follow instructions with human feedback (Ouyang et al., 2022)"
    url: "https://arxiv.org/abs/2203.02155"
  - title: "Direct Preference Optimization (Rafailov et al., 2023)"
    url: "https://arxiv.org/abs/2305.18290"
  - title: "ZeRO: Memory Optimizations Toward Training Trillion Parameter Models (Rajbhandari et al., 2019)"
    url: "https://arxiv.org/abs/1910.02054"
---

## Why this matters

Two teams in the same company ask for fine-tuning in the same week.

The first team runs an internal policy assistant. They want the model to "know" their 3,000 policy pages, which change every week. Fine-tuning would bake last week's policies into the weights, and every change would need a new training run. Worse, the model would answer from memory with no way to cite the page. This team needs retrieval (lesson 15), not fine-tuning.

The second team classifies 5 million support emails a month into 40 categories and extracts 6 fields. Their prompt has grown to 3,000 tokens: instructions plus 20 worked examples. At hypothetical prices of $3 per million input tokens and $15 per million output tokens, that is about **$57,000 a month**, with a p95 latency of 1.8 seconds. The task is stable, the format is strict, and they have thousands of labelled examples. This team is a good candidate for fine-tuning a small model to do the one job well.

Fine-tuning is the most expensive lever to pull and the hardest to undo. This lesson shows when it is the right one, how LoRA and QLoRA make it affordable, and what data and evals you need before you start.

## Mental model

You have three levers, and they change different things.

- **Prompting** changes *what you ask*. Instructions, examples and output format, sent with every request.
- **Retrieval (RAG)** changes *what the model sees*. Relevant facts fetched at request time and placed in the prompt.
- **Fine-tuning** changes *the model itself*. Its weights are updated so that a behaviour, style or format becomes its default.

```mermaid
flowchart LR
    P["Prompting: what you ask"] --> M["Model call"]
    R["Retrieval: what it sees"] --> M
    F["Fine-tuning: what it is"] --> M
    M --> O["Output"]
    O --> E["Your eval set judges every lever"]
```

A useful rule of thumb: **retrieval supplies facts, fine-tuning shapes behaviour**. Fine-tuning is poor at adding facts that change, and it cannot cite where an answer came from. It is good at making a model reliably follow a format, a tone, a narrow task, or a pattern that is hard to describe in words but easy to show with thousands of examples.

Notice that the eval set sits under all three levers. You cannot tell whether fine-tuning helped unless you measured the prompted baseline first.

## Prompting, RAG or fine-tuning?

Try the levers in order of cost: prompting first, retrieval next, fine-tuning last. Each step is slower to change and more expensive to run.

| Need | Best lever | Why |
|---|---|---|
| Follow new instructions or a new format | Prompting | Change takes minutes, no data needed |
| Answer from facts that change or must be cited | RAG | Update the index, not the model; sources travel with the answer |
| Private knowledge too large for the prompt | RAG | Retrieve the few chunks that matter |
| Strict format or style the prompt cannot hold | Fine-tuning | Behaviour becomes the default, fewer tokens per call |
| Same narrow task at very high volume | Fine-tune a small model | Cheaper and faster per call than prompting a large one |
| Teach a skill the base model lacks entirely | Usually a stronger base model | Small fine-tunes rarely create new abilities |

```mermaid
flowchart TD
    S["Quality gap on your eval"] --> Q1{"Missing facts or freshness?"}
    Q1 -->|yes| RAG["Add or fix retrieval"]
    Q1 -->|no| Q2{"Better prompt closes the gap?"}
    Q2 -->|yes| PR["Ship the prompt"]
    Q2 -->|no| Q3{"Stable task, many good examples?"}
    Q3 -->|no| BM["Try a stronger model"]
    Q3 -->|yes| FT["Fine-tune, then re-run evals"]
```

Notice that fine-tuning sits at the end of the path and needs two conditions: the task is stable, and you have many high-quality examples. Without both, you will spend weeks producing a model that is out of date or worse than the prompt.

The levers also combine. A common production pattern is a fine-tuned model that has learned the output format and tone, fed by retrieval that supplies the current facts.

## What fine-tuning costs

**Supervised fine-tuning** (SFT) continues training on input and output pairs: "given this email, produce this JSON". The training loop runs the model on each input, measures how far its output is from the target, and nudges the weights to close the gap.

Updating every weight, called **full fine-tuning**, is expensive in memory. With the common mixed-precision Adam setup described in the ZeRO paper (Rajbhandari et al., 2019), each parameter needs about 16 bytes: 2 for the 16-bit weight, 2 for its gradient, and 12 for the 32-bit master copy and two optimiser statistics. For a 7B model that is 7 × 10⁹ × 16 = **112 GB** before activations, more than one large GPU holds. Each full fine-tune also produces a full new copy of the model to store and serve.

## LoRA: train a small add-on, not the whole model

**LoRA** (Low-Rank Adaptation, Hu et al., 2021) freezes the original weights and learns a small correction next to them.

Take one weight matrix W of size d × k, for example 4,096 × 4,096. Full fine-tuning would learn a change ΔW of the same size: 16.8 million numbers. LoRA bets that the useful change has a simple structure, and writes it as the product of two thin matrices:

```text
ΔW = B × A        B is d × r,  A is r × k,  r is small (for example 8)
output = W x + (alpha / r) × B (A x)
```

With r = 8, A and B together hold 8 × (4,096 + 4,096) = 65,536 numbers, about 0.39% of the full matrix. The number r is the **rank**: it limits how complex the change can be. The scale factor alpha / r controls how strongly the adapter affects the output.

```mermaid
flowchart LR
    X["Input x"] --> W["Frozen W, d x k"]
    X --> A["A: r x k, trained"]
    A --> B["B: d x r, trained"]
    W --> S["Sum"]
    B --> S
    S --> Y["Output"]
```

Notice that the input takes two paths. The frozen path is the original model. The thin path through A and B is the only part that learns. B starts at zero, so at the first step the adapted model behaves exactly like the original.

What this buys you:

- **Far fewer trainable parameters.** The optimiser only stores state for A and B. The LoRA paper reports, for a 175B model, about 10,000 times fewer trainable parameters and about 3 times less GPU memory than full fine-tuning with Adam.
- **Small files.** An adapter is megabytes, not gigabytes. You can keep one base model and many adapters, one per task or customer, and some serving engines can switch adapters per request.
- **No extra latency if you merge.** After training you can add B × A into W once. The merged model has the same shape and speed as the original.

The arithmetic for a 7B-class model, with adapters on two 4,096 × 4,096 attention projections in each of 32 layers:

```python
def lora_params(d_out: int, d_in: int, rank: int) -> int:
    """Trainable parameters for one LoRA pair: B is d_out x r, A is r x d_in."""
    return rank * (d_out + d_in)


hidden = 4096
layers = 32
full_matrix = hidden * hidden
for rank in (8, 16, 64):
    one = lora_params(hidden, hidden, rank)
    # adapters on two 4096 x 4096 attention projections in every layer
    total = one * 2 * layers
    print(f"r={rank:>2}: {one:>9,} per matrix ({one / full_matrix:.2%}), "
          f"{total:>11,} total, {total * 2 / 1e6:5.1f} MB at 16 bits")
print(f"full fine-tune of a 7B model with Adam: {7e9 * 16 / 1e9:.0f} GB before activations")
```

```text
r= 8:    65,536 per matrix (0.39%),   4,194,304 total,   8.4 MB at 16 bits
r=16:   131,072 per matrix (0.78%),   8,388,608 total,  16.8 MB at 16 bits
r=64:   524,288 per matrix (3.12%),  33,554,432 total,  67.1 MB at 16 bits
full fine-tune of a 7B model with Adam: 112 GB before activations
```

Four million trainable parameters instead of seven billion. Higher ranks can fit more complex changes, at more memory and more risk of overfitting a small dataset. Which matrices to adapt, and which rank, are choices to test against your eval set.

## QLoRA: LoRA on a 4-bit base

LoRA still keeps the frozen base in 16 bits: 14 GB for a 7B model. **QLoRA** (Dettmers et al., 2023) stores the frozen base in 4 bits instead, using a 4-bit data type designed for normally distributed weights (NF4), and trains 16-bit LoRA adapters on top. During each step the 4-bit weights are expanded to 16 bits for the calculation, and gradients flow through them into the adapters. Two more tricks save memory: the quantization scales are themselves quantized ("double quantization"), and optimiser state can spill to CPU memory during spikes ("paged optimisers").

The paper reports fine-tuning a 65B model on a single 48 GB GPU while matching 16-bit fine-tuning performance on the benchmarks it tested.

```anim
{
  "type": "bars",
  "title": "Training memory for a 7B model, before activations",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Full fine-tune", "value": 112 }], "caption": "Full fine-tuning with Adam: about 16 bytes per parameter, 112 GB." },
    { "bars": [{ "label": "Full fine-tune", "value": 112 }, { "label": "LoRA, 16-bit", "value": 14.1 }], "highlight": ["LoRA, 16-bit"], "caption": "LoRA: a frozen 14 GB base plus about 0.07 GB of adapter state." },
    { "bars": [{ "label": "Full fine-tune", "value": 112 }, { "label": "LoRA, 16-bit", "value": 14.1 }, { "label": "QLoRA, 4-bit", "value": 4 }], "highlight": ["QLoRA, 4-bit"], "caption": "QLoRA: a 4-bit base of about 4 GB fits a laptop-class GPU." }
  ]
}
```

Notice the size of the first drop. Most of full fine-tuning's memory is optimiser state for weights you do not need to change. LoRA removes that. QLoRA then shrinks the frozen base itself. Activations add more memory in every case, growing with batch size and sequence length.

The trade: QLoRA steps are slower than LoRA steps, because the weights are expanded on the fly, and the 4-bit base adds a little noise. For most teams the ability to train on one modest GPU outweighs both.

## Distillation and preference tuning

Two more adaptation ideas come up often. Here they are in general terms.

### Distillation

**Distillation** trains a small "student" model to copy a large "teacher" model. The classic version (Hinton et al., 2015) trains the student on the teacher's full probability distribution over outputs. In LLM apps, the common version is simpler: run the teacher on thousands of real inputs, filter its outputs with your eval checks, and fine-tune the student on the surviving pairs.

```mermaid
flowchart LR
    I["Real inputs"] --> T["Teacher: large model"]
    T --> C["Filter with eval checks"]
    C --> H["Human review of a sample"]
    H --> D["Training pairs"]
    D --> S["Student: small model + LoRA"]
    S --> E["Eval against teacher"]
```

Notice the filter and review steps. The student learns the teacher's mistakes as faithfully as its successes. Before you distil, check that the teacher's terms of use allow its outputs to train another model.

### Preference tuning

SFT shows the model one good answer per input. **Preference tuning** shows it pairs: for the same input, a preferred answer and a worse one. The model learns to make the preferred kind more likely.

- **RLHF** (reinforcement learning from human feedback, as in Ouyang et al., 2022) first trains a reward model on the preference pairs, then optimises the language model against that reward.
- **DPO** (direct preference optimisation, Rafailov et al., 2023) skips the separate reward model and trains directly on the pairs with a simple classification-style loss.

For app builders, preference tuning is mostly useful when "better" is easy to judge but hard to write down, such as tone or helpfulness. The thumbs-up and thumbs-down data from lesson 25 is the raw material, after cleaning.

## Worked example

Back to the email classifier. Today: a large model, a 3,000-token prompt plus a 400-token email, 80 output tokens, 5 million emails a month. Prices are hypothetical.

**Step 1: baseline.** Per email: 3,400 × $3 / 1M + 80 × $15 / 1M = $0.0102 + $0.0012 = $0.0114. Times 5 million: **$57,000 a month**. On the 500-case eval set, the large model scores 93%.

**Step 2: check the cheaper levers.** The team tries a small model with the same prompt: 81% on the eval. They try trimming the few-shot examples to cut tokens: the large model drops to 89%. Prompting alone cannot get a cheap model to the target of 92%.

**Step 3: decide whether fine-tuning fits.** The 40 categories have been stable for a year. The team has 20,000 historical emails. The task is narrow and the format is strict. All conditions hold.

**Step 4: build the data (distillation).**

- Run the large model over the 20,000 emails: 20,000 × $0.0114 = **$228**.
- Drop outputs that fail schema validation or disagree with the existing human label: about 1,500 removed (illustrative).
- Have a person review 300 random survivors, fix the errors, and note any systematic problem.
- Split: 17,000 for training, 1,500 held out. Keep the original 500-case eval set separate and untouched.

**Step 5: train.** LoRA, rank 16, on a small open-weight model, with a short 100-token instruction instead of the 3,000-token prompt. A few hours on one GPU, at a hypothetical $2 per hour, costs tens of dollars.

**Step 6: evaluate.**

```anim
{
  "type": "table",
  "title": "Prompted large model versus fine-tuned small model",
  "columns": ["model", "eval pass", "p95 latency", "cost per month"],
  "frames": [
    { "rows": [["large, prompted", "93.0%", "1.8 s", "$57,000"]], "caption": "Baseline: a large model with a 3,000-token prompt." },
    { "rows": [["large, prompted", "93.0%", "1.8 s", "$57,000"], ["small, prompted", "81.0%", "0.5 s", "$3,640"]], "highlightRows": [1], "caption": "The small model with the same prompt is cheap but fails the 92% target." },
    { "rows": [["large, prompted", "93.0%", "1.8 s", "$57,000"], ["small, prompted", "81.0%", "0.5 s", "$3,640"], ["small, LoRA", "92.5%", "0.4 s", "$740"]], "highlightRows": [2], "caption": "After LoRA on distilled data, it passes 92.5% with a 500-token input." }
  ]
}
```

Notice that the fine-tuned model's lower cost comes from two places: a cheaper model, and an input almost seven times shorter, because the instructions and examples now live in the weights. The latency and pass rate figures are illustrative.

The cost for the fine-tuned small model, at hypothetical prices of $0.20 and $0.60 per million tokens: 500 × $0.20 / 1M + 80 × $0.60 / 1M = $0.000148 per email, or **$740 a month**. (The prompted small model uses 3,400 input tokens, so it costs $3,640.)

**Step 7: count the hidden costs.** The adapter needs retraining when categories change, an eval run on every new version, and someone who owns it. If categories changed monthly, the maintenance would eat much of the saving. Here they change yearly, so the team ships, with the large model kept as a fallback for low-confidence cases.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Prompting | Fastest to change, no data | Long prompts cost tokens on every call | Always first; most tasks stop here |
| RAG | Fresh, citable facts | Retrieval pipeline to build and evaluate | Knowledge changes or must be cited |
| Full fine-tuning | Maximum flexibility | About 16 bytes per parameter, full model copies | Rarely, for large and very different tasks |
| LoRA | Small adapters, cheap training, mergeable | Some tasks need higher rank or full tuning | Stable narrow task with good examples |
| QLoRA | Trains large models on one GPU | Slower steps, small quantization noise | Memory is the constraint |
| Distillation | Large-model quality at small-model cost | Copies teacher mistakes, licence terms | High-volume narrow task with a strong teacher |
| Preference tuning | Improves qualities that are hard to specify | Needs clean preference pairs, can over-optimise | You can judge better but cannot write it down |

Failure modes to plan for:

- **Catastrophic forgetting.** Training hard on one task can degrade others. Keep a small general eval and run it before and after.
- **Train and eval leakage.** If eval cases are also in the training data, scores look great and mean nothing. Deduplicate before you split.
- **Stale knowledge.** Facts learned in training go out of date silently. Keep changing facts in retrieval.
- **Overfitting small data.** With a few hundred examples and a high rank, the model memorises them. Watch the held-out loss and eval, and stop early.
- **Base model retirement.** If the base model is deprecated, your adapter goes with it. Keep the data and training script so you can retrain on a new base.

## Common mistakes

- **Fine-tuning to add knowledge:** facts in weights go stale and cannot be cited. Use retrieval for facts and fine-tuning for behaviour.
- **Fine-tuning before measuring the prompted baseline:** you cannot tell whether training helped. Build the eval set and record the prompt-only score first.
- **Training on unreviewed outputs:** the student copies the teacher's errors. Filter with automatic checks and review a sample by hand.
- **Evaluating on training data:** leaked cases inflate scores. Deduplicate and keep a held-out set you never train on.
- **Ignoring maintenance:** every base model change or category change means retraining. Budget the ongoing cost, not just the first run.
- **Reaching for full fine-tuning by default:** it needs about 16 bytes per parameter and full model copies. Start with LoRA or QLoRA.

## In an interview

This comes up as "Should we fine-tune a model on our docs?" or "How would you cut the cost of this high-volume task?"

A strong answer covers: start from the eval set and the prompted baseline; use retrieval for knowledge and fine-tuning for behaviour; fine-tune only a stable, narrow task with plenty of good examples; prefer LoRA or QLoRA and explain why they are cheap; consider distilling a large model into a small one for volume; and plan held-out evals, regression checks and retraining.

Likely follow-ups:

- **"How does LoRA reduce memory?"** It freezes the base and trains two thin matrices per adapted weight, so gradients and optimiser state exist only for a tiny fraction of parameters.
- **"Does LoRA slow down inference?"** Not if you merge B × A into the base weights after training. Unmerged adapters add a small amount of compute but let you swap adapters per request.
- **"How much data do you need?"** It depends on the task. Fewer, clean, representative examples beat many noisy ones. Measure with a held-out set as you add data.

## Practice

1. A weight matrix is 8,192 × 8,192. How many trainable parameters does a rank-16 LoRA adapter on it have, and what fraction of the full matrix is that?

> [!TIP]
> **Answer:** 16 × (8,192 + 8,192) = 262,144. The full matrix has 67,108,864 entries, so the adapter is about 0.39%.

2. A team wants its assistant to answer questions about a product catalogue that changes daily, and to always reply in the brand's tone. Which levers would you use for each need?

> [!TIP]
> **Answer:** Retrieval for the catalogue, because it changes daily and answers should cite the current item. Prompting for the tone first; if the tone still drifts on the eval set and you have many good examples, a LoRA fine-tune for tone, still fed by retrieval.

3. Roughly how much memory would full fine-tuning of a 13B model with mixed-precision Adam need before activations? How much would the frozen base take in QLoRA at about 4.5 bits per weight?

> [!TIP]
> **Answer:** 13 × 10⁹ × 16 bytes ≈ 208 GB. A 4.5-bit base is 13 × 10⁹ × 4.5 / 8 ≈ 7.3 GB, plus small adapter and optimiser state.

## Recap

- Prompting changes what you ask, retrieval changes what the model sees, fine-tuning changes the model.
- Use retrieval for facts that change or must be cited, and fine-tuning for stable behaviour, format and narrow tasks.
- Try prompting, then retrieval, then fine-tuning, and measure each against the same eval set.
- Full fine-tuning needs about 16 bytes per parameter; LoRA trains two thin matrices per weight instead.
- QLoRA keeps the frozen base in 4 bits so large models train on one GPU.
- Distillation copies a large model into a small one; preference tuning learns from better and worse pairs.
- Budget for data review, held-out evals, regression checks and retraining.

## Further reading

- [LoRA (Hu et al.)](https://arxiv.org/abs/2106.09685): the low-rank adapter method and its parameter and memory savings.
- [QLoRA (Dettmers et al.)](https://arxiv.org/abs/2305.14314): 4-bit NormalFloat, double quantization and paged optimisers for fine-tuning on one GPU.
- [Distilling the Knowledge in a Neural Network (Hinton et al.)](https://arxiv.org/abs/1503.02531): the original student and teacher idea.
- [Training language models to follow instructions with human feedback (Ouyang et al.)](https://arxiv.org/abs/2203.02155): supervised fine-tuning followed by RLHF.
- [Direct Preference Optimization (Rafailov et al.)](https://arxiv.org/abs/2305.18290): learning from preference pairs without a separate reward model.
- [ZeRO (Rajbhandari et al.)](https://arxiv.org/abs/1910.02054): where the 16 bytes per parameter of mixed-precision Adam training go.
