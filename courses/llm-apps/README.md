# Build LLM Apps: From API Call to Production Agent

Design, build, evaluate and ship applications on top of large language models.

This is the companion classroom for the StackShade series on building with language models. It takes you from "what happens when I call a model API?" to shipping a deployed LLM feature with guardrails, tracing, cost limits and an eval suite that runs on every change. Every lesson starts from a concrete problem, builds a mental model, shows the mechanism, works through real numbers, and ends with the trade-offs and failure modes that matter in production and in interviews.

The course is provider-neutral. It teaches ideas that hold across vendors and model generations: tokens, sampling, schemas, evals, retrieval, tool calling, budgets and observability. It does not teach one vendor's SDK, and it does not name specific model versions or quote real prices, because both change every few months. Where a lesson needs numbers, it uses hypothetical prices and says so. You can follow every part with any provider's API or with a model you run yourself on a local runtime.

## Who this course is for

- Developers who can write small programs and want to build real features on top of language models.
- Backend and full-stack engineers moving into AI engineering.
- Students preparing for AI engineering interviews.

You should be comfortable writing small programs in Python or another language, and know basic HTTP and JSON. You do not need a machine learning background. The labs need Python 3.10 or newer and nothing else. The projects need access to a model: an API key from any provider, or a local runtime on your own machine.

By the end you will be able to:

- call model APIs reliably and predict their cost and latency;
- write prompts and schemas that give consistent, checkable output;
- measure quality with eval sets instead of guessing;
- build retrieval-augmented generation that cites its sources;
- build tool-using agents with budgets, permissions and traces;
- secure, monitor and operate LLM features in production;
- choose, run and serve models, and know when fine-tuning pays off.

## How the course is organised

The course has six modules and 30 lessons, about 36 hours of lessons, case studies, labs and checkpoints. The four projects add about 64 hours of building. Each module ends with a checkpoint. Around the lessons sit four kinds of practice:

| Type | What it is | Where |
|---|---|---|
| Lesson | A 2,500–3,500 word article, a slide deck and a short quiz | `lessons/NN-slug/` |
| Case study | A full design of a common kind of LLM system, in interview order, with a slide deck | `case-studies/NN-slug/` |
| Lab | A small Python program that makes one concept measurable, plus "break it" experiments | `labs/NN-slug/` |
| Project | A multi-day build with milestones, an eval suite and a rubric | `projects/<slug>/` |
| Checkpoint | 10–12 questions across a module plus one design prompt with a rubric | `checkpoints/` |

The [glossary](glossary.json) defines the course's key terms and names the lesson that teaches each one.

```mermaid
flowchart LR
    A["Lesson article"] --> B["Quiz"]
    B --> C["Lab"]
    C --> D["Case study"]
    D --> E["Checkpoint"]
    E --> F["Project"]
```

A typical path through one topic: read the lesson, take its quiz, run the lab that measures it, then see it used inside a complete case study. Checkpoints close each module, and projects tie several modules together into something you can run and show.

## Modules and lessons

### Module 1: How LLMs behave

What a language model is from an app builder's view: tokens, sampling, the API, and the cost and latency maths.

| # | Lesson | What you learn |
|---|---|---|
| 1 | [What an LLM app is](lessons/01-what-an-llm-app-is/index.md) | How an LLM app differs from ordinary software: a probabilistic component inside a deterministic system. |
| 2 | [Tokens and context windows](lessons/02-tokens-and-context-windows/index.md) | How text becomes tokens, why token counts drive cost and limits, and how to budget a context window. |
| 3 | [How generation works](lessons/03-how-generation-works/index.md) | Next-token prediction, logits, temperature, top-p, stop sequences and why outputs vary. |
| 4 | [Calling a model API](lessons/04-calling-a-model-api/index.md) | Messages and roles, system prompts, streaming, errors, rate limits and safe retries. |
| 5 | [Cost and latency](lessons/05-cost-and-latency/index.md) | Time to first token, output speed, per-token pricing, prompt caching and batching, with worked numbers. |

Checkpoint: [`checkpoint-01`](checkpoints/checkpoint-01.json)

### Module 2: Prompting, structured output and evaluation

Write prompts that hold up, get reliable structured output, and measure quality instead of guessing.

