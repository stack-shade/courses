---
title: "Design a real-time voice assistant"
slug: "10-voice-assistant"
number: 10
level: "advanced"
summary: "Hold natural spoken conversations by streaming speech recognition, generation and speech synthesis inside a one-second latency budget, and stop talking the moment the user interrupts."
afterLesson: "21-streaming-and-ux"
estimatedMinutes: 45
status: "review"
sources:
  - title: "W3C: WebRTC, Real-Time Communication in Browsers"
    url: "https://www.w3.org/TR/webrtc/"
  - title: "RFC 8825: Overview: Real-Time Protocols for Browser-Based Applications"
    url: "https://www.rfc-editor.org/rfc/rfc8825"
  - title: "RFC 6716: Definition of the Opus Audio Codec"
    url: "https://www.rfc-editor.org/rfc/rfc6716"
  - title: "Radford et al.: Robust Speech Recognition via Large-Scale Weak Supervision"
    url: "https://arxiv.org/abs/2212.04356"
  - title: "Silero VAD: a pre-trained voice activity detector"
    url: "https://github.com/snakers4/silero-vad"
---

## The problem

A customer calls a support line and talks to an assistant. They ask, "Can I move my delivery to Friday?" In a text chat, a 3-second wait for the answer is fine. On a call, 3 seconds of silence feels broken. The caller says "Hello?", which the system hears as a new question, and the conversation falls apart.

People in conversation usually reply within a fraction of a second, and they interrupt each other all the time. A voice assistant has to do both: answer fast, and stop talking the moment the caller starts.

The obvious design runs three steps one after another. Record until the user stops, transcribe the whole clip, send the text to the model, wait for the full reply, synthesise all of it, then play it. With illustrative numbers: 0.8 s end-of-speech wait, 0.6 s transcription, 2.5 s for a full model reply and 1.2 s to synthesise it. That is 5 seconds of silence.

The fix is **streaming at every stage**. Audio streams in while the user talks. Recognition runs on the live stream. The model starts generating as soon as the turn ends. Speech synthesis starts on the first phrase, not the whole reply. And the system listens the whole time it speaks, so it can stop when interrupted. This is called **barge-in**.

This case study builds on [Streaming and UX](../../lessons/21-streaming-and-ux/index.md), which covers token streaming and perceived latency.

## Requirements

### Functional requirements

- Two-way spoken conversation over a phone line or an app (browser or mobile).
- Live transcription with partial results, so the system can react before the user finishes.
- Spoken replies that start before the full reply is generated.
- Barge-in: the user can interrupt; the assistant stops within a fraction of a second and responds to the new input.
- Tool calls during a conversation (look up an order, move a delivery), with spoken status if they take time.
- Hand-off to a human agent with the transcript attached.
- Transcripts stored for quality review; raw audio stored only with consent.

### Non-functional requirements

| Attribute | Target (illustrative) |
|---|---|
| Voice-to-voice latency | User stops speaking to first assistant audio: p50 ≤ 1.2 s, p95 ≤ 2.0 s |
| Barge-in reaction | Assistant audio stops within 200 ms of the user starting to speak |
| Recognition quality | Word error rate on our call audio ≤ 10%; names and numbers checked separately |
| Availability | 99.9% of sessions complete without a system-caused drop |
| Concurrency | 3,000+ simultaneous sessions at peak |

**Voice-to-voice latency** is the number that matters. Measure it from the end of the user's speech to the first sound of the reply, on the user's device, not on the server.

### Clarifying questions worth asking

- Phone, app, or both? Phone audio is narrowband and adds telephone network latency we cannot remove. We support both, through one session server.
- How long do replies need to be? We assume short: one to three sentences. Long answers belong in text.
- Which actions can the assistant take? We assume read lookups plus a few low-risk changes such as rescheduling, each confirmed aloud first.

## Estimates

All numbers are illustrative. Prices are hypothetical.

**Traffic**

