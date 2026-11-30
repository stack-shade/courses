---
title: "Design a chat system"
slug: "06-chat-system"
number: 6
level: "intermediate"
summary: "Design one-to-one and group messaging with persistent connections, per-conversation ordering, delivery and read receipts, presence and offline sync across devices."
afterLesson: "17-time-clocks-and-ordering"
estimatedMinutes: 55
status: "review"
sources:
  - title: "RFC 6455: The WebSocket Protocol"
    url: "https://www.rfc-editor.org/rfc/rfc6455"
  - title: "How Discord Stores Trillions of Messages"
    url: "https://discord.com/blog/how-discord-stores-trillions-of-messages"
  - title: "Real-time Messaging (Slack Engineering)"
    url: "https://slack.engineering/real-time-messaging/"
  - title: "RFC 9420: The Messaging Layer Security (MLS) Protocol"
    url: "https://www.rfc-editor.org/rfc/rfc9420"
  - title: "Time, Clocks, and the Ordering of Events in a Distributed System"
    url: "https://lamport.azurewebsites.net/pubs/time-clocks.pdf"
---

## The problem

You send "running 10 minutes late" to a group of five friends. Within a fraction of a second, every friend whose phone is online sees it, in the right place in the conversation, exactly once. Your screen shows one tick when the server has it, two ticks when it reached their devices, and a coloured mark when they read it. A friend whose phone was off for a flight lands, opens the app, and the message is there, between the messages that came before and after it.

Every word in that paragraph is a design requirement. "Within a fraction of a second" means the server pushes, so it needs a persistent connection to every online device. "In the right place" means an ordering guarantee. "Exactly once" means retries must not create duplicates. "Ticks" mean receipts that themselves have to be stored and delivered. "Phone was off" means a sync protocol. A chat system looks like a CRUD app with a text box, and it is actually a small distributed systems course.

This case study builds that system for a large consumer app. It draws on [API design](../../lessons/05-api-design/index.md) for the real-time protocol, [partitioning](../../lessons/10-partitioning-and-sharding/index.md) for message storage, [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md) for delivery, and [time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md) for the ordering guarantee.

## Requirements

### Functional

- One-to-one conversations and group conversations of up to 500 members.
- Text messages plus attachments (images, files, voice notes). Attachments are uploaded to object storage; messages carry references. See [blob storage](../../lessons/15-blob-storage-search-and-specialized-stores/index.md).
- Delivery receipts ("delivered to the recipient's device") and read receipts ("seen").
- Presence: online now, or "last seen" time.
- A user can have up to 5 devices (phones, desktop, web). All devices see the full history and stay in sync.
- Offline users get a push notification and receive all missed messages on reconnect.

### Out of scope

Voice and video calls, channels with tens of thousands of members (a broadcast problem closer to the [news feed](../05-news-feed/index.md)), message search, and end-to-end encryption details (discussed briefly as an alternative).

### Non-functional

| Attribute | Target | Why |
|---|---|---|
| Delivery latency | p99 under 500 ms between two online users in the same region | Conversation feels live below about half a second. |
| Ordering | All members see a conversation's messages in the same order | Conversations become confusing when replies appear before questions. |
| Durability | An acknowledged message is never lost | Losing messages destroys trust faster than any outage. |
| Delivery semantics | Each message appears exactly once per device | Networks retry. Users must not see duplicates. |
| Availability | 99.99% for sending | People use chat in urgent moments. |

Note what is not required: a total order across all conversations. Two unrelated chats need no relationship between their message orders. That single scoping decision makes the system scalable, because ordering can be enforced per conversation.

## Estimates

All numbers are illustrative assumptions, rounded for easy arithmetic. Method from [back-of-the-envelope estimation](../../lessons/03-back-of-the-envelope-estimation/index.md).

**Assumptions**

