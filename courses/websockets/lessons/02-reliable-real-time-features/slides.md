<!-- layout: title -->
# Reliable Real-Time Features with WebSockets
## Design for recovery, not just delivery

Rooms and event contracts · Reconnects and backpressure · A live status feature

???
A WebSocket gives the browser and server a bidirectional path after an HTTP-based opening handshake. This lesson focuses on the application rules that make a real-time feature dependable when that path is slow or interrupted.

---

<!-- layout: statement -->
# A connection is a delivery path—not the source of truth

Keep authoritative state on the server.

- On join or reconnect, send a current snapshot.
- Attach a version so clients can ignore stale state.
- Treat the connection as temporary; it may close or become unresponsive.

???
WebSocket messages can flow in either direction while a connection is open, but the connection does not guarantee durable history. A client that reconnects should recover from server state instead of assuming it received every event.

---

<!-- layout: statement -->
# Choose the transport that fits the interaction

| Approach | Direction | Useful when | Recovery consideration |
|---|---|---|---|
| Short polling | Client asks repeatedly | Updates are infrequent or simple | Each request can ask for current state; the interval adds delay |
| Server-sent events | Server to client | The browser mainly receives a stream | Client actions need another mechanism |
| WebSockets | Both directions | Clients and server exchange events interactively | The application defines reconnect and recovery |

???
A dashboard that only receives updates may work well with server-sent events. Chat and collaborative features often need two-way communication, which WebSockets support. None of these transports automatically makes events durable.

---

<!-- layout: statement -->
# Define rooms and event contracts

- A **room** is an application-level grouping; the server tracks membership.
- `room.join` asks to subscribe; validate the room and authorize the sender.
- `status.set` is a client command; validate its fields and permissions.
- `status.snapshot` is server-confirmed state: room, value, and version.
- Use `system.error` to explain rejected requests.

???
Event names and rooms are application conventions, not WebSocket protocol commands. Treat parsed messages as untrusted input, and never treat a client-provided room name as proof of authorization. Keeping commands separate from server-confirmed state avoids showing an update as accepted before validation.

---

<!-- layout: statement -->
# Join, update, and recover from server state

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant R as Status state
    B->>S: WebSocket opening handshake
    S-->>B: Upgrade accepted
    B->>S: room.join
    S->>R: Read current state
    S-->>B: status.snapshot with version
    B->>S: status.set
    S->>R: Update value and version
    S-->>B: Broadcast status.snapshot


```
???
The opening handshake establishes the WebSocket connection; the application exchange starts afterward. On joining, the server returns a snapshot, then broadcasts updated snapshots when it accepts changes. In this example, state and its integer version live in one server process, so a restart resets them.

---

<!-- layout: statement -->
# Reconnects, heartbeats, and ordering

- Retry after a delay; exponential backoff and jitter reduce synchronized retry bursts.
- Bound the delay, and reset retries only after the connection stays healthy for a while.
- After reconnecting, rejoin rooms and request a fresh snapshot.
- Use Ping/Pong to detect some unresponsive connections; Pong does not prove application health.
- For durable history, use event IDs or a cursor and define replay or resynchronization.

???
The example uses a bounded exponential delay with jitter and resets its retry counter after a sustained connection. A fresh snapshot is enough when the latest status matters more than intermediate values. Chat or audit history needs a durable recovery strategy rather than a snapshot alone.

---

<!-- layout: statement -->
# Protect slow consumers with backpressure policy

**Backpressure** happens when data arrives faster than a peer can consume it.

- Watch queued data; unbounded sending can grow memory use.
- For replaceable status updates, coalesce or send the newest snapshot.
- The example closes a peer above a chosen 64 KiB buffer threshold.
- After reconnecting, that peer receives the latest snapshot.
- For chat, do not silently drop messages; persist and recover them.

???
The WebSocket API exposes buffered data information, but it does not choose an overload policy for your application. A status snapshot can replace older unsent snapshots because the latest value is what matters. The example threshold is a teaching policy, not a universal recommendation.

---

<!-- layout: statement -->
# Build and run the live status example

The lesson's `server.mjs` serves a page at `/` and accepts WebSockets at `/live`.

```bash
mkdir realtime-status
cd realtime-status
npm init -y
npm install ws
# Save the complete server implementation as server.mjs
node server.mjs


Open `http://localhost:3000` in two tabs. Update the status in one tab and confirm both show the same value and version.

```
???
The server validates the room and status value, updates its in-memory state, increments a version, and broadcasts a snapshot to room members. The browser rejoins and receives the current snapshot after reconnecting. This local example has no authentication or durable storage, so do not treat it as production-ready.

---

<!-- layout: statement -->
# Trade-offs and common failure modes

- A snapshot restores current status, not every transition that happened offline.
- A reconnect is not a transaction: a command may have been processed even if its reply was lost.
- Use request IDs and record processed IDs when important commands must not apply twice.
- Do not broadcast to everyone or trust client-provided fields and room names.
- One process and in-memory state do not provide durable state or cross-instance distribution.

???
The example is designed to show the latest status, so missing an intermediate value is an intentional trade-off. For important commands, request IDs let the server recognize retries and help the client reconcile results. Production deployments also need authentication, authorization, appropriate limits, secure WebSockets, and shared state or distribution when using multiple instances.

---

<!-- layout: recap -->
# Make recovery part of the feature

1. Define rooms, event meanings, validation, and permissions.
2. Keep authoritative state on the server and version snapshots.
3. Reconnect with bounded backoff and jitter; rejoin and resynchronize.
4. Choose an explicit policy for heartbeats, slow consumers, and durable history.
5. Practise: run the example in two tabs, disconnect one, reconnect, and observe the snapshot and version.

???
A reliable real-time feature is more than an open socket: it needs clear contracts and a recovery path. Practise by testing a disconnect and reconnect, then consider what would change if every status transition had to be preserved. Use those requirements to choose between snapshots and durable event replay.
