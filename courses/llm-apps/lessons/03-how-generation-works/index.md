---
title: "How generation works"
slug: "03-how-generation-works"
number: 3
module: "foundations"
summary: "Next-token prediction, logits, temperature, top-k and top-p, stop conditions, and why the same prompt can give different answers."
objectives:
  - "Explain next-token prediction and autoregressive decoding"
  - "Choose sampling settings for a task"
  - "Explain why identical prompts can give different answers"
prerequisites: ["01-what-an-llm-app-is", "02-tokens-and-context-windows"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Attention Is All You Need (Vaswani et al., 2017)"
    url: "https://arxiv.org/abs/1706.03762"
  - title: "The Curious Case of Neural Text Degeneration (Holtzman et al., 2019)"
    url: "https://arxiv.org/abs/1904.09751"
  - title: "Hierarchical Neural Story Generation (Fan et al., 2018)"
    url: "https://arxiv.org/abs/1805.04833"
  - title: "Hugging Face Transformers: text generation strategies"
    url: "https://huggingface.co/docs/transformers/generation_strategies"
  - title: "Language Models are Unsupervised Multitask Learners (Radford et al., 2019)"
    url: "https://cdn.openai.com/better-language-models/language_models_are_unsupervised_multitask_learners.pdf"
---

## Why this matters

One team uses the same model and the same default settings for three features.

- A **marketing tool** writes email subject lines. Users click "regenerate" and get a fresh idea each time. Everyone is happy.
- An **extraction job** reads 10,000 support emails a day and pulls out the order number. Most runs are correct, but a reviewer finds that on some days a few hundred records carry an order number that does not appear in the email at all. Running the same email again usually gives the right number.
- A **reply drafter** sometimes stops in the middle of a sentence.

These are not three different bugs. They come from one mechanism. The model writes one token at a time, each token is chosen by drawing from a probability distribution, and generation stops when one of a few conditions is met. Randomness that helps the subject lines hurts the extraction job. A token limit that keeps costs down cuts off the long replies.

Once you understand how a single token is chosen, you can pick settings on purpose instead of accepting defaults, and you can explain to your team why "it worked when I tried it" is not evidence.

## Mental model

Generation is a loop of **autocomplete with dice**. At each step the model reads every token so far and produces a score for every token in its vocabulary. A **sampler** turns those scores into probabilities and picks one token. That token is appended to the sequence, and the loop runs again with the longer sequence.

```mermaid
flowchart LR
    C["Tokens so far"] --> M[Model]
    M --> L["Score per vocab token"]
    L --> S["Sampler: temperature, top-p"]
    S --> T["Chosen token"]
    T --> X{"Stop?"}
    X -->|no| C
    X -->|yes| O[Return text]
```

Notice two things. First, the model itself does not pick words. It produces a distribution; your sampling settings decide how to draw from it. Second, each chosen token becomes part of the input for the next step. The model cannot go back and change a token it has already written, so an early unlucky choice shapes everything after it.

This one-token-at-a-time process is called **autoregressive decoding**: each output is fed back as input. The model is trained for exactly this task: given a long stretch of text, predict the next token. Chat models are additionally trained so that the most likely continuation of a conversation is a helpful reply, but the loop is the same.

## Next-token prediction and the decoding loop

### From scores to probabilities

For each step, the model outputs one number per vocabulary entry. These raw scores are called **logits**. A higher logit means the model rates that token as a more likely next token. Logits can be any real number, so the sampler converts them into probabilities that are positive and sum to 1, using the **softmax** function:

```text
p(token i) = exp(logit_i / T) / sum over all j of exp(logit_j / T)
```

`T` is the **temperature**, covered below. With `T = 1`, this is the plain softmax.

Take the prompt "My favourite fruit is" and suppose, for illustration, that the five most likely next tokens have these logits: apple 3.0, mango 2.6, banana 2.2, cherry 1.6, kiwi 0.6 (a real vocabulary has many thousands more, with tiny probabilities). Softmax at `T = 1` gives apple 40.7%, mango 27.3%, banana 18.3%, cherry 10.0% and kiwi 3.7%.

So "apple" is the single most likely answer, but it is chosen less than half the time. Run the prompt ten times and you should expect several different fruits.

### The loop, step by step

Here is the loop for a short completion. Each frame adds one token chosen by the sampler.

```anim
{
  "type": "array",
  "title": "Autoregressive decoding, one token per step",
  "frames": [
    { "values": ["The", "cat"], "pointers": { "next": 1 }, "caption": "The prompt is two tokens. The model scores every possible next token." },
    { "values": ["The", "cat", "sat"], "pointers": { "next": 2 }, "highlight": [2], "caption": "The sampler picks sat and appends it to the sequence." },
    { "values": ["The", "cat", "sat", "on"], "pointers": { "next": 3 }, "highlight": [3], "caption": "The model reads all three tokens and the sampler picks on." },
    { "values": ["The", "cat", "sat", "on", "the"], "pointers": { "next": 4 }, "highlight": [4], "caption": "Each step reads the whole sequence so far, including its own output." },
    { "values": ["The", "cat", "sat", "on", "the", "mat"], "pointers": { "next": 5 }, "highlight": [5], "caption": "The sampler picks mat." },
    { "values": ["The", "cat", "sat", "on", "the", "mat", "."], "pointers": { "next": 6 }, "highlight": [6], "caption": "A full stop is just another token." },
    { "values": ["The", "cat", "sat", "on", "the", "mat", ".", "<eos>"], "done": [2, 3, 4, 5, 6], "caption": "An end-of-sequence token is chosen, so generation stops after 6 new tokens." }
  ]
}
```

Notice that every step is a full model call over the sequence so far, and each new token depends on all earlier ones. That is why output length dominates latency (lesson 05), and why a wrong token early on, such as a wrong digit in an order number, is followed by fluent text that builds on the mistake.

### Prefill and decode

Serving systems split the work into two phases. In **prefill**, the model processes all prompt tokens at once, in parallel, to get ready for the first output token. In **decode**, it produces output tokens one at a time. Prefill is fast per token because it is parallel; decode is slower per token because each step waits for the previous one. Serving systems keep intermediate results from earlier tokens (the **KV cache**, covered in lesson 28) so that each decode step does not redo all the earlier work.

```mermaid
sequenceDiagram
    participant A as App
    participant S as Model server
    A->>S: prompt, 1,000 tokens
    S->>S: prefill all 1,000 in parallel
    S-->>A: output token 1
    S->>S: decode step 2
    S-->>A: output token 2
    S->>S: decode steps 3 to N
    S-->>A: final token and stop reason
```

Notice that the first output token waits for the whole prompt to be processed, and every later token waits for the one before it. Streaming (lesson 04) sends each token as soon as it exists.

### When generation stops

The loop ends when one of these happens, and APIs report which one as a **stop reason** (also called a finish reason):

| Condition | What happens | Typical stop reason |
|---|---|---|
| End-of-sequence token | The model chose its special "I am done" token | stop, end of turn |
| Stop sequence | The output contains a string you listed, such as `"\n\n"` or `"</answer>"` | stop, stop sequence |
| Maximum output tokens | The output reached the limit you set | length, max tokens |
| Tool call | The model asked your code to run a tool (lesson 16) | tool use, tool calls |

The exact strings differ by provider, so check the docs for yours. The important case is the token limit. When the stop reason says the limit was hit, the output is cut off, maybe in the middle of a sentence or a JSON object. Your code must check for this rather than treat the text as complete. That explains the reply drafter that stopped mid-sentence: its limit was 150 tokens and some replies needed 200.

## Sampling settings: temperature, top-k and top-p

The sampler has a few knobs. They change how the probability distribution is shaped and truncated before one token is drawn.

### Temperature

**Temperature** divides every logit by `T` before the softmax. A temperature below 1 stretches the gaps between logits, so likely tokens become more likely. A temperature above 1 shrinks the gaps, so the distribution flattens and unlikely tokens get chosen more often. As `T` approaches 0, nearly all probability goes to the top token; many APIs treat `T = 0` as **greedy decoding**, which always picks the most likely token.

Watch the fruit example change with temperature.

```anim
{
  "type": "bars",
  "title": "Next-token probabilities at different temperatures",
  "unit": "%",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "apple", "value": 40.7 }, { "label": "mango", "value": 27.3 }, { "label": "banana", "value": 18.3 }, { "label": "cherry", "value": 10.0 }, { "label": "kiwi", "value": 3.7 }], "caption": "At T = 1 the plain softmax gives apple 40.7 percent." },
    { "bars": [{ "label": "apple", "value": 58.1 }, { "label": "mango", "value": 26.1 }, { "label": "banana", "value": 11.7 }, { "label": "cherry", "value": 3.5 }, { "label": "kiwi", "value": 0.5 }], "highlight": ["apple"], "caption": "At T = 0.5 gaps double, so apple rises to 58.1 percent." },
    { "bars": [{ "label": "apple", "value": 80.2 }, { "label": "mango", "value": 16.2 }, { "label": "banana", "value": 3.3 }, { "label": "cherry", "value": 0.3 }, { "label": "kiwi", "value": 0.0 }], "highlight": ["apple"], "caption": "At T = 0.25 apple takes 80.2 percent; kiwi is effectively gone." },
    { "bars": [{ "label": "apple", "value": 100 }, { "label": "mango", "value": 0 }, { "label": "banana", "value": 0 }, { "label": "cherry", "value": 0 }, { "label": "kiwi", "value": 0 }], "highlight": ["apple"], "caption": "At T = 0, greedy decoding always picks apple." },
    { "bars": [{ "label": "apple", "value": 30.4 }, { "label": "mango", "value": 24.9 }, { "label": "banana", "value": 20.4 }, { "label": "cherry", "value": 15.1 }, { "label": "kiwi", "value": 9.2 }], "highlight": ["kiwi"], "caption": "At T = 2 the distribution flattens and kiwi rises to 9.2 percent." },
    { "bars": [{ "label": "apple", "value": 42.3 }, { "label": "mango", "value": 28.3 }, { "label": "banana", "value": 19.0 }, { "label": "cherry", "value": 10.4 }, { "label": "kiwi", "value": 0 }], "highlight": ["kiwi"], "caption": "Top-p 0.9 at T = 1 drops kiwi and rescales the other four." }
  ]
}
```

Notice that temperature never changes the order of the tokens. Apple stays first at every temperature. It only changes how often the lower-ranked tokens win.

### Top-k and top-p

Even at moderate temperature, a vocabulary of many thousands of tokens has a long tail of individually unlikely but collectively significant tokens. Drawing from that tail now and then produces the odd word or the sudden change of topic. Two common filters cut the tail before sampling:

- **Top-k** keeps only the `k` most likely tokens and rescales them to sum to 1. Fan and colleagues (2018) used it for story generation. With `k = 2` in the fruit example, only apple (59.9%) and mango (40.1%) remain.
- **Top-p**, also called **nucleus sampling**, keeps the smallest set of top tokens whose probabilities add up to at least `p`. Holtzman and colleagues (2019) proposed it because a fixed `k` is too small when the model is unsure and too large when it is confident. In the example, the cumulative sums are 40.7%, 68.0%, 86.3% and 96.3%, so with `p = 0.9` the first four tokens stay and kiwi goes.

Holtzman and colleagues also showed why always picking the most likely token is not ideal for open-ended text: greedy and beam search tend to produce bland, repetitive text. Sampling with a truncated tail gave text closer to what people write.

Here is the whole sampler in plain Python. It is a teaching version; real servers do this on the GPU over the full vocabulary.

```python
import math
import random

def softmax(logits: list[float], temperature: float = 1.0) -> list[float]:
    """Turn logits into probabilities; lower temperature sharpens the distribution."""
    if temperature <= 0:                       # treat 0 as greedy: all mass on the max
        best = max(range(len(logits)), key=logits.__getitem__)
        return [1.0 if i == best else 0.0 for i in range(len(logits))]
    scaled = [x / temperature for x in logits]
    m = max(scaled)                            # subtract max for numerical stability
    exps = [math.exp(x - m) for x in scaled]
    total = sum(exps)
    return [e / total for e in exps]

def top_p_filter(probs: list[float], p: float) -> list[float]:
    """Keep the smallest set of tokens whose probabilities sum to at least p."""
    order = sorted(range(len(probs)), key=probs.__getitem__, reverse=True)
    kept, total = set(), 0.0
    for i in order:
        kept.add(i)
        total += probs[i]
        if total >= p:
            break
    return [probs[i] / total if i in kept else 0.0 for i in range(len(probs))]

tokens = ["apple", "mango", "banana", "cherry", "kiwi"]
logits = [3.0, 2.6, 2.2, 1.6, 0.6]
for t in (0.25, 0.5, 1.0, 2.0):
    print(t, [round(100 * x, 1) for x in softmax(logits, t)])
print("top_p=0.9", [round(100 * x, 1) for x in top_p_filter(softmax(logits, 1.0), 0.9)])
rng = random.Random(7)
print([rng.choices(tokens, weights=softmax(logits, 1.0))[0] for _ in range(8)])
# 1.0 [40.7, 27.3, 18.3, 10.0, 3.7] ... top_p=0.9 [42.3, 28.3, 19.0, 10.4, 0.0]
```

### Other knobs you will meet

- **Frequency and presence penalties** lower the logits of tokens that have already appeared, to reduce repetition. Not every provider offers them.
- **Seed**: some APIs accept a seed so that repeated calls are more likely to match. Providers that offer it generally describe it as best effort, not a guarantee.
- **Number of candidates**: some APIs can return several completions for one prompt, which is cheaper to manage than several separate calls when you want options.

Many providers suggest changing temperature or top-p, not both, because their effects overlap. Some models, especially those that do extended reasoning, fix or restrict sampling settings. Check the documentation for the model you use.

## Why identical prompts give different answers

There are several separate sources of variation. Knowing which one you are seeing tells you what to do about it.

```mermaid
flowchart TD
    V["Different output, same prompt"] --> S["Sampling at T above 0"]
    V --> N["Numeric noise in serving"]
    V --> U["Model or settings changed"]
    V --> P["Prompt was not really identical"]
    S --> F1["Lower T, or embrace it"]
    N --> F2["Validate; do not assume equality"]
    U --> F3["Pin versions, re-run evals"]
    P --> F4["Log the exact prompt sent"]
```

Notice that only the first cause is under the sampler's control. Setting temperature to 0 removes it, but the other three remain.

1. **Sampling.** At any temperature above 0, a draw from a distribution is random by design. With the fruit example at `T = 1`, two independent runs agree on the first token only about 28% of the time (the sum of the squared probabilities: 0.407² + 0.273² + 0.183² + 0.100² + 0.037² ≈ 0.285).
2. **Numeric noise.** Serving systems run many requests together on GPUs, and the order of floating-point operations can change with the batch. Tiny differences can flip the choice between two nearly tied tokens, and from that point the outputs diverge. This is one reason many hosted APIs do not promise identical output even at temperature 0.
3. **Model or settings changes.** A provider may update a model behind a name, or a colleague may change a default. Same prompt, different system.
4. **A prompt that only looked identical.** A timestamp in the system prompt, a different retrieved passage, or reordered history makes it a different input.

The practical rule: design so that correctness does not depend on getting the same text twice. Validate outputs, compare meaning rather than strings in tests, and run evals over many examples rather than one.

## Choosing settings for a task

Start from the task's tolerance for variation, then set the stop conditions.

| Task | Temperature | Top-p | Max output tokens | Notes |
|---|---|---|---|---|
| Classification, extraction | 0 or near 0 | Default | Small, sized to the schema | You want the most likely answer every time |
| Question answering from documents | Low, for example 0 to 0.3 | Default | Sized to a full answer | Facts should not vary run to run |
| Chat assistant | Moderate, for example 0.5 to 0.8 | Default or 0.9 to 0.95 | Generous, check stop reason | Natural wording, stable meaning |
| Brainstorming, creative drafts | Higher, for example 0.8 to 1.2 | 0.9 to 0.95 | Generous | Variety is the goal |
| Code generation | Low | Default | Generous | Correctness first; test the code |

These ranges are starting points for your own evals, not rules. The scale of temperature can differ between providers, so measure on your data. Two habits matter more than the exact values: always set a maximum output token count that fits the task with margin, and always check the stop reason.

## Worked example

The team from the opening fixes its three features. Assumptions are illustrative.

**Feature 1: order-number extraction.** At the step where the model writes the order number, suppose the correct token has a logit of 4.0 and the most likely wrong token (a plausible-looking but invented number) has 1.0. Ignore all other tokens for simplicity.

- At `T = 1`: p(correct) = e^4 / (e^4 + e^1) = 1 / (1 + e^−3) ≈ 0.953. The error rate is about 4.7%, so about **474 wrong records** per 10,000 emails.
- At `T = 0.5`: the gap of 3 becomes 6. p(correct) = 1 / (1 + e^−6) ≈ 0.9975, about **25 wrong** per 10,000.
- At `T = 0`: greedy decoding always takes the higher logit, so this particular error disappears.

The team sets temperature to 0, sets max output tokens to 50 (the JSON needs about 20), and adds a check in code that the extracted number actually appears in the email text. Greedy decoding removes sampling errors, but not cases where the model's top choice is itself wrong, which is what the check catches.

**Feature 2: reply drafts that stop mid-sentence.** Logs show the stop reason was the length limit on 6% of drafts. The longest good replies in a sample of 500 are about 260 tokens. The team raises the limit to 400 tokens and adds a rule: if the stop reason is the length limit, do not show the draft as finished; regenerate once with a request for a shorter reply, or show it with a warning. Raising the limit costs nothing for replies that end naturally, because you pay only for tokens actually generated.

**Feature 3: subject lines.** Variety is the point. The team keeps `T = 1.0` with top-p 0.95, and asks for 5 options in one call rather than 5 separate calls, so the model can make them different from each other. If the API supports several candidates per request, that is an alternative.

**Result.** Each feature now has settings that match its job: deterministic and checked for extraction, complete for drafts, and varied for creative text.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Greedy, `T = 0` | Most stable output; easiest to test | Bland, can repeat itself in long text; still not guaranteed identical | Extraction, classification, structured output |
| Low temperature | Stable meaning, slight variety | Some run-to-run differences | Factual answers, code |
| Moderate temperature with top-p | Natural, varied wording | Occasional odd choices; less repeatable | Chat, drafting |
| High temperature | Maximum variety | More errors and off-topic text | Brainstorming, where a human picks |
| Tight max tokens | Caps cost and latency | Truncated answers | Short, fixed-size outputs |
| Stop sequences | Ends output at a known marker | A marker in the content stops output early | Formats with a clear end marker |

Failure modes to plan for:

- **Treating truncated output as complete.** A JSON object cut off at the token limit fails to parse, or worse, a half sentence is shown as a full answer. Check the stop reason every time.
- **Repetition loops.** Greedy decoding on long open-ended text can repeat a phrase. Use sampling with a truncated tail, a penalty if available, or shorter outputs.
- **Error compounding.** One unlikely token early on, such as a wrong digit, is followed by fluent text built on it. Validate key facts against the source.
- **Flaky tests.** Tests that compare exact strings pass and fail at random. Compare parsed fields or meaning, and run over many examples.

## Common mistakes

- **Leaving the default temperature for extraction:** a default above 0 adds avoidable random errors to every record. Set temperature to 0 or near 0 for tasks with one right answer.
- **Assuming temperature 0 means identical output:** numeric noise and model updates still cause differences. Validate output and avoid exact-string tests.
- **Ignoring the stop reason:** truncated text gets saved or shown as complete. Check it and handle the length case explicitly.
- **Tuning temperature and top-p together blindly:** their effects overlap, so it is hard to tell which change helped. Change one at a time and measure on an eval set.
- **Judging settings from one run:** a single good output says little about a distribution. Run each setting over tens or hundreds of examples.
- **Setting max tokens tiny to save money:** you pay only for tokens generated, so a tight limit mostly causes truncation. Size it to the longest good output plus margin.

## In an interview

You may be asked "What does temperature do?", "Why does the model give different answers to the same question?" or "How would you make an extraction pipeline more reliable?"

A strong answer explains next-token prediction with logits and softmax, says that temperature rescales logits before softmax and that top-p truncates the tail, gives a task-based choice of settings, and lists the sources of variation beyond sampling: serving numerics, model updates and prompts that are not truly identical. It ends with design consequences: validate, check the stop reason, and test over many examples.

Likely follow-ups:

- **"Does temperature 0 make the model correct?"** No. It makes the model pick its most likely token, which can still be wrong. It reduces variance, not bias.
- **"Why not always use greedy decoding?"** For open-ended text, greedy output tends to be bland and repetitive, and you often want variety. For extraction it is usually the right choice.
- **"What is the difference between top-k and top-p?"** Top-k keeps a fixed number of tokens; top-p keeps however many tokens are needed to reach a probability mass, so it adapts to how confident the model is.

## Practice

1. Two candidate tokens have logits 2.0 and 0.0, and every other token can be ignored. What is the probability of the first token at `T = 1` and at `T = 0.5`?

> [!TIP]
> **Answer:** At `T = 1`: 1 / (1 + e^−2) ≈ 1 / 1.135 ≈ 0.881. At `T = 0.5` the gap doubles to 4: 1 / (1 + e^−4) ≈ 1 / 1.018 ≈ 0.982.

2. Next-token probabilities are 0.50, 0.25, 0.15, 0.06 and 0.04. Which tokens survive top-p with `p = 0.8`, and what are their rescaled probabilities?

> [!TIP]
> **Answer:** Cumulative sums are 0.50, 0.75 and 0.90. The third token brings the total past 0.8, so the first three survive. Rescaled by 0.90: about 0.556, 0.278 and 0.167.

3. A summariser has max output tokens of 300. On 8% of calls the stop reason is the length limit. What would you check and change?

> [!TIP]
> **Answer:** Look at the length distribution of good summaries; if they often need more than 300 tokens, raise the limit with margin, since unused tokens cost nothing. Make the code treat a length stop as incomplete: regenerate with a request for a shorter summary or flag it. If summaries are long because the prompt asks for too much, tighten the instructions.

## Recap

- The model outputs a logit for every vocabulary token; softmax turns logits into probabilities.
- Generation is autoregressive: pick a token, append it, run again, until a stop condition.
- Stop conditions are the end-of-sequence token, a stop sequence, the max token limit or a tool call; always check the stop reason.
- Temperature rescales logits: below 1 sharpens, above 1 flattens, 0 is usually greedy.
- Top-k keeps a fixed number of tokens; top-p keeps the smallest set reaching a probability mass.
- Identical prompts vary because of sampling, serving numerics, model changes and hidden prompt differences.
- Choose settings per task: near 0 for extraction, moderate for chat, higher for brainstorming, and validate every time.

## Further reading

- [Attention Is All You Need (Vaswani et al.)](https://arxiv.org/abs/1706.03762): the transformer, which computes next-token scores from the whole sequence so far.
- [The Curious Case of Neural Text Degeneration (Holtzman et al.)](https://arxiv.org/abs/1904.09751): why greedy and beam search degenerate, and the paper that introduced nucleus (top-p) sampling.
- [Hierarchical Neural Story Generation (Fan et al.)](https://arxiv.org/abs/1805.04833): an early use of top-k sampling for open-ended text.
- [Hugging Face text generation strategies](https://huggingface.co/docs/transformers/generation_strategies): practical documentation of greedy, sampling, top-k, top-p and related options.
- [Language Models are Unsupervised Multitask Learners (Radford et al.)](https://cdn.openai.com/better-language-models/language_models_are_unsupervised_multitask_learners.pdf): the GPT-2 paper, which shows next-token prediction learning many tasks and describes byte-level BPE.
