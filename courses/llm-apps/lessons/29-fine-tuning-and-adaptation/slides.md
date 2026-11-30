---
title: "Fine-tuning and adaptation"
subtitle: "Module 6: Models, serving and shipping"
---

<!-- layout: title -->
# Fine-tuning and adaptation
The most expensive lever. Know when to pull it.

???
In this lesson we decide between prompting, retrieval and fine-tuning. Then we see how LoRA and QLoRA make fine-tuning cheap, and where distillation and preference tuning fit.

---

<!-- layout: compare -->
# Two requests for fine-tuning
## Policy assistant
- 3,000 pages, changing weekly
- Answers must cite the page
- Needs **retrieval**, not training
## Email classifier
- 5M emails a month, 40 stable categories
- 3,000-token prompt, **$57,000 a month**
- A good **fine-tuning** candidate

???
Both teams asked for fine-tuning. The first needs fresh, citable facts, which is what retrieval is for. The second has a stable, narrow, high-volume task with lots of examples, which is where fine-tuning pays off. Prices here are hypothetical.

---

<!-- layout: diagram -->
# Three levers
```mermaid
flowchart LR
    P["Prompt: what you ask"] --> M["Model call"]
    R["Retrieval: what it sees"] --> M
    F["Fine-tune: what it is"] --> M
    M --> E["Eval set judges all three"]
```
Retrieval supplies facts; fine-tuning shapes behaviour.

???
Prompting changes the request. Retrieval changes the context the model sees. Fine-tuning changes the weights. Facts that change or need citing belong in retrieval. Formats, styles and narrow tasks can belong in the weights. Your eval set measures every option.

---

<!-- layout: bullets -->
# Try the levers in order
- **Prompt first:** minutes to change, no data
- **Retrieval next:** fresh, citable knowledge
- **Fine-tune last:** stable task, many good examples
- Missing skill entirely? Try a **stronger base model**

???
Each step is slower to change and costlier to run. Fine-tuning needs two things: a task that will not change next month, and thousands of high-quality examples. Small fine-tunes rarely create abilities the base model lacks.

---

<!-- layout: numbers -->
# Full fine-tuning is heavy
- **16 bytes** per parameter with mixed-precision Adam
- **112 GB** for a 7B model, before activations
- **1 full copy** of the model per fine-tune

???
Two bytes for the weight, two for the gradient, and twelve for the thirty-two bit master copy and two optimiser statistics. That is more than one large GPU holds for a seven billion parameter model, and every run produces a whole new model to store and serve.

---

<!-- layout: section -->
# LoRA
Freeze the model, train a thin add-on.

???
LoRA keeps the original weights frozen and learns a small low-rank correction beside them. It is cheap to train and cheap to store, which makes it a sensible starting point for most fine-tunes.

---

<!-- layout: diagram -->
# How LoRA adapts a weight
```mermaid
flowchart LR
    X["Input x"] --> W["Frozen W"]
    X --> A["A: r x k"]
    A --> B["B: d x r"]
    W --> S["Sum"]
    B --> S
```
Output = W x + (alpha / r) × B A x. B starts at zero.

???
The input takes two paths. The frozen path is the original model. The thin path through A and B is the only thing that trains. Because B starts at zero, training begins from exactly the original model's behaviour.

---

<!-- layout: code -->
# The arithmetic
```python
def lora_params(d_out: int, d_in: int, rank: int) -> int:
    return rank * (d_out + d_in)

lora_params(4096, 4096, 8)   # 65,536: 0.39% of 16.8M

# two adapted 4096 x 4096 matrices x 32 layers
# r=8:  4.2M trainable,  8.4 MB at 16 bits
# r=64: 33.6M trainable, 67.1 MB at 16 bits
```

???
A rank eight adapter on a four thousand by four thousand matrix has sixty-five thousand parameters, under half a percent of the matrix. Across a seven billion parameter model, that is about four million trainable parameters and an eight megabyte file.

---

