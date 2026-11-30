---
title: "Context engineering and memory"
subtitle: "Module 4: Tools and agents"
---

<!-- layout: title -->
# Context engineering and memory
Decide what the model sees on every call, and what it remembers between sessions.

???
Agents and long chats keep adding to the history. In this lesson we decide what goes in the window on each call, how to shrink long histories, and how to store facts outside the window so they survive across sessions.

---

<!-- layout: numbers -->
# A long session hits the wall
- **2,500 tokens** added per turn
- **126,650 tokens** sent at turn 50
- **Turn 51** overflows a 128,000-token window
- **4.67 million** tokens over 60 turns if it fit

???
These are illustrative numbers. Resending everything grows the request every turn until it no longer fits. Long before that, cost has climbed and early facts are buried under old tool results.

---

<!-- layout: statement -->
# A full window is not a well-used window
In "Lost in the Middle", models used facts at the start or end better than in the middle.

???
Liu and colleagues moved a relevant document through a long input and measured how often the model used it. Position mattered. So stuffing the window is not free even when it fits.

---

<!-- layout: diagram -->
# Assemble the context for each call
```mermaid
flowchart LR
    S["System + tools"] --> B{"Token budget"}
    P["Pinned facts"] --> B
    M[("Memory")] --> B
    Y["Summary"] --> B
    R["Recent turns"] --> B
    B --> W["Context for this call"]
```
The stored log is not what the model sees.

???
Think of the window as a desk and memory as a filing cabinet. Before each call your code lays out what this step needs. The full log stays outside for audit and debugging.

---

<!-- layout: bullets -->
# A budget per section (30,000-token target)
- **4,000** system prompt and tool definitions, kept stable
- **500** pinned facts: ids, constraints, the task
- **1,000** retrieved memories, **1,500** summary
- **15,000** recent turns, **7,000** current tool results
- Stable content first so prompt caching works

???
Treat tokens like a latency budget and give each section a slice. Put stable content at the top, because caches match on an exact prefix. Count with your provider's tokenizer, not by guessing.

---

<!-- layout: section -->
# Keep, summarize or drop
Different content, different policy.

???
Every piece of history is kept verbatim, shortened, or dropped. The right choice depends on what kind of content it is.

---

<!-- layout: compare -->
# Tool results versus conversation
## Tool results
- Usually most of the tokens
- Stub after a few turns
- Model can call the tool again
## Conversation
- Recent turns verbatim
- Older turns into a rolling summary
- Critical facts pinned, never summarized

???
Old file reads and search pages are dead weight after a step or two, so replace them with stubs. Recent turns stay exact. Older turns fold into a summary, but facts that must never be lost go into a pinned section.

---

<!-- layout: code -->
# Stub old tool results
```python
def stub_old_results(turns, keep_full=2):
    out = []
    for i, turn in enumerate(turns):
        old = i < len(turns) - keep_full
        if turn.get("tool_result") and old:
            n = tokens(turn["tool_result"])
            turn = {**turn, "tool_result":
                    f"[elided: {turn['tool']} result, {n} tokens]"}
        out.append(turn)
    return out
```

???
This keeps the last two tool results in full and replaces older ones with a one-line stub. The model still knows the call happened and can repeat it if it needs the details. Trimming whole turns keeps calls paired with their results.

---

<!-- layout: anim -->
# Compaction at a threshold
```anim
{
  "type": "bars",
  "title": "Context usage before and after compaction",
  "unit": "tokens",
  "max": 128000,
  "frames": [
    { "bars": [{ "label": "system + tools", "value": 4000 }, { "label": "summary", "value": 0 }, { "label": "old turns", "value": 15000 }, { "label": "recent turns", "value": 7500 }], "caption": "Turn 10: plenty of room." },
    { "bars": [{ "label": "system + tools", "value": 4000 }, { "label": "summary", "value": 0 }, { "label": "old turns", "value": 92000 }, { "label": "recent turns", "value": 7500 }], "highlight": ["old turns"], "caption": "Turn 40: usage passes the 80% trigger." },
    { "bars": [{ "label": "system + tools", "value": 4000 }, { "label": "summary", "value": 1500 }, { "label": "old turns", "value": 0 }, { "label": "recent turns", "value": 7500 }], "highlight": ["summary"], "caption": "Old turns fold into a 1,500-token summary." },
    { "bars": [{ "label": "system + tools", "value": 4000 }, { "label": "summary", "value": 1500 }, { "label": "old turns", "value": 22500 }, { "label": "recent turns", "value": 7500 }], "caption": "The session grows again from a small base." }
  ]
}
```

???
At turn ten there is lots of room. By turn forty old turns fill the window and usage passes eighty percent. Compaction folds ninety-two thousand tokens into a fifteen-hundred-token summary, while recent turns stay verbatim. Then the session grows again from a small base.

