---
title: "Tokens and context windows"
subtitle: "Module 1: How LLMs behave"
---

<!-- layout: title -->
# Tokens and context windows
How text becomes numbers, and why every limit and price is counted in them.

???
Every model limit, every price and most latency numbers are measured in tokens. In this lesson we see how a tokenizer turns text into tokens, how to estimate counts, and how to budget a context window.

---

<!-- layout: numbers -->
# A contract that does not fit
- **30,000 words** in a 60-page contract
- **About 40,000 tokens** at 1.33 tokens per word
- **32,000 tokens** window, input and output together (illustrative)
- **42,300 tokens** needed with instructions and summary

???
The lawyer clicks summarise and gets an error. Sixty pages is about forty thousand tokens, and with instructions and room for the summary the request needs over forty-two thousand. The window holds thirty-two thousand, so the request is about a third too big.

---

<!-- layout: diagram -->
# The model reads IDs, not letters
```mermaid
flowchart LR
    T[Text] --> S["Split into pieces"]
    S --> I["Token IDs"]
    I --> M[Model]
    M --> O["Output IDs"]
    O --> D["Decode to text"]
```
A tokenizer converts both ways using a fixed vocabulary.

???
The model only ever sees integers. A tokenizer, trained before the model, splits text into pieces from a fixed vocabulary and maps each to an ID. Common words are often one token. Rare words, long numbers and some scripts break into several.

---

<!-- layout: compare -->
# Why subwords?
## Words or characters
- Words: huge vocabulary, new words fail
- Characters: tiny vocabulary, very long sequences
- Neither suits a model well
## Subwords
- Frequent words are one token
- Rare words built from known pieces
- Byte-level versions can encode any text

???
Whole words need an enormous vocabulary and still miss new names and typos. Characters make sequences several times longer, and cost grows with length. Subwords sit in between: common text is short, and anything rare is built from pieces the model has seen.

---

<!-- layout: bullets -->
# Byte-pair encoding training
- Start from single characters or bytes
- Count every **adjacent pair** across the training text
- **Merge** the most frequent pair into a new token
- Repeat until the vocabulary reaches its target size
- Keep the **ordered list of merges** to tokenize later

???
That is the whole algorithm. Real tokenizers run it over billions of words and stop at tens of thousands to a few hundred thousand tokens. To tokenize new text, you split it into characters and apply the same merges in the same order.

---

<!-- layout: anim -->
# BPE on "banana bandana"
```anim
{
  "type": "array",
  "title": "BPE merges on banana bandana",
  "frames": [
    { "values": ["b", "a", "n", "a", "n", "a", "_", "b", "a", "n", "d", "a", "n", "a"], "caption": "Start from single characters: 14 symbols." },
    { "values": ["b", "an", "an", "a", "_", "b", "an", "d", "an", "a"], "highlight": [1, 2, 6, 8], "caption": "a,n appears 4 times, so merge it into an." },
    { "values": ["ban", "an", "a", "_", "ban", "d", "an", "a"], "highlight": [0, 4], "caption": "b,an ties with an,a at 2; first seen wins: ban." },
    { "values": ["ban", "ana", "_", "ban", "d", "ana"], "highlight": [1, 5], "caption": "Merge an,a into ana. 14 symbols became 6." }
  ]
}
```

???
Start with fourteen characters, with the space shown as an underscore. The pair a, n appears four times, so it becomes a token. Then b, an and an, a tie; the first one seen wins and becomes ban. Finally an, a becomes ana. Three merges shrink fourteen symbols to six.

---

<!-- layout: code -->
# Merge order matters
```python
merges = train_bpe(["banana", "bandana"], num_merges=3)
# [('a', 'n'), ('b', 'an'), ('an', 'a')]

tokenize("banana", merges)   # ['ban', 'ana']
tokenize("cabana", merges)   # ['c', 'a', 'ban', 'a']
```

???
cabana contains the letters b a n a, but after the ban merge, the last a sits next to ban, not an, so the ana rule never fires. Similar-looking words can split differently, which is why you count with the real tokenizer rather than guess.

---

<!-- layout: section -->
# Estimating token counts
Will it fit, what will it cost, how long will it take?

???
You need token counts for three decisions. Count exactly when it matters, and estimate when you are planning.

---

<!-- layout: bullets -->
# Count, then estimate
- **Exact**: the model's tokenizer or a token-counting endpoint
- **Billed**: the usage numbers returned with every response
- **Estimate**: about **4 characters** or **0.75 words** per English token
- Code, JSON and long numbers use more per character
- Some languages need **several times** more tokens