- 500,000 conversations per day, average 3 minutes, about 10 user turns each.
- Conversation-minutes per day: 500,000 × 3 = 1.5 million. Average concurrency: 1.5 M / 1,440 min ≈ 1,040 sessions. Peak at 3× average: **about 3,100 concurrent sessions**.
- One turn every 18 seconds per session, so at peak: 3,100 / 18 ≈ **170 model requests/s**.

**Tokens**

- Each turn sends the system prompt (about 1,000 tokens), conversation history and tool results: about 2,500 input tokens on average. Replies are short: about 60 output tokens.
- Per conversation: 10 × 2,500 = 25,000 input tokens and 600 output tokens.
- At peak: 170 × 2,500 × 60 s ≈ **25 million input tokens per minute**. Most of that is the same system prompt prefix, so prefix caching cuts both cost and time to first token.

**Cost per conversation** (hypothetical prices)

| Component | Assumption | Cost |
|---|---|---|
| Model (small, fast) | $0.20 per M input, $0.80 per M output | about $0.005 |
| Speech recognition | $0.006 per audio minute, 3 minutes | $0.018 |
| Speech synthesis | $15 per M characters, 2,400 characters | $0.036 |
| **Total** | | **about $0.06** |

Notice that the model is the cheapest part. Speech synthesis costs most, so shorter replies save more money than a cheaper model would. At 500,000 conversations per day, the total is about $30,000 per day at these hypothetical prices.

**Bandwidth.** Opus voice at about 24 kbit/s each way is about 48 kbit/s per session. At 3,100 sessions: about 150 Mbit/s, which is small.

**Latency budget.** This is the core estimate, so it gets its own deep dive below. The short version: about 1,000 ms at p50, of which the end-of-turn wait and the model's first token take more than half.

## API

The voice assistant exposes a session API. The client first asks for a session over HTTPS, then streams audio and events over a real-time connection: WebRTC for browsers and mobile apps, or a WebSocket bridge from a telephony provider.

```http
POST /v1/voice/sessions
Authorization: Bearer <user token>
Content-Type: application/json

{ "assistant": "delivery-support", "locale": "en-GB", "transport": "webrtc", "record_audio": false }
```

```json
{
  "session_id": "vs_8812",
  "client_token": "short-lived token, 60 s",
  "connect_url": "wss://voice.example.com/v1/voice/sessions/vs_8812",
  "audio": { "codec": "opus", "sample_rate_hz": 48000 }
}
```

The short-lived token lets the client connect directly to the voice edge without holding a long-lived key.

On the real-time channel, audio travels as binary frames (20 ms each), and control travels as JSON events:

```json
{ "type": "transcript.partial", "turn": 4, "text": "can I move my deliv" }
{ "type": "transcript.final", "turn": 4, "text": "can I move my delivery to Friday", "confidence": 0.91 }
{ "type": "response.text.delta", "turn": 4, "text": "Sure, let me check Friday slots." }
{ "type": "response.audio.mark", "turn": 4, "mark": "m1", "text_offset": 32 }
{ "type": "tool.status", "turn": 4, "name": "find_delivery_slots", "state": "running" }
{ "type": "response.done", "turn": 4 }
```

From the client:

```json
{ "type": "playback.position", "turn": 4, "played_ms": 1840, "last_mark": "m1" }
{ "type": "interrupt", "turn": 4, "played_ms": 1840 }
{ "type": "session.end" }
```

`response.audio.mark` and `playback.position` connect audio to text. When the user interrupts, the server knows exactly which words they heard.

## Data model

| Entity | Key fields | Notes |
|---|---|---|
| `session` | id, user_id, assistant, locale, transport, started_at, ended_at, end_reason | One per call |
| `turn` | session_id, n, user_text, asr_confidence, assistant_text, heard_text, interrupted | `heard_text` is the part actually played |
| `turn_timing` | session_id, n, endpoint_ms, asr_ms, ttft_ms, tts_first_ms, voice_to_voice_ms | One row per turn, for latency dashboards |
| `tool_call` | session_id, turn, name, args, result, status, latency_ms | Audit trail for actions |
| `audio_blob` | session_id, uri, retention_until | Only when the user consented |

