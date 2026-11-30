---
title: "Tokens and context windows"
slug: "02-tokens-and-context-windows"
number: 2
module: "foundations"
summary: "How text becomes subword tokens, why token counts drive cost and limits, and how to budget a context window across instructions, data and output."
objectives:
  - "Explain how subword tokenization works"
  - "Estimate token counts for text, code and other languages"
  - "Budget a context window across instructions, data and output"
prerequisites: ["01-what-an-llm-app-is"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Neural Machine Translation of Rare Words with Subword Units (Sennrich et al., 2016)"
    url: "https://arxiv.org/abs/1508.07909"
  - title: "SentencePiece: A simple and language independent subword tokenizer (Kudo and Richardson, 2018)"
    url: "https://arxiv.org/abs/1808.06226"
  - title: "Language Model Tokenizers Introduce Unfairness Between Languages (Petrov et al., 2023)"
    url: "https://arxiv.org/abs/2305.15425"
  - title: "Lost in the Middle: How Language Models Use Long Contexts (Liu et al., 2023)"
    url: "https://arxiv.org/abs/2307.03172"
  - title: "tiktoken (OpenAI's open-source BPE tokenizer)"
    url: "https://github.com/openai/tiktoken"
  - title: "Hugging Face Tokenizers documentation"
    url: "https://huggingface.co/docs/tokenizers/index"
---

## Why this matters

You build a contract summariser. A lawyer uploads a 60-page agreement and clicks "Summarise". The request fails with an error saying the input is too long.

Here is the arithmetic, with illustrative numbers. The model you chose accepts at most 32,000 **tokens** per request, counting both what you send and what it writes back. Sixty pages at about 500 words a page is 30,000 words. English prose usually takes a little more than one token per word, so the contract is roughly 40,000 tokens. Add 800 tokens of instructions and 2,000 tokens reserved for the summary, and the request needs about 42,800 tokens. It is about a third too big.

Tokens also decide what you pay and how long you wait. Hosted models charge per token in and per token out, and the time to read a prompt and write a reply grows with token counts. A user who uploads the same contract in a language your model's tokenizer handles less efficiently may need noticeably more tokens for the same content, which means a higher bill and a lower ceiling.

So "how many tokens is this?" is one of the first questions to ask about any LLM feature. This lesson shows where tokens come from, how to estimate them, and how to split a fixed window between the things that compete for it.

## Mental model

A model does not read letters or words. It reads a sequence of integers. A **tokenizer** turns your text into that sequence and back again, using a fixed **vocabulary** of pieces learned before the model was trained. Each piece is a **token**: often a whole common word, sometimes part of a word, a punctuation mark, a few spaces, or a single byte.

```mermaid
flowchart LR
    T["Text: unbelievable!"] --> S["Split into pieces"]
    S --> P["un / believ / able / !"]
    P --> I["IDs: 403, 31152, 481, 0"]
    I --> M[Model]
    M --> O["Output IDs"]
    O --> D["Decode to text"]
```

Notice that the model only ever sees and produces IDs. The piece boundaries and ID numbers shown are illustrative; every tokenizer splits differently. What matters for you as an app builder:

- **Everything is counted in tokens**: limits, prices, speed.
- **Token counts depend on the tokenizer**, and so on the model family. The same text can be 1,000 tokens for one model and 1,150 for another.
- **Common text is cheap, rare text is expensive.** Frequent English words are often one token. Rare words, unusual spellings, long numbers and some scripts break into many pieces.

The **context window** is the maximum number of tokens the model can handle in one call. Think of it as a desk of fixed size. Instructions, documents, conversation history and the reply being written all have to fit on the desk at once.

## How subword tokenization works

Why not simply use whole words as tokens? Because the vocabulary would be enormous (every name, typo, product code and inflection), and any word not in it could not be represented. Why not single characters? Because sequences would be several times longer, and the model's cost grows with sequence length.

**Subword tokenization** sits between the two. Frequent words become single tokens, and rare words are built from smaller pieces that the model has seen many times.

### Byte-pair encoding, step by step

The most widely used method in current language models is **byte-pair encoding (BPE)**, adapted for text by Sennrich and colleagues in 2016. Training a BPE tokenizer works like this:

1. Split the training text into words (the exact rules differ; spaces are usually attached to the following word), then each word into single characters or bytes. These form the starting vocabulary.
2. Count every pair of adjacent symbols across the whole text.
3. Merge the most frequent pair into one new symbol and add it to the vocabulary.
4. Repeat steps 2 and 3 until the vocabulary reaches a target size, often tens of thousands to a few hundred thousand tokens.

The output is an ordered list of **merge rules**. To tokenize new text later, you split it into characters and apply the merges in the same order.

Here is BPE on a tiny training text, the two words "banana" and "bandana". A space is shown as `_`, and merges do not cross word boundaries.

```anim
{
  "type": "array",
  "title": "BPE merges on banana bandana",
  "frames": [
    { "values": ["b", "a", "n", "a", "n", "a", "_", "b", "a", "n", "d", "a", "n", "a"], "caption": "Start from single characters: 14 symbols." },
    { "values": ["b", "a", "n", "a", "n", "a", "_", "b", "a", "n", "d", "a", "n", "a"], "highlight": [1, 2, 3, 4, 8, 9, 11, 12], "caption": "The pair a,n is most frequent: it appears 4 times." },
    { "values": ["b", "an", "an", "a", "_", "b", "an", "d", "an", "a"], "highlight": [1, 2, 6, 8], "caption": "Merge 1 creates the token an. Now 10 symbols." },
    { "values": ["b", "an", "an", "a", "_", "b", "an", "d", "an", "a"], "highlight": [0, 1, 5, 6], "caption": "Pairs b,an and an,a tie at 2; the first seen wins." },
    { "values": ["ban", "an", "a", "_", "ban", "d", "an", "a"], "highlight": [0, 4], "caption": "Merge 2 creates ban. Now 8 symbols." },
    { "values": ["ban", "ana", "_", "ban", "d", "ana"], "highlight": [1, 5], "done": [0, 1, 3, 4, 5], "caption": "Merge 3 creates ana. Three merges cut 14 symbols to 6." }
  ]
}
```

Notice how each merge shortens the sequence, and how the learned pieces (`an`, `ban`, `ana`) are whatever happened to be frequent in the training text, not linguistic units like syllables. A real tokenizer does the same thing over billions of words, so its pieces reflect what was common in its training data.

The whole algorithm fits in a few lines of Python. This toy version starts from characters, while production tokenizers start from bytes and add many details.

```python
from collections import Counter

def merge_pair(symbols: list[str], pair: tuple[str, str]) -> list[str]:
    out, i = [], 0
    while i < len(symbols):
        if i + 1 < len(symbols) and (symbols[i], symbols[i + 1]) == pair:
            out.append(symbols[i] + symbols[i + 1])
            i += 2
        else:
            out.append(symbols[i])
            i += 1
    return out

def train_bpe(words: list[str], num_merges: int) -> list[tuple[str, str]]:
    corpus = [list(w) for w in words]          # each word starts as characters
    merges = []
    for _ in range(num_merges):
        pairs = Counter()
        for symbols in corpus:
            for a, b in zip(symbols, symbols[1:]):
                pairs[(a, b)] += 1
        if not pairs:
            break
        best = max(pairs, key=pairs.get)       # most frequent; first seen wins ties
        merges.append(best)
        corpus = [merge_pair(s, best) for s in corpus]
    return merges

def tokenize(word: str, merges: list[tuple[str, str]]) -> list[str]:
    symbols = list(word)
    for pair in merges:                        # apply merges in learned order
        symbols = merge_pair(symbols, pair)
    return symbols

merges = train_bpe(["banana", "bandana"], num_merges=3)
print(merges)                       # [('a', 'n'), ('b', 'an'), ('an', 'a')]
print(tokenize("banana", merges))   # ['ban', 'ana']
print(tokenize("cabana", merges))   # ['c', 'a', 'ban', 'a']
```

The last line is worth a second look. "cabana" contains "bana", but after the `ban` merge the final `a` sits next to `ban`, not `an`, so the `ana` rule never applies. Merge order matters, and similar-looking words can split differently.

### Bytes, not characters

If the starting vocabulary were characters, a tokenizer would fail on any character it had never seen, such as a rare emoji. **Byte-level BPE**, used since GPT-2, starts from the 256 possible byte values instead. Any text, in any script, can be encoded as UTF-8 bytes, so nothing is ever unrepresentable. The cost is that text the tokenizer saw rarely may fall back to several tokens per character.

Other subword methods exist. **WordPiece** chooses merges by a likelihood score rather than raw frequency. The **Unigram** method, available in the SentencePiece library, starts from a large vocabulary and prunes it. For an app builder they behave alike: common pieces are cheap, rare ones are expensive, and counts differ between tokenizers.

| Approach | Vocabulary | Sequence length | Unknown input |
|---|---|---|---|
| Whole words | Huge, still incomplete | Short | Fails on new words |
| Characters | Tiny | Long, several times more steps | Fails on unseen characters |
| Character-level subwords | Tens of thousands | Medium | Fails on unseen characters |
| Byte-level subwords (BPE) | Tens to hundreds of thousands | Medium | Always encodable via bytes |

## Estimating token counts

You need token counts for three decisions: will it fit, what will it cost, and how long will it take. There are two ways to get them.

**Count exactly** with the model's own tokenizer. Some providers publish their tokenizer as a library (OpenAI's `tiktoken` is one example), some offer a token-counting API endpoint, and open-weight models ship their tokenizer files with the weights. Every hosted API also reports the actual input and output token counts in each response, which is the number you are billed on. Log it.

