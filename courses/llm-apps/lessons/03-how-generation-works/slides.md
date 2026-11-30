---
title: "How generation works"
subtitle: "Module 1: How LLMs behave"
---

<!-- layout: title -->
# How generation works
Next-token prediction, sampling, and why outputs vary.

???
In this lesson we open up a single model call. We see how the model chooses each token, what temperature and top-p really do, when generation stops, and why the same prompt can give different answers.

---

<!-- layout: bullets -->
# One mechanism, three symptoms
- Subject lines: **fresh ideas** on every regenerate
- Extraction: invented order numbers on **some runs**
- Reply drafts: stop **mid-sentence**
- Same model, same default settings

???
Three features, one mechanism. Randomness that helps the subject lines hurts the extraction job. A token limit that saves money cuts off long replies. By the end of the lesson you can fix all three on purpose.

---

<!-- layout: diagram -->
# Autocomplete with dice
```mermaid
flowchart LR
    C["Tokens so far"] --> M[Model]
    M --> L["Scores for every token"]
    L --> S[Sampler]
    S --> T["One token"]
    T --> C
```
The chosen token becomes part of the next input.

???
At every step the model scores every token in its vocabulary. A sampler turns the scores into probabilities and draws one. That token is appended, and the loop runs again. The model cannot go back and change a token it already wrote.

---

<!-- layout: code -->
# Logits to probabilities
```text
p(token i) = exp(logit_i / T) / sum_j exp(logit_j / T)

"My favourite fruit is"   (illustrative logits)
apple 3.0  mango 2.6  banana 2.2  cherry 1.6  kiwi 0.6

At T = 1:  apple 40.7%  mango 27.3%  banana 18.3%
           cherry 10.0%  kiwi 3.7%
```

???
The raw scores are called logits. Softmax turns them into probabilities that sum to one. Apple is the most likely answer, yet it wins less than half the time, so ten runs should give several different fruits.

---

<!-- layout: anim -->
# The decoding loop
```anim
{
  "type": "array",
  "title": "Autoregressive decoding, one token per step",
  "frames": [
    { "values": ["The", "cat"], "pointers": { "next": 1 }, "caption": "The prompt is two tokens." },
    { "values": ["The", "cat", "sat"], "pointers": { "next": 2 }, "highlight": [2], "caption": "The sampler picks sat and appends it." },
    { "values": ["The", "cat", "sat", "on", "the"], "pointers": { "next": 4 }, "highlight": [3, 4], "caption": "Each step reads the whole sequence, including its own output." },
    { "values": ["The", "cat", "sat", "on", "the", "mat", "."], "pointers": { "next": 6 }, "highlight": [5, 6], "caption": "mat, then a full stop, which is just another token." },
    { "values": ["The", "cat", "sat", "on", "the", "mat", ".", "<eos>"], "done": [2, 3, 4, 5, 6], "caption": "An end-of-sequence token stops generation." }
  ]
}
```

???
The prompt has two tokens. The model scores the vocabulary and the sampler picks sat. Then on, then the, each time reading everything so far. Then mat and a full stop. Finally the model picks its end-of-sequence token and the loop stops.

---

<!-- layout: compare -->
# Prefill and decode
## Prefill
- Reads all prompt tokens **in parallel**
- Fast per token
- Must finish before the first output token
## Decode
- Writes output **one token at a time**
- Each step waits for the previous one
- Output length drives total time

???
Serving systems split the work in two. Prefill processes the prompt in parallel. Decode produces output tokens one by one. That is why long outputs are slow, and why streaming each token as it is produced helps users.

---

<!-- layout: bullets -->
# When generation stops
- **End-of-sequence** token: the model is done
- **Stop sequence**: a string you listed appears
- **Max output tokens**: cut off, maybe mid-sentence
- **Tool call**: the model asks your code to act
- Always read the **stop reason**

???
Every API reports why generation ended, under names that differ by provider. The dangerous case is the token limit, because the output is incomplete. The reply drafter's limit was a hundred and fifty tokens and some replies needed two hundred.

---

<!-- layout: section -->
# Sampling settings
Shaping the distribution before the draw.

???
The sampler has a few knobs. They do not change what the model knows. They change how we draw from its distribution.

---