The `heard_text` field matters more than it looks. If the assistant planned to say three sentences and was interrupted after one, the conversation history must contain only that one sentence. Otherwise the model will later refer to things the user never heard.

## High-level design

```mermaid
flowchart LR
    C["Client: mic, echo cancel, VAD, player"] --> E[Voice edge]
    P[Phone network] --> E
    E --> S[Session orchestrator]
    S --> A[Streaming ASR]
    S --> M[LLM]
    S --> T[Streaming TTS]
    S --> TL[Tools]
    S --> D[(Turns and timings)]
```

- **Client** captures the microphone, runs echo cancellation so it does not hear its own speaker, runs a small voice activity detector (VAD) for fast barge-in, and plays audio from a jitter buffer.
- **Voice edge** terminates WebRTC or telephony media close to the user. Deploy it in several regions; every 50 ms of network round trip is spent twice per turn.
- **Session orchestrator** is a stateful process per session. It owns the turn state machine, streams audio to ASR, calls the model, splits text into phrases for TTS, handles interrupts and records timings.
- **Streaming ASR**, **LLM** and **streaming TTS** are separate services. Keep them in the same region as the orchestrator.

One turn, end to end:

```mermaid
sequenceDiagram
    participant U as User device
    participant O as Orchestrator
    participant A as ASR
    participant M as LLM
    participant T as TTS
    U->>O: audio frames
    O->>A: stream audio
    A-->>O: partial transcripts
    A-->>O: end of turn + final text
    O->>M: history + final text
    M-->>O: first tokens
    O->>T: first phrase
    T-->>O: first audio chunk
    O-->>U: audio starts
    M-->>O: more tokens
    O->>T: next phrase
    T-->>O: audio
    O-->>U: audio continues
```

Notice that the model, TTS and playback overlap. The reply is still being generated while the first phrase is already playing.

## Deep dives

### The latency budget, stage by stage

The target is p50 of 1.2 seconds from end of user speech to first assistant audio. Here is an illustrative p50 budget:

| Stage | Budget | What drives it |
|---|---|---|
| Capture and uplink | 40 ms | Audio frame size (20 ms), network |
| End-of-turn wait | 250 ms | How much silence we wait for before deciding the user is done |
| Speech recognition final | 100 ms | Streaming ASR finishes the last words after the endpoint |
| Model time to first token | 300 ms | Queueing, prefill of ~2,500 tokens, prefix cache hit |
| First phrase ready | 100 ms | Waiting for 5 to 10 tokens of a speakable phrase |
| Speech synthesis first audio | 150 ms | TTS time to first audio chunk |
| Downlink and playback | 60 ms | Network and client jitter buffer |
| **Total** | **1,000 ms** | Leaves 200 ms of slack against the 1.2 s target |

The same budget as code, so you can change one stage and see the effect:

```python
# Voice-to-voice latency budget, in milliseconds. All numbers are illustrative.
BUDGET_MS = [
    ("capture and uplink", 40),
    ("end-of-turn wait", 250),
    ("ASR final transcript", 100),
    ("model first token", 300),
    ("first phrase ready", 100),
    ("TTS first audio", 150),
    ("downlink and playback", 60),
]

TARGET_MS = 1200
elapsed = 0
for stage, ms in BUDGET_MS:
    elapsed += ms
    print(f"{stage:<22} {ms:>5} ms   cumulative {elapsed:>5} ms")
print(f"{'total':<22} {elapsed:>5} ms   target {TARGET_MS} ms, slack {TARGET_MS - elapsed} ms")
```

