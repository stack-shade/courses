---
title: "Design a real-time voice assistant"
subtitle: "Case study 10: a one-second budget and an assistant that stops when interrupted"
---

<!-- layout: title -->
# Design a real-time voice assistant
Stream every stage, fit a one-second budget, handle barge-in

???
In text chat, a three-second wait is fine. On a call, three seconds of silence feels broken. In this case study we design a voice assistant that answers in about one second and stops talking the moment the caller interrupts.

---

<!-- layout: statement -->
# Run the stages one after another and you get 5 seconds of silence
Wait, transcribe, generate all, synthesise all, play: every stage blocks the next.

???
Here is the naive design with illustrative numbers. Waiting for the end of speech, transcribing, generating the full reply and synthesising all of it adds up to about five seconds. The fix is streaming at every stage, so the stages overlap.

---

<!-- layout: bullets -->
# Requirements
- Two-way speech over phone or app
- First reply audio within **1.2 s** at p50
- **Barge-in**: stop within 200 ms when the user speaks
- Tool calls with spoken status; hand-off to humans
- Transcripts stored; audio only with consent

???
The latency target is measured on the device, from the end of the user's speech to the first sound of the reply. Barge-in means the assistant listens while it talks. Everything else follows from these two requirements.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **3,100** concurrent sessions at peak
- **170** model requests per second
- **~$0.06** per 3-minute call at hypothetical prices
- **TTS** is the largest cost, not the model

???
Five hundred thousand three-minute calls a day gives about three thousand concurrent sessions at peak. At these hypothetical prices, speech synthesis costs more than the model. So shorter spoken replies save more money than a cheaper model would.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
    C[Client] --> E[Voice edge]
    E --> O[Orchestrator]
    O --> A[Streaming ASR]
    O --> M[LLM]
    O --> T[Streaming TTS]
    O --> TL[Tools]
```
One stateful orchestrator per session owns the turn state.

???
The client handles the microphone, echo cancellation, a small voice activity detector and playback. The voice edge terminates media close to the user. The orchestrator streams audio to recognition, calls the model, feeds phrases to synthesis and handles interrupts.

---

<!-- layout: anim -->
# Where the first second goes
```anim
{
  "type": "bars",
  "title": "Voice-to-voice latency budget",
  "unit": "ms",
  "max": 400,
  "frames": [
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }], "caption": "We wait 250 ms of silence before ending the turn." },
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }, { "label": "ASR final", "value": 100 }, { "label": "model TTFT", "value": 300 }], "highlight": ["model TTFT"], "caption": "ASR finishes in 100 ms; the model's first token takes 300 ms." },
    { "bars": [{ "label": "uplink", "value": 40 }, { "label": "end of turn", "value": 250 }, { "label": "ASR final", "value": 100 }, { "label": "model TTFT", "value": 300 }, { "label": "first phrase", "value": 100 }, { "label": "TTS first", "value": 150 }, { "label": "downlink", "value": 60 }], "highlight": ["end of turn", "model TTFT"], "caption": "Total 1,000 ms; two stages take more than half." }
  ]
}
```

???
These numbers are illustrative. Uplink is forty milliseconds, the end-of-turn wait two hundred and fifty, final recognition one hundred, and the model's first token three hundred. Then a hundred to collect a speakable phrase, one hundred and fifty for the first synthesised audio and sixty to play it. The total is one second, and the end-of-turn wait plus the model's first token are more than half of it.

---

<!-- layout: bullets -->
# Cutting the two big stages
- Small, fast model with a stable, cached prompt prefix
- Summarise old turns to keep history short
- **Semantic endpointing**: judge if the sentence sounds finished
- Speculative start on the partial transcript

???
To cut time to first token, use a small model and keep the system prompt identical on every turn so the prefix cache hits. To cut the end-of-turn wait, combine silence with a small model that judges whether the words sound complete. Speculative start spends a few tokens to save one or two hundred milliseconds.

---

<!-- layout: diagram -->
# Turn-taking state machine
```mermaid
stateDiagram-v2
    [*] --> Listening
    Listening --> Thinking
    Thinking --> Speaking
    Speaking --> Listening
    Speaking --> Interrupted
    Interrupted --> Listening
```
The orchestrator owns turn state, not the model.

???
The assistant is always listening, thinking, speaking or handling an interruption. Code owns these transitions. The model only produces text when the state machine asks it to.

---

<!-- layout: bullets -->
# Barge-in in four steps
- **Detect** user speech on the client, after echo cancellation
- **Stop** playback within about 100 ms
- **Cancel** the model and TTS streams
- **Repair** history to what the user actually heard

???
Detection happens on the client because a server round trip costs fifty to a hundred and fifty milliseconds. Cancelling the model stream also stops paying for tokens. The repair step is the one teams forget: the history must hold only the words the user heard, using playback marks.

---

<!-- layout: compare -->
# Interruption or backchannel?
## Treat as barge-in
- Speech longer than 200–300 ms
- ASR returns real words
- User asks a new question
## Ignore
- "Mm-hmm", "right", "okay"
- Short noise bursts
- The assistant's own echo

???
People make small listening sounds while you talk. If every one of them stops the assistant, the call feels jumpy. A minimum speech duration, or lowering the volume first and cancelling only on real words, handles most cases.

---

<!-- layout: compare -->
# Evaluation plan
## Per stage
- ASR word error and entity accuracy
- Endpoint cut-off rate and wait
- Barge-in stop time and false stops
## End to end
- Simulated callers with real audio
- Voice-to-voice p50 and p95 per region
- Task success, hand-offs, "Hello?" repeats

???
Text evals miss most voice failures. Measure recognition on your own call audio, with numbers and names scored separately. Then run simulated callers end to end, and watch for users saying "Hello?", which is a sign the silence was too long.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- ASR errors become facts: read back numbers first
- Markdown and URLs read aloud: strip before TTS
- "Done!" before the tool returns: confirm from results
- Voice injection from a TV: confirm side-effect actions

???
A misheard "fifteen" becomes "fifty" and the model acts on it, so read back critical entities. Anything the model writes is spoken, including asterisks. And the assistant must never announce success until the tool result says so.

---

<!-- layout: quiz -->
# The user interrupts after one sentence. What must the history contain?
- The full planned reply, for context
- Only the words the user actually heard (correct)
- Nothing from that turn
- The user's interruption only

???
If the history keeps the full planned reply, the model will later refer to things the user never heard. Dropping the turn entirely loses what was said. Playback marks let the orchestrator cut the message to exactly what was played.

---

<!-- layout: recap -->
# Recap
- Stream every stage so they overlap
- Budget latency per stage; attack end of turn and TTFT
- Barge-in: detect, stop, cancel, repair history
- Write for the ear; normalise text in code
- Evaluate per stage and with simulated callers

???
A voice assistant is a latency budget with a conversation attached. Overlap the stages, measure each one and handle interruptions as a first-class event. Next we look at an agent that changes code, where the main risks are permissions and injection.
