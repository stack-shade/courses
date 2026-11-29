---
title: "Chat and Presence"
slug: 06-chat-and-presence
order: 6
summary: "Design a real-time messaging system with 40 million concurrent WebSocket connections, per-conversation ordering, delivery and read receipts, offline sync, and presence driven by heartbeats."
level: advanced
estimatedMinutes: 80
status: draft
prerequisites: [04-internet-fundamentals, 10-application-architecture-and-concurrency, 12-replication-and-partitioning, 16-consistency-models]
tags: [chat, websockets, presence, ordering, real-time]
lastReviewed: 2026-11-29
---

## Problem

Two people type messages to each other on phones that switch between Wi-Fi and mobile data, go to sleep in pockets, and lose signal in lifts. A group of 200 colleagues shares a channel. Each message must appear on every recipient's device in the right order, usually within a fraction of a second, exactly once from the user's point of view, and still be there when someone opens the app tomorrow on a different device. A green dot shows who is online.

Request-response HTTP is the wrong shape for this: the server needs to push messages to clients the moment they arrive. That means long-lived connections, millions of them, held by a fleet of gateway servers that can crash or be redeployed at any time. Most of the difficulty is in the seams: routing a message to whichever gateway holds the recipient's connection, keeping order and delivery guarantees through reconnects, and computing presence without drowning in heartbeats. The course's [advanced multi-region chat project](../projects/advanced-multi-region-chat/README.md) extends this design across regions.

## Requirements

### Functional requirements

1. One-to-one and group conversations (groups up to 500 members).
2. Send text messages (up to 4 KB) and attachments by reference (uploaded separately to object storage).
3. Message states visible to the sender: sent (server accepted), delivered (reached at least one recipient device), read.
4. Multi-device: a user can be connected from a phone, a laptop and a tablet; all see the same history and their own sent messages.
5. Offline delivery: messages sent while a device is offline are delivered on reconnect; a push notification is sent if no device is connected.
6. History: scroll back through a conversation's full history.
7. Presence: online, offline with "last seen" time, and typing indicators in open conversations.

### Non-functional requirements

1. Delivery latency p99 under 500 ms between two online users in the same region.
2. Per-conversation ordering: all participants see messages in the same order.
3. No message loss once the sender sees "sent". Duplicates must never be shown.
4. Availability of 99.99% for sending and receiving.
5. Presence may be eventually consistent: a status change should be visible within 10 seconds; a vanished client (no clean disconnect) within 60 seconds.

### Out of scope

End-to-end encryption key management in depth (mentioned under security), voice and video calls, message search.

## Assumptions and estimates

### Numbered assumptions

1. 100 million daily active users; 40% are connected at the daily peak, so 40 million concurrent connections (counting one connection per active device; we fold multi-device into this number).
2. Each DAU sends 50 messages per day.
3. Average fan-out per message is 3 recipient devices (most conversations are one-to-one with multiple devices; groups raise the average).
4. Peak message rate is 3 times average.
5. A stored message is 300 bytes on average (200 bytes of content, 100 bytes of IDs and metadata).
6. Messages are kept forever; we size for 5 years. The message store keeps 3 replicas.
7. A tuned gateway server holds 100,000 concurrent WebSocket connections at its target utilisation, using about 20 KB of memory per connection (socket buffers, TLS state, session object).
8. Clients send a heartbeat every 30 seconds while in the foreground.
9. Each user connects and disconnects about 20 times per day (mobile apps background often).

### Message throughput

- Messages per day: `100,000,000 × 50 = 5,000,000,000`.
- Average send rate: `5 × 10^9 ÷ 86,400 = 57,870 messages/s`; peak `× 3 = 173,611 messages/s`.
- Deliveries (to devices): average `57,870 × 3 = 173,611/s`; peak `520,833/s`.

### Connections

- Gateways at target: `40,000,000 ÷ 100,000 = 400 servers`. Add 25% headroom for a zone failure and deploys: 500 servers.
- Memory per gateway: `100,000 × 20 KB = 2 GB` for connection state, which is modest; the limits are file descriptors, CPU for TLS and kernel tuning.

### Heartbeats and presence

- Heartbeats at the gateways: `40,000,000 ÷ 30 s = 1,333,333 heartbeats/s`. They must terminate at the gateway; forwarding each to a central store would be wasteful.
- Presence transitions (online/offline): `100,000,000 × 20 sessions × 2 transitions = 4,000,000,000 per day`, about `46,296/s` average and roughly `139,000/s` at a 3x peak.