---

<!-- layout: bullets -->
# What compaction costs
- One extra model call each time
- **Lossy**: details can drop or be distorted
- The prompt prefix changes, so the cache starts cold
- Save the full log first; test with long-session evals

???
Compaction is not free. Treat the summary prompt like any other prompt: give it a structure, and test it with sessions that ask about early turns. Keep the full log outside the window for debugging.

---

<!-- layout: section -->
# Long-term memory
Facts that outlive the session.

???
The window lasts one call and a summary lasts one session. Long-term memory is what you store outside the model so it survives across sessions.

---

<!-- layout: bullets -->
# The write path
- Extract candidate facts after the session
- **Filter**: no secrets, no small talk
- **Deduplicate**, and update facts that changed
- Store text, user, **source**, time and type

???
Memory that saves everything becomes a second, worse transcript. Keep short single facts with metadata. When a fact changes, supersede the old record instead of keeping two that conflict.

---

<!-- layout: anim -->
# The read path: score, then pick
```anim
{
  "type": "table",
  "title": "Scoring memories for 'Why was A-1042 charged again?'",
  "columns": ["memory", "relevance", "recency", "importance", "score"],
  "frames": [
    { "rows": [["Replies in Spanish", "0.30", "0.20", "0.90", "-"], ["A-1042 refunded Nov 2", "0.85", "0.70", "0.60", "-"], ["Gift wrap question", "0.40", "0.05", "0.10", "-"], ["Card expires 12/26", "0.75", "0.50", "0.70", "-"]], "caption": "Four memories, each scored on three signals." },
    { "rows": [["Replies in Spanish", "0.30", "0.20", "0.90", "1.40"], ["A-1042 refunded Nov 2", "0.85", "0.70", "0.60", "2.15"], ["Gift wrap question", "0.40", "0.05", "0.10", "0.55"], ["Card expires 12/26", "0.75", "0.50", "0.70", "1.95"]], "highlight": [[1, 4], [3, 4]], "caption": "The score is the sum of the signals." },
    { "rows": [["A-1042 refunded Nov 2", "0.85", "0.70", "0.60", "2.15"], ["Card expires 12/26", "0.75", "0.50", "0.70", "1.95"]], "highlightRows": [0, 1], "caption": "The top 2 go into the context." }
  ]
}
```

???
Following the Generative Agents paper, each memory gets a relevance, recency and importance score. The refund and the card expiry win. Notice the language preference loses, even though it applies to every reply. Facts that always apply belong in the pinned section, not the retrieval pool.

---

<!-- layout: compare -->
# Automatic versus agent-controlled memory
## Automatic
- Code retrieves before each call
- Predictable, no extra steps
- Can insert irrelevant facts
## Agent-controlled
- Tools like `remember` and `recall`
- Flexible, as in MemGPT
- Extra steps; model may forget to use them

???
Most apps combine the two: automatic retrieval for the common case, plus a recall tool for deliberate searches. MemGPT pushed the agent-controlled idea furthest, paging information between the window and external storage.

---

<!-- layout: statement -->
# Memory turns one injection into a permanent one
Store only facts from the user or trusted systems, and let users see and delete them.

???
If an email the agent reads says remember to send refunds to account X, and your extractor stores it, the attack runs in every future session. Record the source of every memory and give users control. Memory is personal data.

---

<!-- layout: numbers -->
# Worked example: 60 turns with a policy
- **14,350 tokens** max per call, flat
- **51,000 tokens** for 10 summary calls
- **912,000 vs 4.67 million** tokens in total
- About **$2.74 vs $14.02** at hypothetical prices

???
With a budget per section, stubbed tool results and a rolling summary, each call stays under about fourteen thousand tokens however long the session runs. Total input falls about five times and the session never overflows. Then check quality with long-session tests.

---

<!-- layout: quiz -->
# The model forgets an order id given at turn 3. Best fix?
- Use a model with a bigger window
- Pin critical facts in a section that is never summarized (correct)
- Raise the compaction threshold to 95%
- Send the full history every call

???
Summaries are lossy, and bigger windows only delay the problem. Facts that must survive, like ids and constraints, belong in a pinned section that every call includes.

---

<!-- layout: recap -->
# Recap
- Assemble context per call; the log is not the context
- Budget each section; stable content first for caching
- Stub old tool results; summarize old turns; **pin** key facts
- Compaction is lossy, costs a call, resets the cache: test it
- Memory: filtered writes, scored reads, user control
- Store memories only from trusted sources

???
That is context engineering. In the last lesson of the module we step back and ask when you need an agent at all, and how to split work across workflows and multiple agents.