- 100 million DAU, each sending 40 messages per day.
- Peak is 3 times average.
- 30% of DAU are connected at the busiest moment.
- Average users per conversation receiving a message (excluding the sender): 1.6, because most chats are one-to-one.
- Average 1.5 connected devices per user.
- Average stored message size with metadata: 200 bytes (text is short; attachments are references).

**Messages**

- 100M × 40 = 4 billion messages per day.
- 4 × 10⁹ / 86,400 s ≈ 46,000 messages per second on average, about 140,000 per second at peak.
- Device deliveries: 140,000 × 1.6 × 1.5 ≈ 340,000 pushes per second at peak.

**Connections**

- 30% of 100M = 30 million concurrent connections at peak, or about 45 million device connections at 1.5 devices per user.
- A tuned gateway host can hold hundreds of thousands of idle WebSocket connections, but a conservative planning figure of 100,000 per host leaves room for TLS, bursts and draining. 45M / 100,000 = 450 gateway hosts, plus spare capacity for deployments and failures.

**Storage**

- 4 × 10⁹ × 200 B = 800 GB per day, about 290 TB per year before replication, roughly 0.9 PB per year at a replication factor of 3.
- Attachments are separate and much larger. At 5% of messages carrying a 200 KB file: 200M × 200 KB = 40 TB per day in object storage.

**Receipts**

- Naively, one delivered receipt and one read receipt per device per message: 2 × 340,000 = 680,000 receipt writes per second at peak, more than the messages themselves. We will fix this with watermarks.

**What the numbers tell us**

1. Connections, not messages, are the scaling unit of the edge tier.
2. Storage is append-heavy and grows without bound, so it needs a store built for large sequential writes, partitioned by conversation.
3. Receipts and presence can easily generate more traffic than messages. They must be designed, not bolted on.

## API