<!-- layout: anim -->
# Temperature reshapes the distribution
```anim
{
  "type": "bars",
  "title": "Next-token probabilities at different temperatures",
  "unit": "%",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "apple", "value": 40.7 }, { "label": "mango", "value": 27.3 }, { "label": "banana", "value": 18.3 }, { "label": "cherry", "value": 10.0 }, { "label": "kiwi", "value": 3.7 }], "caption": "T = 1: plain softmax, apple 40.7 percent." },
    { "bars": [{ "label": "apple", "value": 58.1 }, { "label": "mango", "value": 26.1 }, { "label": "banana", "value": 11.7 }, { "label": "cherry", "value": 3.5 }, { "label": "kiwi", "value": 0.5 }], "highlight": ["apple"], "caption": "T = 0.5: apple rises to 58.1 percent." },
    { "bars": [{ "label": "apple", "value": 100 }, { "label": "mango", "value": 0 }, { "label": "banana", "value": 0 }, { "label": "cherry", "value": 0 }, { "label": "kiwi", "value": 0 }], "highlight": ["apple"], "caption": "T = 0: greedy decoding always picks apple." },
    { "bars": [{ "label": "apple", "value": 30.4 }, { "label": "mango", "value": 24.9 }, { "label": "banana", "value": 20.4 }, { "label": "cherry", "value": 15.1 }, { "label": "kiwi", "value": 9.2 }], "highlight": ["kiwi"], "caption": "T = 2: the distribution flattens; kiwi reaches 9.2 percent." }
  ]
}
```

???
Temperature divides every logit before the softmax. At one we get the plain distribution. At half, apple climbs to fifty-eight percent. At zero, greedy decoding always takes apple. At two, everything flattens and even kiwi gets nine percent. The order of tokens never changes, only how often lower ones win.

---

<!-- layout: compare -->
# Top-k versus top-p
## Top-k
- Keep the **k** most likely tokens
- k = 2: apple 59.9%, mango 40.1%
- Fixed size, whatever the confidence
## Top-p (nucleus)
- Keep tokens until the sum reaches **p**
- p = 0.9: drop kiwi, keep four
- Adapts to how sure the model is

???
Both filters cut the long tail of unlikely tokens before the draw. Top-k keeps a fixed number. Top-p keeps however many tokens it takes to reach a probability mass, so it keeps few when the model is confident and more when it is unsure.

---

<!-- layout: code -->
# A teaching sampler
```python
import math

def softmax(logits, temperature=1.0):
    if temperature <= 0:                 # greedy
        best = max(range(len(logits)), key=logits.__getitem__)
        return [1.0 if i == best else 0.0 for i in range(len(logits))]
    scaled = [x / temperature for x in logits]
    m = max(scaled)
    exps = [math.exp(x - m) for x in scaled]
    return [e / sum(exps) for e in exps]

probs = softmax([3.0, 2.6, 2.2, 1.6, 0.6], 0.5)
# [0.581, 0.261, 0.117, 0.035, 0.005]
```

???
This is the whole idea in a few lines. Divide by the temperature, subtract the maximum for numerical stability, exponentiate and normalise. Real servers do the same over the full vocabulary on the GPU.

---

<!-- layout: diagram -->
# Why the same prompt varies
```mermaid
flowchart TD
    V["Different output"] --> S["Sampling above T = 0"]
    V --> N["Serving numeric noise"]
    V --> U["Model or settings changed"]
    V --> P["Prompt not truly identical"]
```
Temperature 0 removes only the first cause.

???
Sampling is random by design. Serving systems batch requests on GPUs, and tiny numeric differences can flip a near tie. Providers update models. And a timestamp or a different retrieved passage makes the prompt different. Design so correctness does not depend on getting the same text twice.

---

<!-- layout: bullets -->
# Settings by task
- Extraction, classification: **T ≈ 0**, small max tokens
- Answers from documents: **low** temperature
- Chat: **moderate**, generous max tokens
- Brainstorming: **higher**, top-p 0.9 to 0.95
- Change one knob at a time; measure on evals

???
These ranges are starting points, not rules, and temperature scales can differ between providers. Two habits matter more than exact values: set a maximum output that fits the task with margin, and check the stop reason every time.

---

<!-- layout: numbers -->
# Worked example: extraction errors
- **474** wrong per 10,000 at T = 1 (logit gap 3)
- **25** wrong per 10,000 at T = 0.5
- **0** from sampling at T = 0
- Plus a code check that the number is in the email

???
With a logit gap of three between the right and the wrong token, temperature one gives about a four point seven percent error rate. Halving temperature doubles the gap and cuts errors to about twenty-five per ten thousand. Greedy removes sampling errors entirely, but the model's top choice can still be wrong, so code checks the number against the source.

---

<!-- layout: quiz -->
# A reply ends mid-sentence. What do you check first?
- The temperature
- The stop reason, for a max-token cutoff (correct)
- The top-p value
- The random seed

???
A cut-off reply almost always means the output hit the max token limit. The stop reason tells you. Raise the limit to fit the longest good outputs, since you only pay for tokens generated, and treat a length stop as incomplete.

---

<!-- layout: recap -->
# Recap
- The model outputs **logits**; softmax makes probabilities
- Generation is **autoregressive**: pick, append, repeat
- Check the **stop reason**; length means truncated
- **Temperature** sharpens or flattens; **top-p** trims the tail
- Variation also comes from serving, updates and hidden prompt changes
- Pick settings per task and validate every output

???
You now know what happens inside one call. Next lesson we wrap that call in code: messages and roles, streaming, errors, rate limits and safe retries behind one small helper.