### Storage

- Per day: `5 × 10^9 × 300 bytes = 1.5 TB/day`.
- 5 years: `1.5 TB × 365 × 5 = 2,737.5 TB ≈ 2.74 PB`; with 3 replicas `≈ 8.2 PB`.

### Bandwidth

- Peak delivery traffic: `520,833 × 500 bytes (message plus framing) ≈ 260 MB/s ≈ 2.1 Gbit/s`.
- Heartbeats: `1,333,333 × 50 bytes ≈ 67 MB/s ≈ 0.53 Gbit/s`. Small per packet, but a large count, which is why heartbeat intervals matter for mobile battery and server CPU.

## API

Clients use a REST API for history and setup, and a WebSocket connection for real-time traffic (RFC 6455). WebSocket frames carry JSON here for readability; production systems often use a binary encoding.

### Connect

```http
GET /v1/realtime HTTP/1.1
Host: chat.example.com
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Version: 13
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Authorization: Bearer <short-lived access token>
X-Device-Id: d_phone_7
```

After `101 Switching Protocols`, the client sends a resume frame with the last sequence it has per conversation, or a single global sync cursor:

```json
{"type": "hello", "deviceId": "d_phone_7", "syncCursor": "c_0000000188231"}
```

### Send and receive

```json
{"type": "send", "clientMsgId": "7d1e4b9a-2f0c-4a8e-9c55-0b1f3e6d2a10",
 "conversationId": "cv_901", "body": {"text": "On my way"}}
```

Server acknowledgement to the sender (this is the "sent" tick):

```json
{"type": "ack", "clientMsgId": "7d1e4b9a-...", "conversationId": "cv_901",
 "seq": 4182, "messageId": "m_1867302299001", "serverTs": "2026-11-29T10:41:07.231Z"}
```

Delivery to recipients:

```json
{"type": "message", "conversationId": "cv_901", "seq": 4182, "messageId": "m_1867302299001",
 "sender": "u_42", "body": {"text": "On my way"}, "serverTs": "2026-11-29T10:41:07.231Z"}
```

Receipts and typing:

```json
{"type": "receipt", "conversationId": "cv_901", "upToSeq": 4182, "kind": "read"}
{"type": "typing", "conversationId": "cv_901", "state": "started"}
```

Presence subscriptions are explicit and bounded:

```json
{"type": "presence.subscribe", "userIds": ["u_88", "u_91"]}
{"type": "presence", "userId": "u_88", "status": "online"}
{"type": "presence", "userId": "u_91", "status": "offline", "lastSeen": "2026-11-29T10:12:00Z"}
```

### REST

```http
GET /v1/conversations/cv_901/messages?beforeSeq=4100&limit=50
→ 200 {"messages": [...], "hasMore": true}

GET /v1/sync?cursor=c_0000000188231&limit=500
→ 200 {"events": [...], "nextCursor": "c_0000000188904", "hasMore": false}

POST /v1/conversations   {"type": "group", "members": ["u_42", "u_88", "u_91"], "title": "Launch"}
→ 201 {"conversationId": "cv_902"}
```

## Data model

| Store | Key | Fields | Access pattern |
| --- | --- | --- | --- |
| `messages` (wide-column, e.g. Cassandra or ScyllaDB) | partition `(conversation_id, bucket)`, cluster `seq DESC` | message_id, sender_id, body, server_ts, client_msg_id, deleted | Append; range read newest-first |
| `conversation_seq` (strongly consistent counter) | `conversation_id` | last_seq | Atomic increment per message |
| `dedup` (KV, TTL 24 h) | `(sender_device_id, client_msg_id)` | seq, message_id | Conditional put on send |
| `conversations` | `conversation_id` | type, title, created_at | Point read |
| `members` | partition `conversation_id`, cluster `user_id` | role, joined_at, last_read_seq | Fan-out list; read receipts |
| `user_inbox` | partition `user_id`, cluster `event_seq` | conversation_id, seq, event type | Per-user sync log for multi-device catch-up |
| `sessions` (in-memory KV, e.g. Redis) | `user_id` | set of `(device_id, gateway_id, connected_at)` | Route deliveries to gateways |
| `presence` (in-memory KV) | `user_id` | status, last_seen, gateway lease reference | Read on subscribe; write on transitions |
| `devices` | `user_id` | push tokens per device | Offline push |