Chat needs server push, so clients hold one long-lived **WebSocket** connection ([RFC 6455](https://www.rfc-editor.org/rfc/rfc6455)) per device. Plain HTTPS is used for everything that is request-response: history pages, creating conversations, uploading attachments.

### Real-time frames

Frames are JSON here for readability. Production systems often use a compact binary encoding such as Protocol Buffers.

Client sends a message:

```json
{
  "type": "send",
  "clientMsgId": "d6a1f0c2-6c1e-4f6e-9c58-0b9a4e2f7a10",
  "conversationId": "c_9001",
  "body": "running 10 minutes late",
  "attachments": []
}
```

Server acknowledges once the message is durably stored:

```json
{
  "type": "ack",
  "clientMsgId": "d6a1f0c2-6c1e-4f6e-9c58-0b9a4e2f7a10",
  "messageId": "m_7781203",
  "conversationId": "c_9001",
  "seq": 1042,
  "serverTs": "2026-11-30T09:15:02.318Z"
}
```

Server pushes to recipients:

```json
{
  "type": "message",
  "conversationId": "c_9001",
  "seq": 1042,
  "messageId": "m_7781203",
  "senderId": "u_17",
  "body": "running 10 minutes late",
  "serverTs": "2026-11-30T09:15:02.318Z"
}
```

Client reports receipts as watermarks, not per message:

```json
{ "type": "delivered", "conversationId": "c_9001", "upToSeq": 1042 }
{ "type": "read",      "conversationId": "c_9001", "upToSeq": 1040 }
```

Plus `ping`/`pong` for liveness and `presence.subscribe` with a list of user IDs.

### HTTPS endpoints

```http
GET  /v1/sync?cursor=eyJ1IjoiMTIzIn0          -> conversations changed since cursor
GET  /v1/conversations/c_9001/messages?afterSeq=1000&limit=100
GET  /v1/conversations/c_9001/messages?beforeSeq=1000&limit=50   (scroll back)
POST /v1/conversations                         -> create group
POST /v1/attachments                           -> returns an upload URL
```

The `clientMsgId` is the idempotency key: if the device sends, loses the connection before the ack, reconnects and resends, the server returns the original ack instead of storing a second copy. The `seq` is the ordering key within the conversation.

## Data model

```text
conversations                       (partition: conversation_id)
  conversation_id   text  PK
  type              one_to_one | group
  last_seq          bigint          -- highest seq assigned
  created_at        timestamp

members                             (partition: conversation_id)
  conversation_id   text
  user_id           text
  role              member | admin
  delivered_seq     bigint          -- max across this user's devices, for ticks
  read_seq          bigint
  joined_seq        bigint          -- new members do not see older history
  PRIMARY KEY (conversation_id, user_id)

messages                            (partition: conversation_id, bucket)
  conversation_id   text
  bucket            int             -- seq / 10,000
  seq               bigint
  message_id        text
  sender_id         text
  client_msg_id     text
  body              blob
  attachments       list<text>
  server_ts         timestamp
  deleted           boolean
  PRIMARY KEY ((conversation_id, bucket), seq)  -- clustered by seq

user_inbox                          (partition: user_id)
  user_id           text
  change_seq        bigint          -- per-user change counter
  conversation_id   text
  last_seq          bigint
  PRIMARY KEY (user_id, change_seq)

device_state                        (partition: user_id)
  user_id, device_id, sync_cursor, push_token, last_seen_at
```

Choices worth explaining:

- **Messages partitioned by conversation and bucket.** Reading a conversation is a contiguous range scan in one partition. The bucket stops one busy group from growing a single partition forever, the same problem Discord describes in its engineering posts about message storage. A wide-column or LSM-based store fits this append-heavy, range-read workload (see [storage engines](../../lessons/08-storage-engines-and-indexes/index.md)).
- **Receipts are two integers per member**, not a row per message per reader. A read receipt for 50 messages is one update.
- **`user_inbox` is a per-user change log.** Each time a conversation the user belongs to changes, append an entry. Sync becomes "give me inbox entries after my cursor".
- **Dedup index.** A small table or cache keyed on `(conversation_id, client_msg_id)` with a TTL of a few days lets the server detect resends.

The connection registry, `user_id → [(device_id, gateway_id)]`, lives in an in-memory store with TTLs, because it is rebuilt continuously from live connections and has no value after a crash.

## High-level design

```mermaid
flowchart LR
  D["Devices"] --> LB["L4 load balancer"]
  LB --> GW["WebSocket gateways"]
  GW --> CS["Chat service"]
  CS --> MS[("Message store")]
  CS --> REG[("Connection registry")]
  CS --> BUS["Delivery bus"]
  BUS --> GW
  CS --> PN["Push notifier"]
  GW --> PR["Presence service"]
  D --> API["HTTPS API"]
  API --> MS
```

What each component does:

- **WebSocket gateways** terminate TLS and hold connections. They are deliberately thin: authenticate, parse frames, forward to the chat service, push frames down. They hold state (open sockets), so they are drained gracefully on deploy. See [load balancing](../../lessons/12-load-balancing-and-traffic-management/index.md) for why a long-lived connection pins to one host.
- **Chat service** is stateless and owns the logic: membership checks, dedup, sequence assignment, persistence, fan-out. Requests for one conversation are routed to the same partition owner, which makes ordering simple.
- **Message store** holds the durable history.
- **Connection registry** answers "which gateways hold this user's devices?".
- **Delivery bus** carries frames from the chat service to the right gateway. It can be direct RPC to gateway IDs or a pub/sub topic per gateway.
- **Push notifier** sends mobile push notifications through the platform push services when a recipient has no live connection.
- **Presence service** tracks who is online.

### Sending one message

```mermaid
sequenceDiagram
  participant A as Sender device
  participant G1 as Gateway 1
  participant C as Chat service
  participant S as Message store
  participant R as Registry
  participant G2 as Gateway 2
  participant B as Recipient device
  A->>G1: send(clientMsgId, body)
  G1->>C: forward
  C->>C: check member, dedup clientMsgId, seq = last_seq + 1
  C->>S: write message with seq 1042
  C-->>G1: ack(seq 1042)
  G1-->>A: ack, show one tick
  C->>R: lookup recipient devices
  C->>G2: deliver(seq 1042)
  G2->>B: message frame
  B->>G2: delivered(upToSeq 1042)
  G2->>C: update delivered_seq
  C->>G1: receipt, show two ticks
```

The ordering of steps matters. The ack to the sender happens only after the durable write, so "one tick" means "the server will not lose this". Delivery happens after the write, so a recipient never sees a message that could later vanish. If the recipient has no live connection, the chat service calls the push notifier instead, and the message waits in the store for sync.

```anim
{
  "type": "graph",
  "title": "Sending one message, seq 1042",
  "nodes": [
    {
      "id": "a",
      "label": "Sender device",
      "col": 0,
      "row": 1
    },
    {
      "id": "g1",
      "label": "Gateway 1",
      "col": 1,
      "row": 1
    },
    {
      "id": "cs",
      "label": "Chat service",
      "col": 2,
      "row": 1
    },
    {
      "id": "ms",
      "label": "Message store",
      "col": 2,
      "row": 3
    },
    {
      "id": "reg",
      "label": "Registry",
      "col": 3,
      "row": 3
    },
    {
      "id": "g2",
      "label": "Gateway 2",
      "col": 4,
      "row": 1
    },
    {
      "id": "b",
      "label": "Recipient device",
      "col": 5,
      "row": 1
    }
  ],
  "edges": [
    {
      "from": "a",
      "to": "g1"
    },
    {
      "from": "g1",
      "to": "cs"
    },
    {
      "from": "cs",
      "to": "ms",
      "label": "write"
    },
    {
      "from": "cs",
      "to": "g1",
      "label": "ack"
    },
    {
      "from": "cs",
      "to": "reg",
      "label": "lookup"
    },
    {
      "from": "cs",
      "to": "g2",
      "label": "deliver"
    },
    {
      "from": "g2",
      "to": "b"
    },
    {
      "from": "b",
      "to": "g2",
      "label": "delivered"
    }
  ],
  "frames": [
    {
      "active": [
        "a",
        "g1",
        "cs"
      ],
      "edges": [
        [
          "a",
          "g1"
        ],
        [
          "g1",
          "cs"
        ]
      ],
      "caption": "The sender sends the body with a clientMsgId through its gateway."
    },
    {
      "active": [
        "cs"
      ],
      "status": {
        "cs": "seq 1042"
      },
      "caption": "The chat service checks membership, dedups and assigns seq = last_seq + 1."
    },
    {
      "active": [
        "cs",
        "ms"
      ],
      "edges": [
        [
          "cs",
          "ms"
        ]
      ],
      "status": {
        "ms": "stored"
      },
      "caption": "The message is written durably with seq 1042."
    },
    {
      "active": [
        "cs",
        "g1",
        "a"
      ],
      "edges": [
        [
          "cs",
          "g1"
        ]
      ],
      "status": {
        "a": "1 tick"
      },
      "caption": "Only after the write does the sender get its ack and one tick."
    },
    {
      "active": [
        "cs",
        "reg"
      ],
      "edges": [
        [
          "cs",
          "reg"
        ]
      ],
      "caption": "The registry says which gateway holds the recipient's devices."
    },
    {
      "active": [
        "cs",
        "g2",
        "b"
      ],
      "edges": [
        [
          "cs",
          "g2"
        ],
        [
          "g2",
          "b"
        ]
      ],
      "status": {
        "b": "seq 1042"
      },
      "caption": "Gateway 2 pushes the message frame to the recipient."
    },
    {
      "active": [
        "b",
        "g2",
        "cs",
        "a"
      ],
      "edges": [
        [
          "b",
          "g2"
        ]
      ],
      "status": {
        "a": "2 ticks"
      },
      "caption": "A delivered watermark returns, and the sender shows two ticks."
    }
  ]
}
```

Notice that the durable write sits before both the ack and the delivery, which is what lets one tick mean the server will not lose the message.

## Deep dives

### Ordering per conversation, and exactly-once on screen

**Why timestamps are not enough.** If each device stamps its own clock time, a phone with a clock 30 seconds fast puts its messages "in the future". Even server timestamps from different hosts disagree by milliseconds, and two messages sent in the same millisecond tie. Wall clocks cannot define a reliable order, the central point of [time, clocks and ordering](../../lessons/17-time-clocks-and-ordering/index.md).

**Single writer per conversation.** Instead, assign a sequence number from one place per conversation. Route all sends for `conversation_id` to one owner (consistent hashing over chat-service instances, or a partition of a log keyed by conversation). The owner increments `last_seq` and writes the message with that `seq`. Because only one process assigns numbers for a conversation, the order is total within it and needs no cross-conversation coordination. At 140,000 messages per second spread over millions of active conversations, no single owner is busy. The busiest group might see a few messages per second.

What if the owner crashes after assigning seq 1042 but before writing? The next owner reads `last_seq` from the store. Use a conditional write ("insert seq 1042 only if absent") so two owners during a failover cannot both write 1042. A short gap in the sequence is harmless; a duplicate number is not. This is the fencing idea from [consensus and coordination](../../lessons/19-consensus-and-coordination/index.md).

**What order means to the user.** The server order is the canonical order. The sender's device shows the message optimistically at the bottom with a clock icon, then moves it into place when the ack returns its `seq`. If two people send at the same moment, both see the same final order once acks and deliveries arrive, even if one of them briefly saw their own message first.

**Exactly once on screen.** Networks force at-least-once delivery: the sender retries when an ack is lost, and the server re-delivers when a delivered receipt is lost. Make every step idempotent:

- **Sender to server:** dedup on `(conversation_id, clientMsgId)`. A resend returns the original ack.
- **Server to device:** the device stores messages keyed by `(conversation_id, seq)`. A redelivered seq overwrites itself.
- **Gap detection:** the device knows the last seq it holds. If it receives 1045 while holding up to 1042, it fetches 1043 to 1044 over HTTPS before rendering. This makes the real-time stream an optimisation; correctness comes from the sequence.

```anim
{
  "type": "array",
  "title": "Gap detection on the recipient device",
  "frames": [
    {
      "values": [
        1040,
        1041,
        1042
      ],
      "pointers": {
        "last": 2
      },
      "done": [
        0,
        1,
        2
      ],
      "caption": "The device holds messages up to seq 1042."
    },
    {
      "values": [
        1040,
        1041,
        1042,
        "?",
        "?",
        1045
      ],
      "pointers": {
        "last": 2
      },
      "done": [
        0,
        1,
        2
      ],
      "highlight": [
        5
      ],
      "muted": [
        3,
        4
      ],
      "caption": "A real-time frame arrives with seq 1045, leaving a gap."
    },
    {
      "values": [
        1040,
        1041,
        1042,
        1043,
        1044,
        1045
      ],
      "pointers": {
        "last": 2
      },
      "done": [
        0,
        1,
        2
      ],
      "highlight": [
        3,
        4
      ],
      "caption": "The device fetches 1043 to 1044 over HTTPS before rendering."
    },
    {
      "values": [
        1040,
        1041,
        1042,
        1043,
        1044,
        1045
      ],
      "pointers": {
        "last": 5
      },
      "done": [
        0,
        1,
        2,
        3,
        4,
        5
      ],
      "caption": "The sequence is complete, so the device renders and advances to 1045."
    }
  ]
}
```

Notice that the device never renders across a gap: the sequence number, not the real-time stream, decides what is complete.

This combination, at-least-once transport plus idempotent receivers, is the practical way to get exactly-once behaviour, as covered in [asynchronous messaging](../../lessons/14-asynchronous-messaging/index.md) and [partial failure and retries](../../lessons/16-partial-failure-timeouts-and-retries/index.md).

### Delivery and read receipts

Receipts are messages about messages, and they are numerous. The design choice that tames them is the **watermark**: a device reports "I have everything up to seq N" or "I have read everything up to seq N". Because sequences are dense per conversation, one integer describes any number of messages.

Per member, store `delivered_seq` and `read_seq`. For multi-device users, track per-device values and define the user's delivered watermark as the maximum across devices (any device received it) and the read watermark as the maximum (reading on one device counts).

How the ticks are computed:

| Tick | One-to-one | Group of N |
|---|---|---|
| Sent (one tick) | Ack received with `seq` | Same |
| Delivered (two ticks) | `other.delivered_seq >= seq` | Every other member's `delivered_seq >= seq` |
| Read | `other.read_seq >= seq` | Every member's `read_seq >= seq`, or "read by 3 of 7" |

**Batching.** Devices debounce receipts: send a `read` frame when the user stops scrolling or every 2 seconds, not per message. Watermarks only move forward, so the server can apply `read_seq = max(read_seq, upToSeq)` and drop late or duplicate updates safely.

**Receipt fan-out.** In a one-to-one chat, a receipt goes to one other user. In a group of 500, every read would notify 499 people. Two mitigations: send receipt updates only to the sender of the affected messages, and aggregate them ("read by 120") with a short delay. Some products disable read receipts in large groups entirely, which is a product decision worth raising in a review.

**Privacy.** Users can turn read receipts off. The server still tracks `read_seq` for unread badges across their own devices but does not forward it to others.

With watermarks and a 2-second debounce, receipt traffic drops from 680,000 writes per second in the naive estimate to a figure closer to the number of active conversations being viewed, an order of magnitude less (the exact factor depends on usage, so measure it).

### Presence

Presence looks trivial ("is this person online?") and is the easiest part of a chat system to make expensive.

**Detecting online and offline.** The connection itself is the signal. A gateway knows when a socket opens and closes. For sockets that die silently (a phone enters a tunnel), the client sends a ping every 30 seconds and the gateway marks the user offline if it sees nothing for 60 to 90 seconds. Crucially, the **gateway** handles pings locally. If every ping went to a central presence store, 45 million devices at one ping per 30 seconds would be 1.5 million writes per second of pure noise. Gateways report only state changes, online and offline transitions, to the presence service.

**Storing presence.** A key per user in an in-memory store: `presence:{user_id} = {status, last_seen, devices}` with a TTL slightly longer than the heartbeat timeout. If a gateway dies without reporting, the TTL expires and the user goes offline on their own.

```mermaid
stateDiagram-v2
  [*] --> Offline
  Offline --> Online: socket opened
  Online --> Away: no activity for 5 minutes
  Away --> Online: user activity
  Online --> Grace: socket closed or ping timeout
  Away --> Grace: socket closed or ping timeout
  Grace --> Online: reconnect within 20 s
  Grace --> Offline: grace period expires
```

The **grace** state is what stops flapping. Mobile connections drop and reconnect constantly. Without a grace period, every reconnect broadcasts offline then online to everyone watching.

**Distributing presence.** The naive approach pushes every change to every contact. With 100 million users, 10 status changes per user per day and 200 contacts each, that is 200 billion notifications per day, about 2.3 million per second. Instead, use **interest-based subscription**: a device subscribes only to the presence of users currently visible on its screen (the open chat, the top of the conversation list), at most around 50 users. When the user navigates away, it unsubscribes. Presence is fetched on demand for everything else. This turns presence cost from "every change times every contact" into "every change times the people currently looking", which is far smaller.

Presence is also explicitly **best effort**. It is eventually consistent, may lag by seconds, and is the first feature to degrade under overload.

### Offline sync and multiple devices

A device that was offline needs to catch up correctly and cheaply. Two approaches:

1. **Per-conversation cursors.** The device sends its last seq for every conversation it knows. Simple, but a user in 2,000 conversations sends 2,000 cursors on every reconnect, and the device cannot learn about new conversations this way.
2. **Per-user change log (chosen).** Each user has a monotonically increasing `change_seq`. Any change that affects the user (new message in any of their conversations, being added to a group, a receipt update) appends an inbox entry. A device stores one cursor: the last `change_seq` it processed.

Sync on reconnect:

1. Device opens the WebSocket and sends `sync(cursor = 88120)`.
2. Server returns inbox entries after 88120, collapsed to one entry per conversation with its latest `last_seq`.
3. For each changed conversation, the device fetches messages after its locally stored seq, newest page first so the screen fills fast, then older pages in the background.
4. Real-time frames that arrive during sync are buffered and merged by seq, so nothing is shown twice or out of order.
5. The device saves the new cursor only after the data is stored locally, so a crash mid-sync just repeats the sync.

```mermaid
flowchart TD
  R["Device reconnects with cursor"] --> Q{"Cursor still in retained log?"}
  Q -->|"Yes"| I["Read inbox entries after cursor"]
  Q -->|"No"| F["Full resync of conversation list"]
  I --> C["Collapse to changed conversations"]
  F --> C
  C --> P["Fetch messages after local seq, newest page first"]
  P --> S["Store locally, then save new cursor"]
```

Notice that both branches converge on the same per-conversation fetch, and the cursor is saved last. That ordering is what makes an interrupted sync safe to repeat.

Inbox entries are trimmed after a retention period (say 30 days). A device whose cursor is older than the retained log does a **full resync**: fetch the conversation list and recent pages, the same as a new device.

**New devices** start with a full resync and only load the latest page of each conversation, with older history fetched on scroll.

**Push notifications** cover the gap while a device is offline. When the registry shows no live connection for a recipient, the chat service hands the message to the push notifier, which calls the mobile platform's push service with the device token. Push is best effort: platforms may delay, coalesce or drop notifications, so push is only a hint to wake up and sync. The message store remains the source of truth.

## Bottlenecks and failure modes

- **Gateway host failure.** About 100,000 devices disconnect at once and reconnect. If they all reconnect in the same second and all run sync, the chat service sees a reconnect storm. Clients reconnect with exponential backoff and jitter. The server can tell clients to delay sync during overload.
- **Deploys.** Gateways cannot be restarted abruptly. Drain them: stop accepting new connections, ask connected clients to reconnect elsewhere over a few minutes, then stop the host.
- **Hot group.** A 500-member group with a lively discussion gets 10 messages per second, each fanned out to 499 members and their devices, about 7,500 deliveries per second from one conversation owner. Batch deliveries per gateway: send one frame per gateway with all its recipients, not one per device.
- **Registry staleness.** The registry may say a device is on gateway 7 after it moved. Gateway 7 replies "not here", and the chat service falls back to push notification. The device will sync anyway.
- **Message store partition hotspots.** Bucketing by seq range bounds partition size. Very old buckets are cold and can move to cheaper storage tiers.
- **Sequence owner failover.** Conditional writes on `(conversation_id, seq)` prevent duplicate sequence numbers when two owners briefly overlap.
- **Regional outage.** If users of one conversation are homed in different regions, the conversation still has one home region that assigns seq. Cross-region delivery adds latency, which is acceptable. See [multi-region architecture](../../lessons/26-multi-region-architecture/index.md).

## Trade-offs and alternatives

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| WebSocket | Full duplex, low overhead per message, widely supported | Stateful edge, reconnect handling, sticky routing | Default for interactive chat |
| Long polling | Works through any HTTP proxy, stateless servers | Higher latency and overhead, awkward for sending | Fallback for restricted networks |
| Server-sent events plus POST | Simple server push over HTTP | One direction only, so sends are separate requests | Read-mostly notifications rather than chat |
| Per-conversation seq | Total order within a chat, cheap, no clocks | Needs one owner per conversation | Default |
| Global ordering | One timeline across all chats | A global bottleneck with no user benefit | Never for chat |
| Watermark receipts | One integer per member, idempotent updates | Cannot express "read message 5 but not 4" | Default, since reading is sequential |
| Server-readable messages | Server-side search, moderation, easy multi-device | Server operator can read content | Workplace chat with compliance needs |
| End-to-end encryption | Server cannot read content | Server-side search impossible, multi-device key management is hard | Consumer privacy is a core requirement |

On encryption: with end-to-end encryption, the server design above mostly survives, because it routes and stores opaque ciphertext keyed by conversation and seq. What changes is key distribution, encrypting once per recipient device, and group membership changes. The Signal protocol and the IETF Messaging Layer Security standard (RFC 9420) are the references. See also [security architecture](../../lessons/24-security-architecture/index.md).

## Evolution

**At 10 times (1 billion DAU, 450 million concurrent devices).** Gateway count grows to thousands, so connection placement and draining automation become a team's whole job. Add regional homes for users and conversations. Move message bodies older than a year to cheaper storage. Introduce a separate tier for large groups with relaxed receipts.

**At 100 times.** The workload looks like several products: small chats, large communities and broadcast channels. Split them. Communities with hundreds of thousands of members need pull-based reading (members fetch recent messages when they open the channel) rather than push fan-out, the same push versus pull trade-off as the news feed. Cell-based architecture (see [architecture styles](../../lessons/27-architecture-styles/index.md)) limits the blast radius of failures to a subset of users.

## Interview walkthrough

| Minutes | Phase | What you do and say |
|---|---|---|
| 0 to 5 | Clarify | One-to-one and groups (cap the size), receipts, presence, multiple devices, offline sync. Ask whether end-to-end encryption is required. State that ordering is per conversation. |
| 5 to 10 | Estimate | 4 billion messages per day, 140k per second at peak, 45M concurrent connections, 450 gateway hosts, 800 GB per day. Conclude: connections are the edge scaling unit, storage is append-heavy. |
| 10 to 15 | API | WebSocket frames: send with clientMsgId, ack with seq, message push, delivered and read watermarks. HTTPS for sync and history. |
| 15 to 20 | Data | Messages partitioned by conversation and bucket, clustered by seq. Members with watermarks. Per-user inbox log. |
| 20 to 28 | High level | Gateways, chat service, store, registry, push notifier, presence. Walk the send sequence and explain why the ack follows the durable write. |
| 28 to 40 | Deep dives | Ordering with a single writer per conversation and dedup. Receipts as watermarks. Then presence or offline sync, depending on the interviewer's interest. |
| 40 to 45 | Wrap up | Reconnect storms, hot groups, deploy draining, and what changes at 10 times. |

Likely follow-up questions:

- **"How does a message reach a recipient on another gateway?"** The chat service looks up the recipient's gateways in the registry and sends the frame to each over RPC or a per-gateway topic. If none exist, it sends a push notification.
- **"What if the sender's phone sends the same message twice?"** The clientMsgId dedup returns the original ack and seq. The recipient also deduplicates by seq.
- **"How do you show 'last seen' for 1,000 contacts?"** Do not push it. Fetch it on demand when a screen needs it, and subscribe live only to the handful of users visible right now.

## Further reading

- [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455): the standard for the persistent connection, including the handshake, framing and ping and pong frames.
- [How Discord Stores Trillions of Messages](https://discord.com/blog/how-discord-stores-trillions-of-messages): one company's account of partitioning messages by channel and time bucket and the hot-partition problems that followed.
- [Real-time Messaging (Slack Engineering)](https://slack.engineering/real-time-messaging/): how one workplace chat product routes messages through gateway and channel servers.
- [Time, Clocks, and the Ordering of Events in a Distributed System](https://lamport.azurewebsites.net/pubs/time-clocks.pdf): the classic paper on why ordering needs logical counters rather than wall clocks.
- [RFC 9420: The Messaging Layer Security (MLS) Protocol](https://www.rfc-editor.org/rfc/rfc9420): the IETF standard for end-to-end encrypted group messaging, useful if encryption enters scope.