| # | Lesson | What you learn |
|---|---|---|
| 6 | [Prompt design fundamentals](lessons/06-prompt-design-fundamentals/index.md) | Clear instructions, context, examples, delimiters and templates that make behaviour predictable. |
| 7 | [Structured output](lessons/07-structured-output/index.md) | JSON schemas, constrained decoding, validation, repair loops and extraction. |
| 8 | [Reasoning and task decomposition](lessons/08-reasoning-and-decomposition/index.md) | Step-by-step reasoning, reasoning models, prompt chaining and routing. |
| 9 | [Evaluating LLM output](lessons/09-evaluating-llm-output/index.md) | Eval datasets, code-based checks, LLM-as-judge and human review. |
| 10 | [Eval-driven iteration](lessons/10-eval-driven-iteration/index.md) | Regression tests for prompts, versioning, comparing variants and shipping changes safely. |

Checkpoint: [`checkpoint-02`](checkpoints/checkpoint-02.json)

### Module 3: Retrieval-augmented generation

Give the model the right knowledge at the right time: embeddings, chunking, search, reranking and RAG evaluation.

| # | Lesson | What you learn |
|---|---|---|
| 11 | [Embeddings and similarity](lessons/11-embeddings-and-similarity/index.md) | What embedding vectors capture, cosine similarity, and what embeddings get wrong. |
| 12 | [Chunking and ingestion](lessons/12-chunking-and-ingestion/index.md) | Parsing documents, chunk size and overlap, metadata, and keeping an index fresh. |
| 13 | [Vector search and indexes](lessons/13-vector-search-and-indexes/index.md) | Exact versus approximate nearest neighbour search, HNSW, IVF, quantization and vector databases. |
| 14 | [Hybrid search and reranking](lessons/14-hybrid-search-and-reranking/index.md) | Keyword search with BM25, combining results with reciprocal rank fusion, and cross-encoder reranking. |
| 15 | [Building and evaluating RAG](lessons/15-building-and-evaluating-rag/index.md) | Grounded answers with citations, query rewriting, and measuring retrieval and answer quality separately. |

Checkpoint: [`checkpoint-03`](checkpoints/checkpoint-03.json)

### Module 4: Tools and agents

Let models take actions: tool calling, the agent loop, MCP, context management and multi-step workflows.

| # | Lesson | What you learn |
|---|---|---|
| 16 | [Tool calling](lessons/16-tool-calling/index.md) | How models request tool calls, how to describe tools, and how to execute them safely. |
| 17 | [The agent loop](lessons/17-the-agent-loop/index.md) | Observe, decide, act, repeat: stop conditions, step budgets and failure handling. |
| 18 | [The Model Context Protocol](lessons/18-model-context-protocol/index.md) | MCP hosts, clients and servers, tools, resources and prompts, transports and trust. |
| 19 | [Context engineering and memory](lessons/19-context-engineering-and-memory/index.md) | What goes in the context window each turn: history, summaries, retrieved memory and compaction. |
| 20 | [Workflows and multi-agent systems](lessons/20-workflows-and-multi-agent-systems/index.md) | Fixed workflows versus agents, orchestrator-worker, parallel fan-out and when not to use agents. |

Checkpoint: [`checkpoint-04`](checkpoints/checkpoint-04.json)

### Module 5: Production

Run LLM features for real users: streaming UX, reliability, security, guardrails and observability.

| # | Lesson | What you learn |
|---|---|---|
| 21 | [Streaming and UX](lessons/21-streaming-and-ux/index.md) | Server-sent events, partial rendering, cancellation and designing for slow, fallible output. |
| 22 | [Caching, rate limits and fallbacks](lessons/22-caching-rate-limits-and-fallbacks/index.md) | Prompt caching, response and semantic caches, quotas, retries and model fallbacks behind a gateway. |
| 23 | [Prompt injection and security](lessons/23-prompt-injection-and-security/index.md) | Direct and indirect injection, data exfiltration, excessive agency and layered defences. |
| 24 | [Guardrails, safety and privacy](lessons/24-guardrails-safety-and-privacy/index.md) | Input and output checks, moderation, PII handling, data retention and policy. |
| 25 | [Observability and feedback](lessons/25-observability-and-feedback/index.md) | Tracing LLM calls, cost and quality dashboards, online evals and user feedback loops. |

Checkpoint: [`checkpoint-05`](checkpoints/checkpoint-05.json)

### Module 6: Models, serving and shipping

Choose and run models, decide when to fine-tune, and ship a feature end to end.