<!-- layout: bullets -->
# What LoRA buys you
- **About 10,000× fewer** trainable parameters (paper, 175B model)
- **About 3× less** GPU memory than full fine-tuning
- **Megabyte adapters:** one base, many tasks
- **Merge** B × A into W: no extra latency

???
The LoRA paper reports these savings against full fine-tuning with Adam. Adapters are small enough to keep one per task or customer. After training you can merge the adapter into the base weights, so the served model has the same speed as the original.

---

<!-- layout: anim -->
# Training memory for a 7B model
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
Activations add more in every case.

???
Most of full fine-tuning's memory is optimiser state for weights you never needed to change. LoRA removes that, leaving the frozen base. QLoRA stores that base in four bits with the NF4 data type, so even large models train on one GPU. The QLoRA paper fine-tuned a sixty-five billion parameter model on one forty-eight gigabyte GPU.

---

<!-- layout: section -->
# Distillation and preferences
Copy a big model; learn from better and worse.

???
Two more adaptation ideas, in general terms. Distillation makes a small model act like a large one. Preference tuning teaches a model which of two answers is better.

---

<!-- layout: diagram -->
# Distillation for an app
```mermaid
flowchart LR
    I["Real inputs"] --> T["Teacher model"]
    T --> C["Filter with evals"]
    C --> H["Review a sample"]
    H --> S["Train small student"]
    S --> E["Eval vs teacher"]
```
Check the teacher's terms allow training on its outputs.

???
Run the large model on thousands of real inputs, drop outputs that fail your checks, review a sample by hand, and fine-tune a small model on what remains. The student learns the teacher's mistakes too, so the filtering matters.

---

<!-- layout: compare -->
# Preference tuning
## RLHF
- Train a reward model on preference pairs
- Optimise the model against that reward
- More moving parts
## DPO
- Train directly on preference pairs
- No separate reward model
- Simpler to run

???
Supervised fine-tuning shows one good answer. Preference tuning shows a better and a worse answer for the same input. It helps when you can judge quality but cannot write it down, like tone. Cleaned thumbs-up and thumbs-down data can be the raw material.

---

<!-- layout: anim -->
# The email classifier, after LoRA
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
Hypothetical prices; illustrative pass rates and latency.

???
The baseline costs fifty-seven thousand dollars a month at ninety-three percent. The small model with the same long prompt is cheaper but fails at eighty-one percent. After distilling twenty thousand reviewed examples into a LoRA adapter, the small model passes ninety-two and a half percent with a much shorter input, for about seven hundred and forty dollars a month.

---

<!-- layout: bullets -->
# Failure modes
- **Forgetting:** run a general eval before and after
- **Leakage:** deduplicate before splitting train and eval
- **Stale facts:** keep changing knowledge in retrieval
- **Overfitting:** watch held-out scores, stop early
- **Base retirement:** keep data and scripts to retrain

???
Training hard on one task can hurt others. Eval cases that leak into training make scores meaningless. Facts in weights go stale silently. Small datasets with high rank get memorised. And if the base model is retired, the adapter goes with it, so keep everything needed to retrain.

---

<!-- layout: quiz -->
# The help centre changes daily and answers must cite pages. Best lever?
- Full fine-tuning on the help centre each night
- LoRA adapter trained weekly
- Retrieval over the current help centre (correct)
- A longer system prompt with every article pasted in

???
Facts that change and must be cited belong in retrieval. Training bakes in a snapshot that goes stale and cannot point to a source. Pasting every article into the prompt does not scale past a small help centre.

---

<!-- layout: recap -->
# Recap
- Prompt, then retrieve, then fine-tune; eval each
- Retrieval for facts, fine-tuning for behaviour
- LoRA trains thin matrices beside frozen weights
- QLoRA puts the frozen base in 4 bits
- Distil big into small for high-volume tasks
- Budget review, held-out evals and retraining

???
Fine-tuning is powerful and costly to maintain. Use it for stable, narrow behaviour with good data, prefer LoRA or QLoRA, and keep facts in retrieval. Measure against the prompted baseline, and plan for the day you retrain.