**Estimate** when you are planning or when an exact count is not worth a call. For English prose and many current tokenizers, a common rule of thumb is about 4 characters, or about three quarters of a word, per token. So 1,000 words is roughly 1,300 tokens. Treat this as a starting point only and check it against your real data.

Other kinds of text behave differently. The ratios below are illustrative ranges, not measurements of any specific tokenizer:

| Content | Why it differs | Rough planning ratio (illustrative) |
|---|---|---|
| Plain English prose | Common words are single tokens | About 1.3 tokens per word |
| Source code | Symbols, indentation and identifiers split into many pieces | Often more tokens per character than prose |
| JSON and logs | Quotes, braces, keys repeated on every record | Often more tokens per character than prose |
| Long numbers, IDs, hashes | Digits are grouped in short chunks | Close to 1 token per 1 to 3 characters |
| Languages less common in training data | Fewer merged pieces were learned for them | Can be several times the English count for the same meaning |

The last row has real consequences. Petrov and colleagues (2023) measured how many tokens different tokenizers need for the same sentences translated into many languages, and found large differences between languages. If your users write in several languages, measure each one, because their cost per request and their effective window can differ a lot.

### Tokenization explains some odd behaviour

A few model quirks make sense once you think in tokens:

- **Counting letters.** Asked how many times a letter appears in a word, a model can be wrong, because it saw a few multi-letter pieces, not individual letters.
- **Leading spaces matter.** In many tokenizers `" Paris"` (with a space) and `"Paris"` are different tokens. Prompts that end with a trailing space can nudge the output oddly.
- **Arithmetic on long numbers.** A number like 1234567 may be split into chunks such as `123`, `456`, `7`, which makes digit-by-digit arithmetic harder. Let code do the maths.
- **Counts are not portable.** A prompt measured at 3,000 tokens on one model may be 3,400 on another. Re-measure when you switch.

