---
title: "Design a chat system"
subtitle: "Ordering, receipts, presence and offline sync"
---

<!-- layout: title -->
# Design a chat system
One text box, a small distributed systems course behind it.

???
A chat app looks like a text box and a list. Behind it are persistent connections, an ordering guarantee, deduplication, receipts, presence and a sync protocol. We will design each one for a large consumer app.

---

<!-- layout: bullets -->
# Requirements
- One-to-one chats and groups up to **500** members
- Delivery and read receipts, presence, up to 5 devices
- Delivery p99 under **500 ms** between online users
- Same order for every member, **exactly once** on screen
- No global order: ordering is **per conversation**

???
The functional list is familiar. The important non-functional choices are half a second delivery, identical order for all members and no duplicates. The scoping decision that saves us is that order only matters within one conversation, never across conversations.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **140,000/s** messages at peak from 100M DAU
- **45 million** concurrent device connections
- **450** gateway hosts at 100,000 connections each
- **800 GB/day** of messages before replication

???
A hundred million users sending forty messages a day is four billion messages, about a hundred and forty thousand per second at peak. The more interesting number is forty-five million open connections. Connections, not messages, size the edge tier. These are planning assumptions, not measurements.

---

<!-- layout: code -->
# The real-time protocol
```json
{"type": "send", "clientMsgId": "d6a1...", "conversationId": "c_9001",
 "body": "running 10 minutes late"}
{"type": "ack", "clientMsgId": "d6a1...", "seq": 1042}
{"type": "message", "conversationId": "c_9001", "seq": 1042,
 "senderId": "u_17", "body": "running 10 minutes late"}
{"type": "delivered", "conversationId": "c_9001", "upToSeq": 1042}
{"type": "read", "conversationId": "c_9001", "upToSeq": 1040}
```

???
Each device keeps one WebSocket. The client message ID is an idempotency key, so a resend is harmless. The server's ack carries the sequence number, which is the ordering key. Receipts are watermarks: one number covers every message up to it.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  D["Devices"] --> GW["WebSocket gateways"]
  GW --> CS["Chat service"]
  CS --> MS[("Message store")]
  CS --> REG[("Connection registry")]
  CS --> GW
  CS --> PN["Push notifier"]
  GW --> PR["Presence"]
```
Thin stateful gateways, stateless chat logic, durable store.

???
Gateways only hold sockets and forward frames. The chat service checks membership, deduplicates, assigns sequence numbers, stores and fans out. The registry says which gateways hold a user's devices. If none do, the push notifier wakes the phone.

---

<!-- layout: diagram -->
# Sending one message
```mermaid
sequenceDiagram
  participant A as Sender
  participant C as Chat service
  participant S as Store
  participant B as Recipient
  A->>C: send(clientMsgId)
  C->>S: write with seq 1042
  C-->>A: ack(seq 1042)
  C->>B: message seq 1042
  B-->>C: delivered(upToSeq 1042)
