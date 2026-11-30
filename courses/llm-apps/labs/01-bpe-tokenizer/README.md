---
title: "Train a tiny BPE tokenizer"
slug: "01-bpe-tokenizer"
number: 1
afterLesson: "02-tokens-and-context-windows"
summary: "Train byte-pair encoding on a small corpus, tokenize text in several languages and see why token counts differ."
estimatedMinutes: 30
status: "review"
---

## Goal

A model never sees letters or words. It sees token ids, and the tokenizer decides how text becomes ids. Token counts drive your bill, your latency and how much fits in the context window, so it pays to know where they come from. In this lab you will:

- train a byte-level **byte-pair encoding** (BPE) tokenizer on a small English corpus;
- watch which merges it learns first, and why;
- tokenize held-out text in English, Spanish, German, Hindi, code and numbers, and compare tokens per word;
- see why a language that is rare in the training data can cost 3 to 10 times more tokens for the same message;
- see why long numbers and IDs split into many tokens.

This lab goes with [Tokens and context windows](../../lessons/02-tokens-and-context-windows/index.md).

## Setup

Python 3.10 or newer, standard library only. No install step. Check your version with `python3 --version`.

```bash
cd courses/llm-apps/labs/01-bpe-tokenizer
python3 bpe.py --help
```

How the script works:

- The corpus is about 3 KB of short English sentences written for this lab (`--corpus mixed` adds some Spanish and Hindi). Real tokenizers train on far more text and learn tens of thousands of merges. The mechanism is the same; the numbers here are illustrative.
- Training starts from the 256 possible byte values. Each step counts every adjacent pair of tokens across the corpus, merges the most frequent pair into a new token, and repeats. After N merges the vocabulary has 256 + N tokens.
- Text is first split on spaces, and each word keeps its leading space. So `_the` (with a space) and `the` are different tokens. The output shows a space as `_`.
- Encoding applies the learned merges in the order they were learned. A byte that is only part of a multi-byte UTF-8 character prints as hex, for example `<e0>`.

```mermaid
flowchart LR
    T["Text"] --> B["UTF-8 bytes"]
    B --> P["Count adjacent pairs"]
    P --> M["Merge the top pair"]
    M -->|"repeat N times"| P
    M --> V["Vocab: 256 + N tokens"]
```

## Steps

1. **Train and compare languages.**

   ```bash
   python3 bpe.py
   ```

   ```text
   corpus=english  corpus bytes=3165  merges learned=300  vocab size=556

   sample   chars bytes tokens chars/tok tok/word
   ----------------------------------------------
   English     55    55     14      3.93     1.56
   Spanish     54    56     38      1.42     3.80
   German      69    69     48      1.44     4.80
   Hindi       47   123    123      0.38    12.30
   Code        48    48     27      1.78     6.75
   Numbers     42    42     36      1.17     6.00

   English split: T | he | _support | _tea | m | _answer | ed | _the | _cust | omer | _wit | hin | _two | _days.
   Numbers split: O | r | der | _ | 4 | 8 | 2 | 1 | 3 | 9 | 0 | 7 | _c | o | st | _ | 1 | 2 | 9 | 9 | . | 9 | 5 | _on | _ | 2 | 0 | 2 | 4 | - | 0 | 3 | - | 1 | 7 | .
   ```

   All six samples say roughly the same thing. English, the language the tokenizer was trained on, needs 1.56 tokens per word. Spanish and German reuse some English pieces but mostly fall back to short fragments. Hindi gets no merges at all: each Devanagari character is 3 bytes in UTF-8, and every byte becomes its own token. That is 123 tokens for a 47-character sentence.

   Look at the English split too. `The` at the start of the sentence has no leading space. The corpus only ever saw `_The` after a space, so it splits into `T | he`.

2. **See which merges come first.**

   ```bash
   python3 bpe.py --show-merges 10
   ```

   ```text
   first 10 merges (_ = space)
     #  pair                   new token      count
     1  _ + t                  _t               111
     2  h + e                  he                84
     3  _ + a                  _a                72
     4  i + n                  in                57
     5  o + r                  or                57
     6  _t + he                _the              57
     7  e + r                  er                51
     8  _ + s                  _s                48
     9  _ + w                  _w                39
    10  e + n                  en                36
   ```

   The first merges are the most common letter pairs in English. By merge 6 the tokenizer has built `_the`, the most common word. Frequency in the training data is the only rule.

3. **Tokenize your own text.**

   ```bash
   python3 bpe.py --encode "Tokenization of unbelievably rare words"
   ```

   ```text
   23 tokens for 39 characters (39 bytes):
   T | o | ken | iz | a | t | ion | _of | _ | un | b | e | l | i | ev | a | b | l | y | _ | r | are | _words
   ```

   Words the corpus saw (`_of`, `_words`) are one token. Words it never saw fall apart into fragments.