## Budgeting a context window

The context window caps the total tokens in one call. Providers count it slightly differently, but in most APIs the input and the generated output share it, and there is often a separate, smaller cap on output tokens alone. If input plus the maximum output you request does not fit, the API rejects the request, or the output stops early when it hits the limit.

Treat the window like a budget with fixed and variable lines:

| Line | Typical behaviour | Who controls it |
|---|---|---|
| System instructions | Fixed per feature | You |
| Tool definitions | Fixed per feature, can be large | You |
| Conversation history | Grows every turn | You decide how much to keep |
| Retrieved documents | Varies per request | You decide how many and how long |
| User message | Varies; can be huge if users paste files | User, with your limits |
| Output reserve | Set by your max output tokens | You |

Here is a budget for a support assistant with an illustrative 32,000-token window.

```anim
{
  "type": "bars",
  "title": "Filling a 32,000-token window (illustrative)",
  "unit": "tokens",
  "max": 16000,
  "frames": [
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }], "caption": "Fixed lines first: 1,500 for instructions and 2,000 for tools." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 6000 }], "caption": "Ten earlier turns of conversation add 6,000 tokens." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 6000 }, { "label": "retrieved", "value": 12000 }], "highlight": ["retrieved"], "caption": "Six retrieved passages of 2,000 tokens are the biggest line." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 6000 }, { "label": "retrieved", "value": 12000 }, { "label": "user", "value": 500 }, { "label": "output", "value": 4000 }], "caption": "The user message and a 4,000-token output reserve bring the total to 26,000." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 6000 }, { "label": "retrieved", "value": 12000 }, { "label": "user", "value": 500 }, { "label": "output", "value": 4000 }, { "label": "free", "value": 6000 }], "highlight": ["free"], "caption": "6,000 tokens of headroom remain for this turn." },
    { "bars": [{ "label": "system", "value": 1500 }, { "label": "tools", "value": 2000 }, { "label": "history", "value": 14000 }, { "label": "retrieved", "value": 12000 }, { "label": "user", "value": 500 }, { "label": "output", "value": 4000 }], "highlight": ["history"], "caption": "Twenty turns later history is 14,000 and the total is 34,000: over by 2,000." }
  ]
}
```