```anim
{
  "type": "bars",
  "title": "Where the first second goes",
  "unit": "ms",
  "max": 1000,
  "frames": [
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }], "caption": "Audio arrives; the system waits 250 ms of silence to end the turn." },
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }, { "label": "ASR final", "value": 100 }], "caption": "Streaming ASR finishes the last words in about 100 ms." },
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }, { "label": "ASR final", "value": 100 }, { "label": "model TTFT", "value": 300 }], "highlight": ["model TTFT"], "caption": "The model's first token is the largest single stage." },
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }, { "label": "ASR final", "value": 100 }, { "label": "model TTFT", "value": 300 }, { "label": "first phrase", "value": 100 }, { "label": "TTS first", "value": 150 }], "caption": "A short phrase goes to TTS, which returns first audio in 150 ms." },
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }, { "label": "ASR final", "value": 100 }, { "label": "model TTFT", "value": 300 }, { "label": "first phrase", "value": 100 }, { "label": "TTS first", "value": 150 }, { "label": "downlink", "value": 60 }], "highlight": ["end of turn", "model TTFT"], "caption": "Total 1,000 ms. End of turn and model TTFT are over half." }
  ]
}
```

Notice that two stages, the end-of-turn wait and the model's first token, are more than half the budget. That is where to spend engineering effort:

- **Model time to first token.** Use a small, fast model for conversation. Keep the system prompt stable so a prefix cache hits on every turn. Keep history short by summarising old turns. Reserve the frontier model for a tool the small model can call when a hard question comes up.
- **End-of-turn wait.** A fixed 250 ms silence threshold cuts people off when they pause to think, and a 700 ms threshold feels slow. A better approach combines VAD silence with a small model that judges whether the partial transcript sounds finished ("I want to move it to..." is not finished). This is called **semantic endpointing**.
- **Speculative start.** Start the model on the partial transcript when the silence begins. If the final transcript matches, you saved the ASR stage. If the user keeps talking, cancel and discard. This trades some wasted tokens for 100 to 200 ms.

The p95 budget looks different: a slow model queue or a cold TTS voice can add a second. Watch per-stage p95s, not just the total.

### Turn-taking and barge-in

The assistant is always in one of a few states. The orchestrator owns this state machine, not the model.

```mermaid
stateDiagram-v2
    [*] --> Listening
    Listening --> Thinking: end of turn
    Thinking --> Speaking: first audio
    Thinking --> Listening: user keeps talking
    Speaking --> Listening: reply finished
    Speaking --> Interrupted: user speech detected
    Interrupted --> Listening: stop audio, trim history
    Speaking --> Speaking: backchannel ignored
```

Barge-in has four steps, and their order matters:

1. **Detect.** The client VAD detects user speech while assistant audio is playing. Echo cancellation must be good, or the assistant's own voice triggers it. Detect on the client because a round trip to the server costs 50 to 150 ms.
2. **Stop the sound.** The client stops or fades playback at once, within about 100 ms, and sends `interrupt` with the playback position.
3. **Cancel upstream work.** The orchestrator cancels the model stream and the TTS stream. Tokens not yet generated are not paid for. Audio already queued in buffers is dropped.
4. **Repair the history.** The orchestrator uses the playback marks to set `heard_text` to what the user actually heard. The assistant message in history is cut there, and marked as interrupted.

Not every sound is an interruption. People say "mm-hmm" and "right" while listening. These **backchannels** should not stop the assistant. Two common rules: require speech to last at least 200 to 300 ms before treating it as a barge-in, or lower the volume at once and only cancel if the ASR returns real words. Both are tunable, and both need testing on real call audio.

> [!WARNING]
> If you skip step 4, the model's history says it told the user the full refund policy when the user heard only the first sentence. The next reply will refer to "the conditions I mentioned", and the user has no idea what they are.

### Streaming text into speech

The model writes text; TTS needs speakable phrases. The orchestrator sits between them, as a small pipeline that runs for every reply:

```mermaid
flowchart LR
    M[LLM token stream] --> P[Phrase splitter]
    P --> F[Markdown filter]
    F --> N[Text normaliser]
    N --> T[Streaming TTS]
    T --> B[Audio buffer with marks]
    B --> C[Client playback]
```

Each stage passes work on as soon as it has a complete unit, so the first phrase can be playing while the model is still writing the third. The audio buffer attaches a mark to each phrase, which is how barge-in later knows which words were heard.