```
The ack comes only after the durable write.

???
Follow the order. The message is written before the sender gets an ack, so one tick means the server will not lose it. Delivery follows the write, so a recipient never sees a message that could disappear. The delivered watermark flows back and turns into two ticks.

---

<!-- layout: bullets -->
# Ordering without clocks
- Phone clocks drift; server clocks tie and disagree
- One **owner per conversation** assigns `seq = last_seq + 1`
- Conditional write on `(conversation, seq)` survives failover
- Gaps are harmless; duplicate numbers are not

???
Timestamps cannot order messages reliably. Instead, every send for a conversation is routed to one owner that hands out the next sequence number. During a failover, a conditional write stops two owners from both using the same number. Because each conversation is small, no owner is ever busy.

---

<!-- layout: bullets -->
# Exactly once on screen
- Transport is at-least-once: retries happen
- Sender side: dedup on `clientMsgId`, return original ack
- Device side: store by `(conversation, seq)`, overwrite repeats
- Gap in seq? Fetch the missing range before rendering

???
We cannot stop the network from retrying, so we make every step idempotent. The server recognises a resent client ID. The device keys messages by sequence number, so a redelivery overwrites itself. And if a sequence number is missing, the device fills the gap over HTTPS.

---

<!-- layout: compare -->
# Receipts
## Naive
- A row per message per reader
- 680,000 receipt writes per second
- 499 notifications per read in a big group
## Watermarks
- Two integers per member: delivered and read
- `read_seq = max(read_seq, upToSeq)`
- Debounced, sent to the original senders only

???
Naive receipts generate more writes than messages. Watermarks work because reading is sequential: one integer says everything up to here. Updates are a max, so late and duplicate receipts are safe. Debouncing and aggregating keep large groups quiet.

---

<!-- layout: anim -->
# Metadata outweighs messages

```anim
{
  "type": "bars",
  "title": "Peak writes per second, by kind",
  "unit": "per second",
  "frames": [
    {
      "bars": [
        {
          "label": "Messages",
          "value": 140000
        }
      ],
      "caption": "Peak traffic is about 140,000 messages per second."
    },
    {
      "bars": [
        {
          "label": "Messages",
          "value": 140000
        },
        {
          "label": "Device pushes",
          "value": 340000
        }
      ],
      "highlight": [
        "Device pushes"
      ],
      "caption": "At 1.6 recipients and 1.5 devices each, that is 340,000 device pushes."
    },
    {
      "bars": [
        {
          "label": "Messages",
          "value": 140000
        },
        {
          "label": "Device pushes",
          "value": 340000
        },
        {
          "label": "Naive receipts",
          "value": 680000
        }
      ],
      "highlight": [
        "Naive receipts"
      ],
      "caption": "A delivered and a read receipt per device doubles that to 680,000."
    },
    {
      "bars": [
        {
          "label": "Messages",
          "value": 140000
        },
        {
          "label": "Device pushes",
          "value": 340000
        },
        {
          "label": "Naive receipts",
          "value": 680000
        },
        {
          "label": "Central pings",
          "value": 1500000
        }
      ],
      "highlight": [
        "Central pings"
      ],
      "caption": "Sending every 30-second ping to a presence store adds 1.5 million writes."
    }
  ]
}
```

Receipts and presence must be designed, not bolted on.

???
Start with a hundred and forty thousand messages per second at peak. Fan-out to recipients and devices turns that into three hundred and forty thousand pushes. Naive receipts double it again, and central presence pings would add one and a half million writes per second. That is why we use watermarks, debounced receipts and gateway-local heartbeats.

---

<!-- layout: diagram -->
# Presence states
```mermaid
stateDiagram-v2
  [*] --> Offline
  Offline --> Online: socket opened
  Online --> Grace: socket lost
  Grace --> Online: back within 20 s
  Grace --> Offline: grace expires
```
The grace state stops mobile flapping.

???
The connection is the presence signal. Gateways handle pings locally and only report changes, otherwise pings alone would be over a million writes per second. The grace period absorbs brief drops, so a train tunnel does not broadcast offline then online to everyone.

---

<!-- layout: numbers -->
# Presence fan-out
- **2.3 million/s** notifications if every change goes to every contact
- **50** users at most: subscribe only to what is on screen
- **Best effort**: the first feature to degrade

???
Pushing every presence change to every contact costs millions of messages per second. Instead a device subscribes only to people visible on its screen, and fetches the rest on demand. Presence is allowed to lag and is shed first under load.

---

<!-- layout: bullets -->
# Offline sync
- One cursor per device into a **per-user change log**
- Reconnect: entries after cursor, collapsed per conversation
- Fetch messages after local seq, newest page first
- Save the cursor last, so interrupted syncs repeat safely
- Push notifications are hints, not delivery

???
Rather than sending a cursor for every conversation, each device holds one cursor into a per-user change log. On reconnect it learns which conversations changed, then fetches what it lacks. Saving the cursor last makes sync safe to retry. Push notifications only wake the app; the store is the truth.

---

<!-- layout: bullets -->
# Failure modes
- Gateway crash: 100,000 reconnects, so backoff with jitter
- Deploys: drain gateways over minutes, never kill them
- Hot group: batch one frame per gateway, not per device
- Stale registry: fall back to push, sync repairs the rest

???
The edge is stateful, so its failures are reconnect storms. Clients spread reconnects with jittered backoff, and deploys drain slowly. Busy groups are handled by batching per gateway. When routing data is stale, the sync protocol is the safety net.

---

<!-- layout: quiz -->
# A device receives seq 1045 but holds only up to 1042. What should it do?
- Render 1045 now and ignore the gap
- Sort by the sender's timestamp instead
- Fetch 1043 to 1044, then render in order (correct)
- Ask the sender to resend everything

???
Sequence numbers are dense within a conversation, so a jump means messages are missing. The device fetches the missing range over HTTPS and renders in order. The real-time stream is an optimisation; correctness comes from the sequence.

---

<!-- layout: recap -->
# Recap
- Connections size the edge; gateways stay thin
- Order per conversation with a single sequence owner
- At-least-once transport plus idempotent receivers
- Receipts as watermarks, presence by subscription
- One sync cursor per device into a change log

???
Chat is a set of small, sharp decisions. Scope ordering to a conversation and assign sequence numbers in one place. Make every hop idempotent. Turn receipts into watermarks and presence into subscriptions. And let a single cursor drive offline sync.