The `bucket` in the message partition key (for example, one bucket per 10 days or per 100,000 messages) keeps partitions of very active group conversations from growing without bound, a problem first-party engineering posts on chat storage describe. `seq` is per conversation, gap-free in the normal case, and assigned by the server.

## High-level design

```mermaid
flowchart LR
    C1[Client devices] <-->|WebSocket over TLS| LB[L4 load balancer]
    LB <--> GW1[Gateway 1]
    LB <--> GW2[Gateway 2]
    LB <--> GWN[Gateway N]
    GW1 & GW2 & GWN --> MS[Message service<br/>seq, dedup, persist]
    MS --> SEQ[(Conversation seq)]
    MS --> MDB[(Message store)]
    MS --> INB[(User inbox logs)]
    MS --> ROUTE[Delivery router]
    ROUTE --> SESS[(Session registry<br/>user to gateways)]
    ROUTE -->|deliver to gateway| GW1 & GW2 & GWN
    ROUTE --> PUSH[Push notifier<br/>if no device online]
    GW1 & GW2 & GWN --> PRES[Presence service]
    PRES --> PKV[(Presence store)]
    PRES -->|presence events| GW1 & GW2 & GWN
```

Notice that gateways are dumb pipes holding connections; ordering, persistence and routing live in stateless services behind them, so a gateway crash loses connections but no messages.

### Critical path: sending a message to an online recipient

```mermaid
sequenceDiagram
    participant A as Sender device
    participant GA as Gateway A
    participant M as Message service
    participant S as Seq + store
    participant R as Router
    participant GB as Gateway B
    participant B as Recipient device
    A->>GA: send {clientMsgId, cv_901, text}
    GA->>M: forward (sender identity from session)
    M->>S: dedup check (sender device, clientMsgId)
    M->>S: INCR seq of cv_901 (now 4182), write message (quorum)
    M->>S: append to recipients' inbox logs
    M-->>GA: ack seq 4182
    GA-->>A: ack (sent tick)
    M->>R: deliver(cv_901, 4182, members)
    R->>R: look up sessions for each member
    R->>GB: deliver to device d_laptop_3
    GB->>B: message seq 4182
    B-->>GB: client ack seq 4182
    GB->>M: delivered receipt
    M-->>GA: receipt delivered (to sender)
    GA-->>A: delivered tick
```

Notice that the sender's "sent" tick comes only after a durable write, and the "delivered" tick only after the recipient device acknowledges, which is what makes the ticks honest.

## Deep dives

### Deep dive 1: WebSocket gateways and connection routing

**Why WebSockets.** Long polling and server-sent events can push data, but WebSockets give one full-duplex connection per device with small framing overhead, which suits frequent small messages in both directions. Mobile clients still fall back to push notifications when the OS suspends the app.

**Gateway responsibilities.** Terminate TLS, authenticate the token on connect, hold the socket, handle heartbeats, forward client frames to the message service, and accept delivery requests from the router. Nothing on a gateway is the only copy of anything important. Concurrency style matters: an event-loop or lightweight-process runtime (epoll-based servers, Go, Erlang/Elixir) handles 100,000 mostly idle connections per process far better than a thread per connection ([Application architecture and concurrency](../lessons/10-application-architecture-and-concurrency.md)). Kernel limits need raising: file descriptors, ephemeral ports on the load balancer side, socket buffer sizes.

**Session registry.** When a device connects, its gateway writes `sessions[user_id] += (device_id, gateway_id)`. The router reads that set to know where to deliver. Entries carry the gateway ID and a gateway **lease**: each gateway refreshes one key such as `gw:{id}:alive` every 10 seconds with a 30-second TTL. If a gateway dies, its lease expires and the router treats all sessions on it as gone, without needing millions of per-session deletes. This is the same lease idea covered in [Consensus and coordination](../lessons/17-consensus-and-coordination.md).

**Routing deliveries.** Two common topologies:

| Topology | How | Pros | Cons |
| --- | --- | --- | --- |
| Direct RPC to gateway | Router looks up gateway, calls it | Simple, low latency | Router must track gateway addresses; fan-out to many gateways per group message |
| Pub/sub per user or per gateway | Router publishes to `gw:{id}` channel; gateway subscribes | Decoupled; easy broadcast | Broker becomes a high-throughput dependency |

This design uses direct RPC with per-gateway batching: the router groups deliveries by gateway and sends one batch per gateway every few milliseconds, cutting call count for large groups.