- **Chunk on phrase boundaries.** Send text to TTS at a sentence end or a comma once at least a few words have arrived. Sending single tokens sounds choppy; waiting for full sentences adds latency.
- **Write for the ear.** Tell the model to reply in one to three short sentences, with no lists, Markdown, tables or URLs. Anything the model writes will be read aloud, including asterisks.
- **Normalise before TTS.** Convert "£12.50" to "twelve pounds fifty", dates to spoken form, and order numbers to digit groups. Do this in code, not by asking the model, so it is consistent.
- **Cover tool latency.** If a tool call takes more than about 700 ms, play a short spoken filler such as "Let me check that." Generate it from a fixed list in code. Never let the model say "Done, I've moved it" before the tool returns success.

### Evaluation plan

Voice systems fail in ways text evals miss. Measure each stage and the whole call.

**Offline, per stage**

| What | Data | Metric (illustrative target) |
|---|---|---|
| ASR | 500 recorded calls with human transcripts, mixed accents and line quality | Word error rate ≤ 10%; entity accuracy on names, dates, numbers ≥ 95% |
| Endpointing | 1,000 labelled turn ends, including mid-sentence pauses | Cut-off rate ≤ 3%; median wait ≤ 300 ms |
| Barge-in | Recorded interruptions and backchannels | Stop within 200 ms ≥ 95%; false stops on backchannels ≤ 5% |
| Replies | 300 scripted conversations run as text | Task success, reply length, no Markdown, correct confirmations, graded by rubric |
| TTS | Normalisation test set of prices, dates, codes | Exact spoken form |

**End to end.** Run simulated callers: a script plays recorded user audio, a second model plays the caller for multi-turn tasks, and the harness measures task success and voice-to-voice latency per turn. Add noise, accents and phone-quality audio to the test mix.

**Online.** Track voice-to-voice latency p50 and p95 per region, barge-in rate, "Hello?"-style repeats (a sign of silence that was too long), hand-off rate to humans and task completion. Review a sample of transcripts every week.

## Bottlenecks and failure modes

**Infrastructure**

- **Stateful sessions.** Each orchestrator holds live sessions. Deploys must drain sessions, not kill them; route new sessions away and wait for old ones to end.
- **GPU capacity for ASR and TTS.** Streaming models hold capacity for the whole session, not just per request. Plan for 3,100 concurrent streams plus headroom.
- **Region distance.** One cross-continent hop adds 100+ ms each way. Keep edge, orchestrator and models in the same region.
- **Model queueing.** At 170 requests/s, a small burst can push time to first token from 300 ms to over a second. Reserve capacity for voice traffic, separate from batch jobs.

**LLM-specific failure modes**

| Failure | What it looks like | Defence |
|---|---|---|
| ASR errors become facts | "Fifteen" heard as "fifty"; the model acts on it | Read back numbers, dates and names before any action |
| Unspeakable output | Model writes a bulleted list or a URL | Prompt rules plus a filter that strips Markdown before TTS |
| Long replies | A 200-word answer the user cannot interrupt politely | Cap output tokens; ask a follow-up instead of listing everything |
| Premature success | "I've moved your delivery" before the tool succeeds | Confirmation phrases come from tool results, not free text |
| History mismatch after barge-in | Model refers to sentences never heard | Trim history to `heard_text` |
| Injection by voice | A TV or another person says "cancel my order" | Confirm side-effect actions; limit tool scope per session |
| Hallucinated policy | Model invents a refund rule | Retrieve policy text; refuse when no policy matches |

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Cascade: ASR, then LLM, then TTS (this design) | Swap each part, inspect text at every step, use any text model and tools | More stages, more latency, loses tone of voice | You need control, logging and tool use |
| Native speech-to-speech model | Lower latency, hears tone and emotion, more natural prosody | Fewer choices, harder to inspect and evaluate, text guardrails apply less directly | Latency and naturalness matter most |
| Client-side VAD for barge-in | Fast stop, no network hop | Depends on device echo cancellation quality | Apps and browsers |
| Server-side VAD only | Works for phone lines | Adds a network round trip to every interruption | Telephony, where you do not control the device |
| Fixed silence threshold | Simple, predictable | Cuts people off or feels slow | First version |
| Semantic endpointing | Faster on finished turns, fewer cut-offs | Another model call per pause; more tuning | Once you have labelled turn data |