| # | Lesson | What you learn |
|---|---|---|
| 26 | [Choosing a model](lessons/26-choosing-a-model/index.md) | Capability, cost, latency, context, licensing and reading benchmarks with care. |
| 27 | [Running models locally](lessons/27-running-models-locally/index.md) | Local runtimes, quantization formats and memory maths for laptops and single GPUs. |
| 28 | [Serving models at scale](lessons/28-serving-models-at-scale/index.md) | KV cache, continuous batching, paged attention, throughput versus latency, and GPU sizing. |
| 29 | [Fine-tuning and adaptation](lessons/29-fine-tuning-and-adaptation/index.md) | Prompting versus RAG versus fine-tuning, LoRA, distillation and preference tuning. |
| 30 | [Shipping an LLM feature](lessons/30-shipping-an-llm-feature/index.md) | An end-to-end design review: requirements, architecture, evals, launch, rollout and iteration. |

Checkpoint: [`checkpoint-06`](checkpoints/checkpoint-06.json)

## Case studies

| # | Case study | Level | Take it after |
|---|---|---|---|
| 01 | [Design a meeting notes summarizer](case-studies/01-meeting-summarizer/index.md) | Beginner | Lesson 7: Structured output |
| 02 | [Design an invoice extraction pipeline](case-studies/02-invoice-extraction-pipeline/index.md) | Beginner | Lesson 9: Evaluating LLM output |
| 03 | [Design an LLM content moderation system](case-studies/03-content-moderation-classifier/index.md) | Intermediate | Lesson 10: Eval-driven iteration |
| 04 | [Design semantic product search](case-studies/04-semantic-product-search/index.md) | Intermediate | Lesson 14: Hybrid search and reranking |
| 05 | [Design a documentation Q&A assistant](case-studies/05-docs-qa-assistant/index.md) | Intermediate | Lesson 15: Building and evaluating RAG |
| 06 | [Design a code search assistant](case-studies/06-code-search-assistant/index.md) | Intermediate | Lesson 15: Building and evaluating RAG |
| 07 | [Design a text-to-SQL analytics assistant](case-studies/07-text-to-sql-assistant/index.md) | Advanced | Lesson 17: The agent loop |
| 08 | [Design a customer support agent](case-studies/08-customer-support-agent/index.md) | Advanced | Lesson 20: Workflows and multi-agent systems |
| 09 | [Design a deep research agent](case-studies/09-research-agent/index.md) | Advanced | Lesson 20: Workflows and multi-agent systems |
| 10 | [Design a real-time voice assistant](case-studies/10-voice-assistant/index.md) | Advanced | Lesson 21: Streaming and UX |
| 11 | [Design a coding agent](case-studies/11-coding-agent/index.md) | Advanced | Lesson 24: Guardrails, safety and privacy |
| 12 | [Design an LLM gateway for a company](case-studies/12-llm-gateway/index.md) | Advanced | Lesson 25: Observability and feedback |

## Labs

| # | Lab | Take it after |
|---|---|---|
| 01 | [Train a tiny BPE tokenizer](labs/01-bpe-tokenizer/README.md) | Lesson 2: Tokens and context windows |
| 02 | [Sampling playground](labs/02-sampling-playground/README.md) | Lesson 3: How generation works |
| 03 | [Cost and latency calculator](labs/03-cost-latency-calculator/README.md) | Lesson 5: Cost and latency |
| 04 | [Validate and repair structured output](labs/04-structured-output-repair/README.md) | Lesson 7: Structured output |
| 05 | [Build an eval harness](labs/05-eval-harness/README.md) | Lesson 9: Evaluating LLM output |
| 06 | [Vector search from scratch](labs/06-vector-search-from-scratch/README.md) | Lesson 13: Vector search and indexes |
| 07 | [Hybrid search with BM25 and RRF](labs/07-hybrid-search-rrf/README.md) | Lesson 14: Hybrid search and reranking |
| 08 | [Build an agent loop](labs/08-agent-loop/README.md) | Lesson 17: The agent loop |
| 09 | [Defend against prompt injection](labs/09-prompt-injection-defense/README.md) | Lesson 23: Prompt injection and security |
| 10 | [KV cache and serving maths](labs/10-kv-cache-and-serving-math/README.md) | Lesson 28: Serving models at scale |

## Projects

| Project | Level | Take it after |
|---|---|---|
| [Build a CLI assistant with an eval suite](projects/cli-assistant-with-evals/README.md) | Foundation | Lesson 10: Eval-driven iteration |
| [Build a RAG documentation assistant](projects/rag-docs-assistant/README.md) | Intermediate | Lesson 15: Building and evaluating RAG |
| [Build a tool-using agent](projects/tool-using-agent/README.md) | Advanced | Lesson 20: Workflows and multi-agent systems |
| [Ship a production LLM service](projects/production-llm-service/README.md) | Capstone | Lesson 30: Shipping an LLM feature |