**Deploys and reconnect storms.** Restarting a gateway drops 100,000 connections. If they all reconnect at once to the remaining gateways, the TLS handshakes alone spike CPU. Drain gateways gradually (tell clients to reconnect over 60 seconds with random jitter), and have clients use exponential backoff with jitter on unexpected disconnects ([Partial failure, timeouts and retries](../lessons/15-partial-failure-timeouts-and-retries.md)). A full zone loss means 10 to 15 million reconnects; at 500 handshakes per second per core, admission control at the load balancer spreads them over a few minutes rather than letting them overwhelm everything at once.

### Deep dive 2: ordering, delivery guarantees and multi-device sync

**Per-conversation sequence numbers.** Global ordering across all conversations is unnecessary and expensive. Each conversation has a counter; the message service increments it atomically when it accepts a message. Clients render by `seq`, never by device clock. Two people sending at the same instant get consecutive numbers and everyone sees the same order. The counter is a hot key only for very busy groups; at 500 members, even a lively group sends a few messages per second, far below a single key's limits. For a broadcast channel with thousands of senders, shard the sequencer by conversation onto a single leader at a time (a leader-based log), which keeps order without cross-node coordination per message ([Consistency models](../lessons/16-consistency-models.md)).

**Idempotent sends.** The client generates `clientMsgId` before sending and retries with the same ID until it receives an ack. The message service does a conditional insert on `(sender_device_id, clientMsgId)`. A retry after a lost ack returns the original `seq`. This gives exactly-once *effect* on top of an at-least-once network.

**At-least-once delivery with client dedup.** The router pushes each message to online devices. If a gateway dies mid-delivery, a device might miss it or get it twice after reconnecting. Devices drop messages whose `seq` they already have and detect gaps: if they hold 4180 and receive 4182, they fetch 4181 via sync.

**Multi-device sync.** Each user has an **inbox log**: an append-only list of events (new message in conversation X at seq N, receipt, membership change) with a per-user event sequence. Each device stores the last event sequence it processed as its `syncCursor`. On reconnect, the device calls sync with its cursor and replays everything since. This is how a laptop that was closed for a week catches up without scanning every conversation, and how a user's own sent messages appear on their other devices. The log is pruned after devices pass it or after 30 days (older history is fetched per conversation).

Writing to each recipient's inbox log is a fan-out on write, like [News feed](05-news-feed.md). For one-to-one chat the fan-out is 2; for a 500-member group it is 500 small appends, acceptable at chat volumes. For very large channels, switch to pull: devices sync the channel's own log rather than receiving per-user entries.

**Receipts.** "Read up to seq N" is a single monotonic value per member (`last_read_seq`), so one receipt covers many messages, and stale receipts arriving late cannot move it backwards. In large groups, aggregate receipts ("read by 37") instead of sending one event per reader to every member.

### Deep dive 3: presence with heartbeats

Presence looks easy (online if connected) but has two problems: detecting dead clients that never sent a close frame, and distributing status changes without an N-squared explosion.

**Detecting liveness.** TCP does not notice a phone that walked out of coverage until a write fails or a keepalive times out, which can take minutes. The client sends an application heartbeat every 30 seconds; the gateway marks the session dead after missing 2 heartbeats (60 seconds) and closes it. Both sides can also use WebSocket ping/pong control frames. The interval trades accuracy against battery: mobile radios stay powered for several seconds after each transmission, so frequent heartbeats drain batteries. Many apps send heartbeats only in the foreground and rely on push notifications in the background.

**Where heartbeats stop.** The 1.33 million heartbeats per second terminate at the gateways. The presence store sees only **transitions** (connect, disconnect, timeout), about 46,000 per second on average. Liveness of the presence entries themselves comes from the gateway lease: a presence entry says "online via gateway 17", and is valid only while gateway 17's lease is alive. If gateway 17 dies, all its users become offline when the lease expires, without the gateway having to report each one.

**Debouncing flapping.** A phone switching networks disconnects and reconnects within seconds. Publishing "offline" then "online" to every watcher is noise. The presence service delays offline transitions by a grace period (for example 15 seconds); a reconnect within that window cancels it.

**Distributing presence.** A user with 2,000 contacts going online should not trigger 2,000 pushes, most to people not looking. Clients subscribe only to the users currently visible on screen (the open conversation, the top of the conversation list), capped at, say, 100 subscriptions. The presence service keeps a subscription map `watchers[user_id] → gateways` and pushes changes only to those gateways. For large groups, show counts ("12 online") computed on demand instead of per-member status. Typing indicators are even more ephemeral: send them only to gateways with the conversation open, never persist them, and expire them after 5 seconds without an update.