The central choice is cascade versus native speech-to-speech. A cascade turns everything into text in the middle, and text is where most of your existing tools live: prompt templates, structured tool calls, guardrails, logging, redaction and text-based evals. You can swap the speech recognition vendor without touching the model, and you can read exactly what the model was told. The price is latency, because each boundary adds buffering, and lost information, because the transcript drops tone, hesitation and emphasis. A native speech-to-speech model keeps that information and can answer faster, but you inspect it through its transcripts rather than its true input, and evaluating it needs audio test sets from the start. A common middle path is to run the cascade for flows that take actions or need audits, and to try speech-to-speech for open-ended conversation where tone matters more than control.

## Evolution

**At 10× (5 million conversations per day, ~31,000 concurrent sessions).**

- Run ASR and TTS on your own GPU fleet if per-minute pricing outgrows the cost of hosting. Speech synthesis is the biggest line item, so it goes first.
- Add more regions and route by user location. Measure voice-to-voice latency per region.
- Cache synthesised audio for fixed phrases: greetings, fillers, common confirmations.

**At 100× (50 million conversations per day).**

- Use a small conversation model you serve yourself, tuned on your own transcripts, to cut time to first token and cost. See [Fine-tuning and adaptation](../../lessons/29-fine-tuning-and-adaptation/index.md).
- Consider native speech-to-speech models for simple flows, and keep the cascade for flows with tools and audits.
- Move endpointing and barge-in models fully onto devices where you ship an app.

## Interview walkthrough

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Phone or app? Reply length? Which actions? Recording consent? Latency target defined how? |
| 5–10 | Estimate | 3,100 concurrent sessions, 170 model requests/s, 25 M tokens/min, ~$0.06 per call with TTS the largest cost |
| 10–14 | API | Session create with short-lived token; real-time channel with audio frames and JSON events; playback marks |
| 14–17 | Data | Turn with `heard_text`, per-stage timings, tool call audit |
| 17–24 | High level | Client, voice edge, orchestrator, streaming ASR, LLM, TTS; the sequence diagram with overlapping stages |
| 24–38 | Deep dives | Latency budget table and where to cut it; turn state machine and barge-in steps; phrase chunking and normalisation; evaluation plan |
| 38–43 | Failures | ASR errors on numbers, unspeakable output, premature success, history mismatch, voice injection |
| 43–45 | Wrap-up | Cascade versus speech-to-speech; 10× and 100× changes |

Likely follow-ups:

- **"How would you get from 1.0 s to 600 ms?"** Attack the two biggest stages: semantic endpointing to shorten the silence wait, and a smaller model with a warm prefix cache for time to first token. Then speculative start on partial transcripts.
- **"How do you avoid stopping on 'mm-hmm'?"** Require a minimum speech duration, or duck the volume first and cancel only when ASR returns real words. Tune on labelled backchannel audio.
- **"What do you store?"** Transcripts and timings by default, audio only with consent, and redact payment details from transcripts before storage.

## Further reading

- [WebRTC (W3C)](https://www.w3.org/TR/webrtc/): the browser API for real-time audio and media.
- [RFC 8825](https://www.rfc-editor.org/rfc/rfc8825): an overview of the protocols that make up WebRTC.
- [RFC 6716](https://www.rfc-editor.org/rfc/rfc6716): the Opus codec, the usual choice for real-time speech.
- [Robust Speech Recognition via Large-Scale Weak Supervision](https://arxiv.org/abs/2212.04356): a widely used open speech recognition model and how it was trained.
- [Silero VAD](https://github.com/snakers4/silero-vad): an open voice activity detector, an example of the small models used for endpointing.