Notice that the fixed lines are small and the variable lines grow without limit unless your code limits them. History grows every turn, and retrieval grows with every extra passage. A budget that fits on turn one can overflow on turn thirty.

### Strategies when it does not fit

```mermaid
flowchart TD
    A["Count tokens for this call"] --> B{"Fits with output reserve?"}
    B -->|yes| S[Send]
    B -->|no| C["Trim oldest history"]
    C --> D{"Fits?"}
    D -->|yes| S
    D -->|no| E["Fewer or shorter passages"]
    E --> F{"Fits?"}
    F -->|yes| S
    F -->|no| G["Chunk the input: map then reduce"]
```

Notice the order: cheap, lossless-for-this-turn cuts first, then cuts that lose information, and only then a change in how the task is done. Each step has a cost:

- **Trim history.** Drop the oldest turns first. Cheap, but the model forgets early details. Keeping a short running summary of dropped turns softens this; lesson 19 covers it.
- **Retrieve less.** Fewer or shorter passages. You risk leaving out the passage with the answer.
- **Chunk and combine.** Split a long document, process each chunk separately (map), then combine the partial results (reduce). It handles any length but costs more calls, adds latency, and can miss links between distant parts.
- **Use a model with a larger window.** Simple, but long prompts cost more and are slower on every call.

Here is the first strategy in code. It uses the 4-characters-per-token estimate; in production, use the real tokenizer.

```python
def estimate_tokens(text: str) -> int:
    """Rough estimate for English prose: about 4 characters per token."""
    return max(1, len(text) // 4)

def fit_history(system: str, history: list[str], user: str,
                window: int, reserve_output: int) -> list[str]:
    """Keep the newest history turns that fit; drop the oldest first."""
    budget = window - reserve_output - estimate_tokens(system) - estimate_tokens(user)
    if budget < 0:
        raise ValueError("system prompt and user message alone exceed the window")
    kept: list[str] = []
    for turn in reversed(history):              # newest first
        cost = estimate_tokens(turn)
        if cost > budget:
            break
        kept.append(turn)
        budget -= cost
    return list(reversed(kept))                 # restore original order

history = ["x" * 4_000, "y" * 8_000, "z" * 2_000]   # about 1,000, 2,000, 500 tokens
print([len(t) for t in fit_history("s" * 2_000, history, "u" * 400,
                                   window=4_600, reserve_output=1_000)])
# [8000, 2000]: the oldest turn no longer fits and is dropped
```

### Bigger is not automatically better

A larger window lets you send more, but it does not mean the model uses all of it equally well. Liu and colleagues (2023) found that, in their tests, models answered questions more accurately when the relevant passage was near the start or end of a long context than when it was in the middle. Newer models may do better, but the lesson holds: put the most important instructions and evidence where they are easy to find, send what is relevant rather than everything, and test with your real lengths. Every extra token also adds cost and latency on every call.

## Worked example

Back to the contract summariser. Assumptions, all illustrative:

- The current model's window is 32,000 tokens.
- Instructions take 800 tokens. Each summary should be at most 1,500 tokens.
- The contract is 60 pages × 500 words = 30,000 words. At about 1.33 tokens per word that is about **40,000 tokens**.
- Hypothetical prices: $3.00 per million input tokens and $15.00 per million output tokens.