???
Every response reports actual input and output tokens, so log them. For planning English prose, about four characters per token works as a rough rule. Code and structured data cost more per character, and languages that were rare in the tokenizer's training data can cost several times as much for the same meaning.

---

<!-- layout: bullets -->
# Quirks that tokens explain
- Letter counting fails: the model sees pieces, not letters
- `" Paris"` and `"Paris"` are often **different tokens**
- Long numbers split into chunks, so arithmetic slips
- Counts change when you **switch models**

???
Once you think in tokens, several odd behaviours make sense. Letters are hidden inside tokens. A leading space changes the token. Long numbers are split in arbitrary places, so let code do maths. And a prompt measured on one model may be a few hundred tokens longer on another.

---

<!-- layout: section -->
# Budgeting the window
Instructions, data and output share one desk.

???
The context window is the most tokens one call can handle. In most APIs input and output share it, and there is often a smaller separate cap on output.

---

<!-- layout: anim -->
# Filling a 32,000-token window
```anim
{
  "type": "bars",
  "title": "Filling a 32,000-token window (illustrative)",
  "unit": "tokens",
  "max": 16000,
  "frames": [
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }], "caption": "Fixed lines: instructions and tool definitions." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 6000 }, { "label": "retrieved", "value": 12000 }], "highlight": ["retrieved"], "caption": "History and retrieved passages are the big, variable lines." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 6000 }, { "label": "retrieved", "value": 12000 }, { "label": "user", "value": 500 }, { "label": "output", "value": 4000 }, { "label": "free", "value": 6000 }], "highlight": ["free"], "caption": "With a 4,000 output reserve, 6,000 tokens remain free." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 14000 }, { "label": "retrieved", "value": 12000 }, { "label": "user", "value": 500 }, { "label": "output", "value": 4000 }], "highlight": ["history"], "caption": "Twenty turns later history hits 14,000: over by 2,000." }
  ]
}
```

???
The fixed lines are small: fifteen hundred for instructions and two thousand for tools. History and retrieval are the large, variable lines. Today the call fits with six thousand tokens free. Twenty turns later, history has grown to fourteen thousand and the call no longer fits.

---

<!-- layout: diagram -->
# When it does not fit
```mermaid
flowchart TD
    A[Count tokens] --> B{Fits?}
    B -->|yes| S[Send]
    B -->|no| C[Trim old history]
    C --> E[Retrieve less]
    E --> G["Chunk: map then reduce"]
    G --> S
```
Cheap cuts first, then cuts that lose information.

???
Count before you call. If it does not fit, drop the oldest history first, then retrieve fewer or shorter passages, and finally change the approach by splitting the input into chunks and combining their results. Each step trades information or calls for space.

---

<!-- layout: compare -->
# Chunking versus a bigger window
## Chunk, map, reduce
- Handles any length
- 5 calls, about **$0.19** per contract
- Can lose cross-references
## Larger window
- One call, about **$0.145**
- Keeps the whole document together
- Fails again on longer documents

???
For our forty-thousand-token contract at hypothetical prices of three dollars in and fifteen dollars out per million, four chunk calls plus a combine call cost about nineteen cents. One call to a larger-window model costs about fourteen and a half cents. A good design picks the single call when it fits and chunks when it does not.

---

<!-- layout: statement -->
# A bigger window is not a better prompt.
Cost, latency and missed facts all grow with length.

???
Studies of long contexts found that models used information near the start or end of a long prompt better than information buried in the middle. Send what is relevant, put key content where it is easy to find, and test with your real lengths.

---

<!-- layout: quiz -->
# Why might a user writing in Thai cost more than one writing in English?
- The API charges more for non-English requests
- Thai sentences carry more meaning
- The tokenizer learned fewer merged pieces for Thai, so the same meaning needs more tokens (correct)
- Non-Latin scripts disable caching

???
Tokenizers learn merges from their training text, which is often mostly English. Scripts and languages that were less common get fewer merged pieces, so the same content needs more tokens. Measure each language you support.

---

<!-- layout: recap -->
# Recap
- Models read and write **token IDs** from a fixed vocabulary
- BPE merges frequent pairs; rare text costs more tokens
- Estimate about **4 characters per token** for English, then measure
- The window holds input and output; **reserve output first**
- Budget history and retrieval every call
- Overflow: trim, retrieve less, chunk, or a larger window

???
Tokens are the unit of every limit and price. Next lesson we look at what the model does with them: predicting the next token, sampling, temperature, and why the same prompt can give different answers.