| Presence approach | Store writes per second | Accuracy | Cost driver |
| --- | --- | --- | --- |
| Every heartbeat updates store | 1,333,333 | High | Store load |
| Transitions + gateway leases (chosen) | about 46,000 | Within 60 s | Lease expiry granularity |
| Client polls contacts' presence | Read-heavy | Poll interval | Wasted reads |

## Alternatives considered

| Decision | Chosen | Alternative | Reason |
| --- | --- | --- | --- |
| Transport | WebSocket + push fallback | HTTP long polling | Higher overhead per message, more connections churn |
| Transport | WebSocket | MQTT | MQTT is a good fit for constrained devices; WebSocket chosen for browser support. Both are valid |
| Ordering | Per-conversation seq | Client timestamps | Clocks disagree; order would differ per device |
| Ordering | Per-conversation seq | Global total order | Unnecessary and a throughput bottleneck |
| Message store | Wide-column, partitioned by conversation and time bucket | Relational sharded by conversation | Append-heavy, key-range reads at petabyte scale suit wide-column stores; relational works at smaller scale |
| Presence | Transitions + leases | Heartbeat writes to store | 29x more store writes |
| Delivery routing | Router RPC to gateways, batched | Pub/sub broker per user | Broker with 100 million topics is heavy; per-gateway channels are a reasonable middle ground |

## Bottlenecks and failure modes

- **Gateway crash.** 100,000 clients reconnect with jitter to other gateways and resume via sync cursor. No message loss, because messages were persisted before acks.
- **Message store slow or partitioned.** Sends cannot be acked; clients show "sending" and retry with the same `clientMsgId`. Never ack before the durable write.
- **Session registry stale.** The router delivers to a gateway that no longer has the device; the gateway reports "not here" and the router falls back to push notification. The device syncs on reconnect anyway.
- **Hot group.** A 500-member group during a live event can see 50 messages per second, producing 25,000 deliveries per second. Batch per gateway and coalesce typing indicators.
- **Reconnect storm** after a regional network blip. Load balancer admission control, client backoff with jitter, and prioritising resume over new logins.
- **Sequence counter unavailability** for one conversation's shard. Sends to conversations on that shard fail fast; other conversations are unaffected. Keep the sequencer replicated with leader failover.
- **Clock skew** affects only displayed timestamps, never order, because order uses `seq`.

## Security and abuse

1. **Authentication on connect** with short-lived tokens; the gateway re-validates when the token expires and closes the socket if the session is revoked. Never trust a `senderId` in a client frame; take identity from the authenticated session.
2. **Authorization per message.** The message service checks membership of the conversation for every send and every history read.
3. **End-to-end encryption (E2EE).** With E2EE (for example protocols in the Signal family), the server stores and routes ciphertext and cannot read messages. That changes the design: server-side search and moderation of content are impossible, multi-device requires per-device keys, and history on a new device must be transferred from another device or a client-encrypted backup. Metadata (who talks to whom, when) is still visible to the server and deserves protection.
4. **Spam and abuse.** Rate limits per sender, per new conversation creation and per group invite ([Rate limiter](03-rate-limiter.md)). Report-and-block flows; with E2EE, reports include the reported messages decrypted by the reporting client.
5. **Presence privacy.** Users can hide online status and last seen; presence subscriptions are allowed only for contacts or conversation members, so strangers cannot track activity.
6. **Attachment safety.** Uploaded files go to object storage with signed URLs scoped to conversation members; scan for malware where E2EE does not prevent it ([Security fundamentals](../lessons/14-security-fundamentals.md)).

## Operations and cost

### SLOs

| SLI | SLO |
| --- | --- |
| Send success (acked within 2 s) | 99.99% |
| Online-to-online delivery latency p99 (same region) | under 500 ms |
| Message durability | 0 lost acked messages |
| Presence staleness | 99% of transitions visible within 10 s |

### Metrics and alerts

- Concurrent connections per gateway and in total; connection rate and disconnect reasons (timeout, client close, server close).
- Send-to-ack and send-to-deliver latency histograms.
- Delivery fallback rate to push (rising means the session registry or gateways are unhealthy).
- Sync requests per minute and average events per sync (spikes indicate a reconnect storm).
- Message store write latency and error rate; sequence service latency.
- Presence store write rate, debounced transitions, subscription counts.
- Alerts: send success under 99.95% for 5 minutes, p99 delivery above 1 s, gateway lease expiries above baseline, sudden connection drop of more than 5%.