4. **Add other languages to the training data.**

   ```bash
   python3 bpe.py --corpus mixed
   ```

   ```text
   corpus=mixed  corpus bytes=5037  merges learned=300  vocab size=556

   sample   chars bytes tokens chars/tok tok/word
   ----------------------------------------------
   English     55    55     20      2.75     2.22
   Spanish     54    56     31      1.74     3.10
   German      69    69     45      1.53     4.50
   Hindi       47   123     44      1.07     4.40
   Code        48    48     30      1.60     7.50
   Numbers     42    42     36      1.17     6.00
   ```

   With the same vocabulary size, Hindi drops from 123 tokens to 44 and Spanish from 38 to 31. English gets worse (14 to 20), because some of the 300 merges now go to other languages. A vocabulary is a fixed budget shared by everything in the training mix.

## Break it

1. **Shrink the vocabulary.**

   ```bash
   python3 bpe.py --merges 30
   ```

   ```text
   corpus=english  corpus bytes=3165  merges learned=30  vocab size=286

   sample   chars bytes tokens chars/tok tok/word
   ----------------------------------------------
   English     55    55     36      1.53     4.00
   Spanish     54    56     47      1.15     4.70
   German      69    69     59      1.17     5.90
   Hindi       47   123    123      0.38    12.30
   Code        48    48     41      1.17    10.25
   Numbers     42    42     38      1.11     6.33
   ```

   English goes from 14 tokens to 36. A small vocabulary makes every sequence longer, so the model needs more steps and more context for the same text. A large vocabulary makes the embedding table bigger. Real tokenizers pick a size between those costs.

2. **Feed it a script it never saw.**

   ```bash
   python3 bpe.py --encode "ग्राहक ने जवाब दिया"
   python3 bpe.py --corpus mixed --encode "ग्राहक ने जवाब दिया"
   ```

   ```text
   51 tokens for 19 characters (51 bytes):
   <e0> | <a4> | <97> | <e0> | <a5> | <8d> | <e0> | <a4> | <b0> | ...

   18 tokens for 19 characters (51 bytes):
   <e0a4> | <97e0a58d> | र | <e0a4bee0a4> | <b9> | क | <20e0a4> | ...
   ```

   (Output shortened.) With the English-only tokenizer, the cost is exactly one token per byte. With Hindi in the training mix, merges form, but many tokens still cut a character in half. Byte-level BPE never fails to encode anything, but it can be very expensive.

3. **Count the digits.**

   ```bash
   python3 bpe.py --encode "Invoice 2024-000193 for 4,812.50"
   ```

   ```text
   29 tokens for 32 characters (32 bytes):
   I | n | v | o | i | c | e | _ | 2 | 0 | 2 | 4 | - | 0 | 0 | 0 | 1 | 9 | 3 | _for | _ | 4 | , | 8 | 1 | 2 | . | 5 | 0
   ```

   Every digit is its own token, because no run of digits was frequent in the corpus. IDs, phone numbers and amounts are often token-heavy, which also makes exact copying and arithmetic harder for a model.

## Questions

1. Why is `_the` learned within the first 6 merges, while `_support` takes much longer?
2. The Hindi sample is 47 characters but 123 bytes. Where does the factor of about 2.6 come from?
3. In step 4, adding Spanish and Hindi to the corpus made English worse. Why, if the vocabulary size did not change?
4. Your app serves users in English and Hindi with the same prompt template. Using the numbers from step 1, how much more does a Hindi request cost if price is per token?
5. Why can a model struggle to reverse a string or count letters in a word, even when it writes fluent text?

## Solution notes

1. BPE merges the most frequent adjacent pair at each step. `_t` and `he` are among the most common pairs in English, and `_the` is the most common word, so it forms at merge 6. `_support` needs a chain of merges (run `--show-merges 300` to see `_s + upp` at merge 102 and `_supp + ort` at merge 119). Each link appears only 6 times in this corpus, so each one has to wait until more frequent pairs are used up.
2. UTF-8 stores ASCII letters in 1 byte but Devanagari characters in 3 bytes. Spaces and some combining marks are shorter, so the average is about 2.6 bytes per character. A byte-level tokenizer with no Hindi merges pays for every byte.
3. The vocabulary is fixed at 256 + 300 tokens. Each merge spent on a Spanish or Hindi pair is one fewer merge for English. Tokenizer designers balance the training mix for this reason. The result decides which languages are cheap.
4. For the same message, English used 14 tokens and Hindi 123, so about 8.8 times more input tokens. Real tokenizers are trained on much more multilingual data and the gap is smaller, but a gap of 2 to 4 times between languages is common enough that you should measure it for your own users rather than assume.
5. The model sees tokens like `_answer` and `ed`, not letters. To reverse or count letters it has to know the spelling inside each token, which it only learns indirectly. Splitting the input into single characters (with spaces or a list) often helps.

Further reading:

- [Neural Machine Translation of Rare Words with Subword Units](https://arxiv.org/abs/1508.07909): Sennrich, Haddow and Birch (2016), the paper that brought BPE to language models.
- [Language Models are Unsupervised Multitask Learners](https://cdn.openai.com/better-language-models/language_models_are_unsupervised_multitask_learners.pdf): the GPT-2 report, which describes byte-level BPE.
- [SentencePiece](https://github.com/google/sentencepiece): a widely used open-source tokenizer library and its documentation.