**Step 1: check the fit.** 800 + 40,000 + 1,500 = 42,300 tokens, which is more than 32,000. A single call will not work.

**Step 2: plan chunks.** Split the contract on section headings into 4 chunks of about 10,000 tokens each. Each chunk call needs 800 + 10,000 input tokens and returns a partial summary of up to 500 tokens: 11,300 in total, well inside the window, with room to spare for a long section.

**Step 3: plan the combine step.** One more call takes the instructions plus 4 partial summaries: 800 + 4 × 500 = 2,800 input tokens, and writes the final 1,500-token summary.

```mermaid
flowchart LR
    C["Contract, 40k tokens"] --> S1["Chunk 1"]
    C --> S2["Chunk 2"]
    C --> S3["Chunk 3"]
    C --> S4["Chunk 4"]
    S1 --> P["4 partial summaries"]
    S2 --> P
    S3 --> P
    S4 --> P
    P --> F["Final summary"]
```

Notice that the four chunk calls are independent, so they can run in parallel; only the combine step waits for all of them.

**Step 4: count total tokens.**

- Input: 4 × 10,800 + 2,800 = 46,000 tokens.
- Output: 4 × 500 + 1,500 = 3,500 tokens.

**Step 5: estimate cost.**

- Input: 46,000 / 1,000,000 × $3.00 = $0.138.
- Output: 3,500 / 1,000,000 × $15.00 = $0.0525.
- Total: about **$0.19 per contract**.

**Step 6: compare with a larger-window model.** If a model with a 64,000-token window had the same hypothetical prices, one call would use 40,800 input tokens and 1,500 output tokens: $0.122 + $0.0225 = about $0.145. It is cheaper and keeps cross-references between sections, but it fails again for a 150-page contract. A reasonable design uses one call when the document fits and falls back to chunking when it does not, decided by an exact token count before the call.

**Step 7: check the multilingual case.** Measure a translated contract with the real tokenizer. If it needs, say, 1.8 times as many tokens (an illustrative figure), the same document becomes 72,000 tokens and moves into the chunked path even on the larger model. Plan chunk sizes from measured counts per language, not from the English rule of thumb.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Send everything | Simple; model sees all context | High cost and latency; can exceed window; key facts get buried | Inputs are small and bounded |
| Trim oldest history | Cheap and predictable | Forgets early details | Long chats where recent turns matter most |
| Summarise old history | Keeps key facts in fewer tokens | An extra call; summaries lose detail | Long sessions with facts set early |
| Retrieve top passages | Small prompts, relevant content | Retrieval can miss the answer | Large document sets (module 3) |
| Chunk, map, reduce | Handles any length | More calls, latency, lost cross-references | Long single documents |
| Larger-window model | Fewer moving parts | Higher cost per call; quality can drop in the middle | Documents just over the limit |

Failure modes to plan for:

- **Silent truncation.** Some libraries or your own code cut text to fit without telling anyone, and the model answers from half a document. Count first, and log when you trim.
- **Output starved by input.** A huge input leaves too little room, and the reply stops mid-sentence. Reserve output tokens explicitly and check the stop reason (lesson 04).
- **Budget drift.** System prompts and tool lists grow over months. Track fixed-line token counts per release.
- **Wrong tokenizer.** Estimating with one model's tokenizer and calling another gives wrong counts near the limit. Count with the model you call, and keep a margin.

## Common mistakes

- **Counting words or characters instead of tokens:** limits and prices are in tokens, so estimates drift, especially for code and other languages. Count with the model's tokenizer or read the usage numbers the API returns.
- **Forgetting the output in the budget:** input that fills the window leaves no room to answer. Subtract your maximum output tokens before you add data.
- **Letting history grow forever:** the request works for twenty turns and then fails. Trim or summarise history against an explicit budget every turn.
- **Assuming a bigger window solves it:** cost and latency grow with every token, and models can miss facts buried in a long context. Send what is relevant and place key content where it is easy to find.
- **Using the English rule of thumb for every language:** some languages need several times more tokens. Measure each language you support.
- **Asking the model to do exact character or digit work:** tokens hide individual letters and split numbers. Do counting and arithmetic in code.

## In an interview

