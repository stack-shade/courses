---
title: "Design a meeting notes summarizer"
subtitle: "Case study 1: from a messy transcript to checkable notes"
---

<!-- layout: title -->
# Design a meeting notes summarizer
From a messy 45-minute transcript to notes people can trust

???
Every team wants the same thing after a meeting: what did we decide, and who does what. In this case study we design a feature that writes those notes automatically within two minutes. The interesting part is not the prompt. It is making the output structured, checkable, cheap and measurable.

---

<!-- layout: bullets -->
# Requirements
- Notes in one versioned JSON schema: summary, decisions, action items
- Every item cites a transcript timestamp
- Ready within **2 minutes** of the transcript being final
- Users edit items; edits are stored as feedback
- Meetings from 5 minutes to 3 hours

???
The schema matters because the product shows action items as checkboxes and syncs them to task trackers. Citations matter because users act on these items, so they must be able to check them. The length range tells us early that one prompt will not fit every meeting.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **9,000 tokens** per 45-minute transcript
- **14,000 in, 3,000 out** tokens per meeting over 4 calls
- **~$62,000/month** on a small model, hypothetical prices
- **~$620,000/month** if everything used a frontier model

???
Two hundred thousand meetings a day at about nine thousand tokens each. With hypothetical prices, the cheapest and most expensive model choices differ by ten times. That is why model choice is made per step and backed by measurements, not picked once by habit.

---

<!-- layout: code -->
# The service's own API
```http
POST /v1/meetings/{meeting_id}/notes
Idempotency-Key: 7f3c1a52-...
-> 202 { "notes_id": "nt_81b2", "status": "queued" }

GET /v1/notes/nt_81b2
-> { "status": "ready", "schema_version": 3,
     "action_items": [{ "task": "Draft release notes",
       "owner": "Priya", "evidence_ms": 1210000 }] }

Webhook: notes.ready | notes.failed
```

???
Generation is slow, so the API is asynchronous: create a job, then poll or wait for a webhook. The idempotency key stops a retried request from paying for a second job. Note the evidence timestamp on every action item.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  T["Transcript final"] --> Q["Queue"]
  Q --> W["Worker"]
  W --> M["Model API"]
  W --> V["Validator"]
  V --> S[("Notes store")]
  S --> N["Notifier"]
```
A fixed pipeline with four model calls, not an agent

???
The transcription service enqueues a job. A worker chunks the transcript, calls the model, validates and stores the result. There is no loop and no vector database. A fixed pipeline is cheaper and much easier to test than an open-ended agent.

---

<!-- layout: anim -->
# Map-reduce over one meeting
```anim
{
  "type": "graph",
  "title": "Map-reduce over a 45-minute meeting",
  "nodes": [
    { "id": "t", "label": "Transcript 9k", "col": 0, "row": 2 },
    { "id": "c1", "label": "Chunk 1", "col": 1, "row": 1 },
    { "id": "c2", "label": "Chunk 2", "col": 1, "row": 2 },
    { "id": "c3", "label": "Chunk 3", "col": 1, "row": 3 },
    { "id": "r", "label": "Reduce", "col": 3, "row": 2 },
    { "id": "v", "label": "Validator", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "t", "to": "c1" }, { "from": "t", "to": "c2" }, { "from": "t", "to": "c3" },
    { "from": "c1", "to": "r", "label": "map" }, { "from": "c2", "to": "r", "label": "map" }, { "from": "c3", "to": "r", "label": "map" },
    { "from": "r", "to": "v" }
  ],
  "frames": [
    { "active": ["t"], "caption": "Start with a 9,000-token transcript of speaker turns." },
    { "active": ["c1", "c2", "c3"], "edges": [["t", "c1"], ["t", "c2"], ["t", "c3"]], "caption": "Cut into three chunks on turn boundaries, with 200 tokens of overlap." },
    { "active": ["r"], "edges": [["c1", "r"], ["c2", "r"], ["c3", "r"]], "status": { "r": "8 items" }, "caption": "Parallel map calls return partial notes; reduce merges and deduplicates." },
    { "active": ["v"], "edges": [["r", "v"]], "status": { "v": "valid" }, "caption": "The validator checks schema and evidence before storing." }
  ]
}
```

???
First the transcript. Then three chunks, cut on speaker turns with a little overlap so a commitment across a boundary stays whole. Each chunk goes to its own map call in parallel. The reduce call sees only the partial notes, merges them and drops duplicates from the overlap. Finally the validator decides whether we store it.

---

<!-- layout: compare -->
# One call or map-reduce?
## One long call
- Simplest to build
- Misses items in the middle of long inputs
- Slow when output is long
- Breaks on very long meetings
## Map-reduce
- Bounded size per call
- Parallel, so faster
- Duplicates at overlaps to merge
- Reduce can drop detail

???
For short meetings, one call is fine and the worker uses it. For long meetings, attention is uneven across long inputs and generation time grows with output length. Map-reduce bounds every call. The cost is a deduplication step and the risk that the merge loses detail, which the eval set must watch.

---

<!-- layout: code -->
# Validate meaning, not just JSON
```python
def validate_notes(raw, segment_starts):
    try:
        notes = json.loads(raw)
    except json.JSONDecodeError as exc:
        return [f"not JSON: {exc.msg}"]
    problems = []
    for i, item in enumerate(notes.get("action_items") or []):
        if item.get("evidence_ms") not in segment_starts:
            problems.append(f"action_items[{i}] cites unknown timestamp")
    return problems
