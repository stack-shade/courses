---
title: "Sampling playground"
slug: "02-sampling-playground"
number: 2
afterLesson: "03-how-generation-works"
summary: "Apply temperature, top-k and top-p to a fixed set of logits and watch diversity and repetition change."
estimatedMinutes: 30
status: "review"
---

## Goal

At every step a model outputs one score (a **logit**) per token in its vocabulary. A sampler turns those scores into a choice. The sampler settings in your API call (temperature, top-k, top-p) change the output as much as the prompt does. In this lab you will:

- apply temperature, top-k and top-p to one fixed set of logits and watch the probabilities move;
- draw 1,000 samples per setting and measure diversity;
- generate text with a tiny bigram model and see the two classic failures: greedy decoding that loops, and high temperature that produces nonsense;
- see why top-p behaves differently when the model is unsure.

This lab goes with [How generation works](../../lessons/03-how-generation-works/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step.

```bash
cd courses/llm-apps/labs/02-sampling-playground
python3 sampling.py --help
```

There is no real model here. The script uses two stand-ins, and both are illustrative:

- **Part 1:** 12 hand-written logits for the next token after "The weather today is". Plausible words such as `sunny` score high. Odd words such as `banana` score low.
- **Part 2 (`--generate`):** a bigram model trained on five short sentences. Its logit for word B after word A is `log(count(A, B) + 0.05)`. The `0.05` (smoothing) gives every word a small chance after every other word, as a real model never gives a token exactly zero probability.

The sampler is the same in both parts. It runs in this order:

```mermaid
flowchart LR
    L["Logits"] --> T["Divide by temperature"]
    T --> S["Softmax"]
    S --> K["Top-k: keep k best"]
    K --> P["Top-p: keep smallest set with mass p"]
    P --> R["Renormalise and draw"]
```

Temperature 0 means greedy: always pick the top token.

## Steps

1. **Compare presets on one set of logits.**

   ```bash
   python3 sampling.py
   ```

   ```text
   next-token choice after "The weather today is" (12 candidates, 1000 draws per row, seed=7)

   setting           kept top token  P(top) entropy distinct odd picks
   --------------------------------------------------------------------
   greedy (T=0)         1     sunny    1.00   0.00b        1         0
   T=0.5               12     sunny    0.50   2.02b        8         0
   T=1.0               12     sunny    0.31   2.70b       10         2
   T=1.5               12     sunny    0.23   2.99b       12        11
   T=1.0 top-k=3        3     sunny    0.46   1.53b        3         0
   T=1.0 top-p=0.9      6     sunny    0.33   2.41b        6         0
   T=1.5 top-p=0.9      7     sunny    0.25   2.68b        7         0

   kept = tokens with probability > 0 after filtering; odd picks = draws of purple/banana/the
   ```

   Temperature does not remove any token. It reshapes the curve: at 0.5 the top token has half the mass, at 1.5 it has less than a quarter, and 11 of 1,000 draws are nonsense words. **Entropy** (in bits) measures how spread out the distribution is. Top-k and top-p cut the tail instead. With top-p 0.9 even T=1.5 never picks `banana`.

2. **Look at one setting in detail.**

   ```bash
   python3 sampling.py --temperature 0.7 --top-p 0.9
   ```

   ```text
   T=0.7  top-k=off  top-p=0.9  draws=1000  seed=7

   token      logit  P(T=1)  P(now)  drawn  bar
   ------------------------------------------------------------
   sunny        4.0   0.306   0.425    462  #################
   warm         3.6   0.205   0.240    223  ##########
   cold         3.3   0.152   0.156    134  ######
   nice         3.0   0.112   0.102     95  ####
   cloudy       2.8   0.092   0.077     86  ###
   rainy        2.5   0.068   0.000      0
   perfect      1.8   0.034   0.000      0
   ...

   entropy 2.06 bits, distinct tokens drawn 5
   ```

   (Rows shortened.) The lower temperature sharpens the curve first, so the top 5 tokens already hold 90% of the mass and top-p drops the rest. The order matters: the same top-p keeps 6 tokens at T=1.0 and 7 at T=1.5.

3. **Generate text and measure repetition and nonsense.**

   ```bash
   python3 sampling.py --generate
   ```

   ```text
   bigram model, 200 runs of 30 words from 'the', smoothing=0.05, seed=7

   setting           repeat unseen distinct  first run
   ----------------------------------------------------------------------------------------------------
   greedy (T=0)         86%     0%        1  the cat looked at the cat looked at the cat looked at t...
   T=0.5                17%     2%      200  the cat looked at the dog sat on the cat ran to the dog...
   T=1.0                 3%    31%      200  the dog on the cat rug and house at a bird . a bird san...
   T=1.5                 1%    57%      200  the dog dog sat and the dog and the bird mat and bird m...
   T=1.0 top-k=3        26%     2%      200  the cat looked at a bird . a bird . the cat looked at t...
   T=1.0 top-p=0.9       5%    24%      200  the dog morning house . the dog bird mat a bird . a bir...
   T=1.5 top-p=0.9       1%    53%      200  the dog dog sat and the dog and the bird looked and at ...

   repeat = 3-word sequences seen earlier in the same output; unseen = word pairs never in the training text;
   distinct = different outputs out of all runs
   ```

   Greedy decoding gives the same output every time, and 86% of it is a loop: `the cat looked at the cat looked at`. Once the context is back where it started, greedy must make the same choice again. Raising the temperature breaks the loop but brings in word pairs the model has never seen. T=0.5 and top-k=3 sit between the two failures.

## Break it

1. **Top-p is weak when the model is unsure.** In step 3, top-p 0.9 at T=1.0 still produces 24% unseen pairs. Look at why:

   ```bash
   python3 sampling.py --temperature 1.0 --top-p 0.5
   ```

   ```text
   token      logit  P(T=1)  P(now)  drawn  bar
   ------------------------------------------------------------
   sunny        4.0   0.306   0.599    631  ########################
   warm         3.6   0.205   0.401    369  ################
   cold         3.3   0.152   0.000      0
   ```

   (Rows shortened.) Top-p keeps however many tokens it takes to reach the mass. When one token is clearly best it keeps few. When the distribution is flat, it keeps many. In the bigram model, a word such as `sat` has one real successor (`on`, count 2) and 25 unseen words at 0.05 each, so the tail holds about 38% of the mass, and top-p 0.9 keeps most of the tail. Top-k cuts the tail by count, whatever its shape.

2. **Turn smoothing off.**

   ```bash
   python3 sampling.py --generate --smoothing 0
   ```

   ```text
   setting           repeat unseen distinct  first run
   greedy (T=0)         86%     0%        1  the cat looked at the cat looked at the cat looked at t...
   T=1.0                14%     0%      200  the dog ran to the mat and the mat and the cat looked a...
   T=1.5                14%     0%      200  the dog ran to the morning . a bird . the cat looked at...
   ```

   (Rows shortened.) With no probability on unseen pairs, even T=1.5 cannot produce nonsense. In a real model the tail is never empty, so temperature always trades repetition for errors.

3. **Make greedy a little less greedy.**

   ```bash
   python3 sampling.py --generate --temperature 0.3 --top-k 2
   ```

   ```text
   setting           repeat unseen distinct  first run
   T=0.3 k=2 p=1.0      55%     0%      199  the cat looked at the cat looked at the cat looked at t...
   ```

   A low temperature with a tiny top-k still loops half the time. Loops come from the model plus the decoding rule. Real APIs often add repetition or frequency penalties for this; check your provider's docs for what is available.

## Questions

1. Temperature 0 and top-k 1 give the same output. Why?
2. In step 1, T=1.5 produced 11 odd picks out of 1,000. In a 500-token answer, roughly how many tokens would come from such a tail if every step looked like this one?
3. Why does greedy decoding loop in a model that only looks at the last word? Would a model with a long context be immune?
4. You run an extraction task where the answer must be one of 5 labels. Which settings would you choose, and why?
5. You generate 5 headline ideas for a marketing team. Which settings would you choose?

## Solution notes

1. Both always pick the highest-scoring token. Temperature 0 divides the logits by a number close to zero, so the top token takes all the mass. Top-k 1 removes every other token.
2. About 11 per 1,000 draws is 1.1% per step, so about 5 or 6 tokens in 500. Each of those can send the rest of the answer off course, because every later token is conditioned on it. This is why long outputs at high temperature drift.
3. The bigram model's next choice depends only on the last word, so once a word repeats, greedy picks the same next word and the cycle closes. A long-context model is less exposed, because the context changes as the text grows. But it still assigns higher probability to continuing a pattern that is already in the context, so greedy decoding of real models also tends to repeat phrases.
4. Temperature 0 (or near it) and, if your API supports it, a constrained output format. You want the single most likely label, and repeat runs should agree. Diversity has no value here.
5. A higher temperature (for example 0.9 to 1.1) with top-p around 0.9 to 0.95, or ask for all 5 ideas in one call so the model can make them different. You want diversity, and you will review the output anyway.

Further reading:

- [The Curious Case of Neural Text Degeneration](https://arxiv.org/abs/1904.09751): Holtzman et al. (2019), the paper that introduced nucleus (top-p) sampling and analysed greedy repetition.
- [Hierarchical Neural Story Generation](https://arxiv.org/abs/1805.04833): Fan, Lewis and Dauphin (2018), which used top-k sampling for open-ended text.