### Cost drivers

1. **Message storage** at 8.2 PB replicated over 5 years. Move old buckets to cheaper storage tiers (compressed, fewer replicas with erasure coding) since old history is rarely read.
2. **Gateway fleet** (about 500 servers) sized by concurrent connections, not traffic. Better per-connection memory and TLS session resumption reduce server count.
3. **Cross-zone and cross-region traffic** between gateways and services.
4. **Push notifications** are free from platform providers, but the infrastructure to send hundreds of millions per day is not.

## Evolution

**At 10x (400 million concurrent connections).** About 5,000 gateways. The session registry and presence store become large in-memory clusters sharded by user. Message storage grows 15 TB per day, which makes tiering and compaction tuning a constant activity. Batching and binary framing become essential to keep CPU in check.

**At 100x or global.** Users are homed in regions; each conversation is owned by one region (often the creator's), which assigns its sequence numbers. Cross-region conversations route sends to the owning region, accepting an extra 100 ms for those, or use a design where each region sequences locally and merges, which gives up identical ordering. The [Multi-region architecture](../lessons/22-multi-region-architecture.md) lesson and the advanced multi-region chat project explore these trade-offs. Very large broadcast channels become a separate product built on pull-based logs rather than per-user fan-out.

## Interview-style questions

1. Why use per-conversation sequence numbers instead of timestamps?
<details><summary>Answer</summary>

Device clocks disagree and can jump, so two devices could order the same messages differently. A server-assigned, per-conversation counter gives one order that every participant sees, and lets clients detect gaps (holding 4180 and receiving 4182 means 4181 is missing). It avoids the cost of a global order, which no requirement needs.

</details>

2. The sender's phone loses connection right after sending. Did the message go through? How does the client find out without creating a duplicate?
<details><summary>Answer</summary>

The client keeps the message in a pending state with its `clientMsgId` and resends after reconnecting. The server's dedup check on `(device, clientMsgId)` either finds the original and returns its `seq` (it had gone through) or accepts it now. Either way exactly one message exists, and the client marks it sent when the ack arrives.

</details>

3. A gateway with 100,000 connections crashes. Walk through what happens.
<details><summary>Answer</summary>

Clients see the socket close or heartbeats fail and reconnect with backoff and jitter; the load balancer sends them to healthy gateways. The dead gateway's lease expires within 30 s, so the router stops sending to it and presence marks its users offline after the grace period unless they reconnect first. Reconnected devices sync from their cursors and receive anything missed. Acked messages were persisted, so nothing is lost.

</details>

4. How would you keep presence from overloading the system?
<details><summary>Answer</summary>

Terminate heartbeats at gateways and only write transitions to the presence store; derive bulk offline transitions from gateway lease expiry; debounce quick disconnect-reconnect cycles; and push presence only to clients that subscribed to specific users currently on screen, with a cap. Large groups get aggregated counts.

</details>

5. What changes if the product requires end-to-end encryption?
<details><summary>Answer</summary>

The server stores ciphertext only, so server-side search, content moderation and link previews generated on the server go away. Each device has its own keys, so sending to a user means encrypting for each of their devices (or using a group key scheme). New devices cannot download readable history from the server unless the user restores a client-encrypted backup or transfers from another device. Routing, ordering and presence designs stay the same.

</details>

## Further reading

- [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455) — handshake, framing, and ping/pong control frames.
- [How Discord Stores Trillions of Messages (Discord)](https://discord.com/blog/how-discord-stores-trillions-of-messages) — partitioning by channel and time bucket, and hot-partition lessons.
- [How Discord Scaled Elixir to 5,000,000 Concurrent Users (Discord)](https://discord.com/blog/how-discord-scaled-elixir-to-5-000-000-concurrent-users) — fan-out and gateway design on the BEAM.
- [Real-time Messaging (Slack Engineering)](https://slack.engineering/real-time-messaging/) — channel servers, gateway servers and presence in a large chat system.
- [Signal Protocol documentation](https://signal.org/docs/) — specifications for end-to-end encrypted messaging, including multi-device considerations.
- [Apple: Sending notification requests to APNs](https://developer.apple.com/documentation/usernotifications/sending-notification-requests-to-apns) — the offline fallback channel for iOS.
- Course lessons: [Application architecture and concurrency](../lessons/10-application-architecture-and-concurrency.md), [Consistency models](../lessons/16-consistency-models.md), [Multi-region architecture](../lessons/22-multi-region-architecture.md).