```

???
Parsing is only the first check. Each action item must cite a segment that exists, and its owner must be on the attendee list. If validation fails, we make exactly one repair call with the problem list. A second failure fails the job, which also caps cost.

---

<!-- layout: bullets -->
# Grounding every item
- Schema requires **evidence_ms** for each decision and item
- Cheap check: timestamp exists, key words appear nearby
- Owners must come from the **attendee list**
- Sampled judge marks items supported or not, offline
- UI links each item to the recording

???
Invented action items are the failure users mind most. Asking for evidence makes the model point at something. Cheap deterministic checks catch many invented items, and an offline judge on a sample measures the rest. The click-through link turns every user correction into a label.

---

<!-- layout: diagram -->
# Evaluation plan
```mermaid
flowchart LR
  P["Prompt or model change"] --> G["Golden set"]
  G --> D{"Targets met?"}
  D -->|yes| C["Canary"]
  D -->|no| X["Block"]
  C --> O["Edit and delete rates"]
  O --> G
```
Recall 0.90, precision 0.85, unsupported under 2%

???
Three hundred labelled transcripts across lengths, languages and meeting types. Every prompt, schema or model change runs them, and ships only if recall, precision, unsupported rate and owner accuracy hold. In production, the rate at which users delete items is the clearest alarm. Bad production cases become new golden cases.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- **Hallucination**: suggestions listed as commitments
- **Schema drift**: a model update changes dates or fields
- **Injection**: someone says instructions out loud in the meeting
- **Cost blow-up**: a 14-hour recording or a retry loop
- **Rate limits**: 80 calls per second at the top of the hour

???
Each of these has a specific defence. A definition of commitment plus evidence for hallucination. Strict validation and the golden set on every model change for drift. Transcript-as-data and no automatic actions for injection. A token cap per job and one repair call for cost. A queue with backoff for rate limits.

---

<!-- layout: quiz -->
# Users delete 9% of action items after a release, up from 5%. First move?
- Switch to a larger model straight away
- Raise the reduce step's temperature
- Compare traces by prompt and model version, then rerun the golden set (correct)
- Remove the evidence check to reduce failures

???
Every notes row records its prompt version and model ID, so you can split the regression by change. Then rerun the golden set to see which metric moved. Switching models blindly can make it worse, and removing checks hides the problem.

---

<!-- layout: statement -->
# Build the single-call baseline and the golden set first
Every later choice is a measured change against them

???
In an interview, and in real life, start with the simplest thing that works and a way to measure it. Map-reduce, model mixing and repair loops are all improvements you justify with numbers from the golden set.

---

<!-- layout: recap -->
# Recap
- Async job API, immutable notes, versioned prompts and schema
- Map-reduce with turn-aligned overlapping chunks for long meetings
- Validate meaning: evidence timestamps and known owners
- Golden set with recall, precision and unsupported rate gates releases
- Cap tokens and retries to stop cost blow-ups

???
The design is a fixed pipeline wrapped in checks. Structure comes from the schema, trust from evidence, safety from treating the transcript as data, and confidence from the eval set. That pattern repeats in every case study that follows.