## How to use each part

### Lessons

Each lesson follows the same order: why it matters, a mental model, two to five topic sections, a worked example, a trade-offs table, common mistakes, an interview section, practice exercises with hidden answers, a recap and further reading. Read the mental model first even if you know the topic; later sections build on it. Many lessons include step-by-step animations that show a process changing over time, such as tokens being sampled or an agent stepping through its loop; the same information is always in the text. Try each practice exercise before you open its answer. Then take the quiz in `quiz.json`; every answer has an explanation, so a wrong answer is still useful.

Code in the lessons is written to be provider-neutral. Where it calls a model, put a thin adapter between your code and the provider or local runtime you use; lesson 4 explains how to wrap a provider behind a small, testable interface.

### Case studies

Case studies follow the order of a real design interview: problem, requirements, estimates, API, data model, high-level design, deep dives, bottlenecks, trade-offs, evolution at 10× and 100×, and a timed 45-minute walkthrough. For LLM systems, the estimates include tokens per request, cost per request under hypothetical prices, and latency split into time to first token and generation time. Before reading one, give yourself 30 minutes to sketch your own design from the problem statement alone. Then compare: the differences teach more than the reading.

### Labs

Labs are short Python programs that use only the standard library and run in seconds. Where a lab needs a model, it uses a simulated or scripted one, so no API key is needed. Each README lists exact commands with the output they produce, then "break it" experiments that use command-line flags to show a failure mode, then questions with solution notes.

```bash
cd courses/llm-apps/labs/03-cost-latency-calculator
python3 calc.py --help
```

Predict the result before you run each command. Changing one flag at a time and writing down what moved is the point of the lab.

### Projects

Projects are larger: 10 to 24 hours each. Each has a brief, a provider-neutral architecture, requirements, milestones with time estimates, deliverables and a rubric table you can use to grade yourself or a peer. Every project includes an eval suite, and every rubric gives evals real weight, because an LLM feature without evals cannot be safely changed. You may use any provider's API or a local runtime for all of them.

The four projects build on each other: a CLI assistant whose eval suite gates prompt changes, a RAG assistant with separate retrieval and answer evals, a tool-using agent with budgets, approvals and traces, and a capstone that deploys a service with guardrails, tracing, cost limits, an eval suite in CI and a written launch review. The capstone can extend any of the first three.

### Checkpoints

Take the checkpoint at the end of each module. Score the multiple-choice part, then spend 30–45 minutes on the design prompt and grade it against its rubric. If you miss several questions on one lesson, reread its mental model and worked example.

## Presenting the slides

Every lesson and case study has a `slides.md` deck written for recording or teaching live. Slides are separated by `---` lines. Each slide begins with a layout directive such as `<!-- layout: diagram -->`, and its speaker notes follow a `???` line at the end of the slide. Lesson decks have 15–19 slides and case-study decks 12–16, which fits a 10–20 minute video. Every deck includes `anim` slides that step through a process one frame at a time.

- **In the browser:** the course website renders each deck in a presenter view with the layouts applied, the animations playable and the notes shown to the presenter only. Open any lesson on https://stack-shade.github.io/courses/llm-apps/ and choose **Slides**; press `?` for the keyboard shortcuts.
- **As PowerPoint:** the site build generates a `.pptx` from each `slides.md`. An animation becomes an image of its final frame, and its step captions are added to the speaker notes. Generated files are build artifacts and are not committed.
- **Without tooling:** `slides.md` is plain Markdown. You can present from any Markdown viewer and read the notes from the `???` sections. Animation slides show as JSON in that case; the notes still describe each step.

Tips for presenting: the notes are written as what you say, so read them aloud once before recording. Diagram and animation slides carry the explanation, so slow down on them and let each animation step finish before you move on. Quiz slides mark the right option with `(correct)`; pause before revealing it.

## Contributing and checking content

The file format is defined in [the content format](../../shared/standards/content-format.md), and animations follow [the animation format](../../shared/standards/animations.md). `course.json` is the single source of truth for slugs, titles and order. Because this course covers a field that moves fast, keep content provider-neutral: no specific model versions, no real prices, and hypothetical prices labelled as hypothetical. Before submitting a change, run the validator from the repository root:

```bash
python3 scripts/validate-content.py --course llm-apps
```

It reports missing files as warnings and structural problems in existing files as errors. It also checks that every `anim` block is valid JSON with a known type.