Tokens come up in cost estimates ("What does this feature cost at 1 million requests a day?") and in design questions about long inputs ("How do you summarise a 500-page document?" or "How do you keep a long chat within limits?").

A strong answer defines a token as a subword unit from a fixed vocabulary, gives a rough conversion with its assumption (about 1.3 tokens per English word), says you would measure with the real tokenizer, and budgets the window explicitly: fixed instructions, variable history and retrieval, and an output reserve. It then picks a strategy for overflow and states its cost.

Likely follow-ups:

- **"Why do models struggle to count letters in a word?"** The model sees subword tokens, not letters, so the letters inside a token are not directly visible to it.
- **"Why might a Thai or Hindi user cost more than an English user?"** Tokenizers trained mostly on English learn fewer merged pieces for other scripts, so the same meaning needs more tokens. Measure per language.
- **"The window is 128,000 tokens. Why not send the whole knowledge base?"** It would not fit for most knowledge bases, every call would pay for every token, latency would rise, and relevant facts in the middle can be missed. Retrieve the relevant parts instead.

## Practice

1. Your system prompt is 1,200 tokens, tool definitions are 1,800, you reserve 2,000 for output, and the window is 16,000 tokens. Each conversation turn (user plus assistant) averages 400 tokens, and you also add 3 retrieved passages of 900 tokens each. How many past turns can you keep?

> [!TIP]
> **Answer:** Fixed lines: 1,200 + 1,800 + 2,000 + 3 × 900 = 7,700 tokens. Also budget for the new user message, say 200 tokens, which leaves 16,000 − 7,900 = 8,100 tokens for history. 8,100 / 400 = 20.25, so keep the newest 20 turns.

2. Continue the toy BPE example. After the three merges, the next most frequent pairs in the training words are `ban,ana`, `ban,d` and `d,ana`, each seen once. If merge 4 is `ban,ana`, how is "banana" tokenized, and how is "bandana"?

> [!TIP]
> **Answer:** "banana" becomes one token, `banana`. "bandana" is unchanged at `ban`, `d`, `ana`, because the new rule only joins `ban` directly followed by `ana`.

3. A feature sends 2,500 input tokens per request and receives 300 output tokens. You move users to a language that needs 1.6 times as many tokens for the same content, for both input and output. At hypothetical prices of $1.00 per million input and $4.00 per million output tokens, what is the cost per 10,000 requests before and after?

> [!TIP]
> **Answer:** Before: 25,000,000 input tokens × $1.00/M = $25.00, plus 3,000,000 output tokens × $4.00/M = $12.00, total $37.00. After: 40,000,000 × $1.00/M = $40.00, plus 4,800,000 × $4.00/M = $19.20, total $59.20, which is 1.6 times as much.

## Recap

- Models read and write token IDs from a fixed vocabulary; a tokenizer converts text both ways.
- BPE learns merges of frequent adjacent pairs; common text becomes few tokens and rare text many.
- Byte-level BPE starts from the 256 byte values, so any text can be encoded.
- For English prose, plan on about 4 characters or three quarters of a word per token, then measure with the real tokenizer; code, data and other languages differ.
- The context window holds input and output together; reserve output tokens before adding data.
- Budget fixed lines (instructions, tools) and variable lines (history, retrieval, user input) explicitly every call.
- When it does not fit: trim history, retrieve less, chunk with map and reduce, or use a larger window, each with its own cost.

## Further reading

- [Neural Machine Translation of Rare Words with Subword Units (Sennrich et al.)](https://arxiv.org/abs/1508.07909): the paper that brought byte-pair encoding to neural language processing.
- [SentencePiece (Kudo and Richardson)](https://arxiv.org/abs/1808.06226): a language-independent tokenizer library that supports BPE and the Unigram method.
- [Language Model Tokenizers Introduce Unfairness Between Languages (Petrov et al.)](https://arxiv.org/abs/2305.15425): measures how token counts for the same content differ across languages.
- [Lost in the Middle (Liu et al.)](https://arxiv.org/abs/2307.03172): how answer quality depends on where relevant information sits in a long context.
- [tiktoken](https://github.com/openai/tiktoken): an open-source BPE tokenizer you can use to count tokens for one family of models.
- [Hugging Face Tokenizers documentation](https://huggingface.co/docs/tokenizers/index): how BPE, WordPiece and Unigram tokenizers are built and used.
