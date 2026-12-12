<!-- layout: title -->
# The WebSocket Connection Model

**A persistent, bidirectional channel—when your feature needs one**

- Compare polling, long polling, SSE, and WebSockets
- Trace the handshake, messages, and connection lifecycle
- Recognize what the protocol does—and does not—guarantee

???
Start with the interaction your feature needs, not with a preference for a particular technology. This lesson follows a connection from its opening handshake through messages and shutdown, then considers the application responsibilities that remain.

---

<!-- layout: statement -->
# One channel, three layers

1. **Handshake:** negotiate an HTTP-to-WebSocket protocol upgrade.
2. **Protocol:** exchange frames, grouped into messages.
3. **Application:** define identity, permissions, meaning, and recovery.

> The channel enables communication; it does not define your chat room or store your messages.

???
A WebSocket begins with an HTTP-based opening handshake and, if accepted, changes the protocol used on that connection. Keep the protocol’s communication role separate from application features such as authorization, persistence, and reconnect behavior.

---

<!-- layout: statement -->
# Choose the interaction model that fits

| Approach | Communication shape | A useful fit |
|---|---|---|
| Short polling | Repeated client requests | Infrequent updates or simplicity |
| Long polling | Held request, then another request | Event-like delivery over HTTP |
| SSE | Persistent server-to-client stream | One-way updates |
| WebSocket | Persistent, bidirectional messages | Interactive exchange in both directions |

```mermaid
flowchart LR
  P["Short polling: client asks repeatedly"] -->|HTTP response| C[Client]
  L["Long polling: request waits"] -->|Response, then another request| C
  S["SSE: server sends events"] -->|One-way event stream| C
  W["WebSocket: either side sends"] <--> C


???
Polling can be a sensible choice when changes are infrequent or can wait; short intervals trade more requests for less waiting. SSE is a persistent server-to-client stream, while WebSockets support communication in both directions over a connection.
```

---

<!-- layout: statement -->
# The classic HTTP/1.1 handshake

**Client request**

http
GET /updates HTTP/1.1
Host: example.test
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Key: aBase64EncodedNonce==
Sec-WebSocket-Version: 13


**If accepted:** `101 Switching Protocols` with `Sec-WebSocket-Accept`

- The accept value is computed from the key and a protocol-defined GUID.
- The key is a nonce, **not** a password or proof of identity.
- Check origin, identity, permissions, path, and requested subprotocol as appropriate.

???
The classic RFC 6455 HTTP/1.1 exchange requests an upgrade, and a successful server response confirms it with status 101 and the accept value. That calculation confirms the handshake mechanism, not who the user is; authentication and authorization remain application responsibilities.

---

<!-- layout: statement -->
# Frames, messages, and lifecycle

- **Frames** are protocol units; application code usually receives complete text or binary **messages**.
- A message may span multiple frames. Control frames include close, ping, and pong.
- Browser states: `CONNECTING` → `OPEN` → `CLOSING` → `CLOSED`.
- Send application data only when the connection is `OPEN`.
- Messages arrive in connection order; asynchronous handlers can finish out of order.
- Reconnecting creates a new connection—not a durable history. Use IDs, sequence numbers, acknowledgements, or a log when needed.

???
Frames are the protocol’s units, while browser application code generally works with completed messages. Ordering on one connection does not force concurrently processed handlers to finish in order, and it does not create a history across reconnects.

---

<!-- layout: statement -->
# A runnable echo exchange

Install `ws`, then save these as `server.mjs` and `client.mjs`:

```bash
npm init -y && npm install ws


js
// server.mjs
import { WebSocketServer } from "ws";
const server = new WebSocketServer({ port: 8080 });
server.on("connection", (socket) => {
  socket.on("message", (data) => socket.send(`echo: ${data}`));
});


js
// client.mjs
import WebSocket from "ws";
const socket = new WebSocket("ws://localhost:8080");
socket.on("open", () => socket.send("hello"));
socket.on("message", (data) => {
  console.log(data.toString()); // echo: hello
  socket.close();
});


Run `node server.mjs` in one terminal and `node client.mjs` in another.

???
The client’s open event means it can send application messages, and the server echoes the message it receives. This small example demonstrates a connection and exchange; it does not add authentication, persistence, rooms, or production connection limits.
```

---

<!-- layout: statement -->
# What the channel does not guarantee

| The connection provides | Your application still designs |
|---|---|
| Bidirectional message exchange | Authentication, authorization, and validation |
| Ordering on one connection | Ordering across reconnects or async work |
| A close process | Durable processing or proof a command succeeded |
| A transport for updates | Retry, deduplication, and missed-event recovery |

**Operations to plan for:** live connection counts, server restarts, routing across instances, heartbeats, and slow consumers.

???
A successful send is not proof that the peer stored or acted on a command, and reconnecting may lead to a retried command being seen twice. Important actions may need acknowledgements and idempotency, while a deployment also needs a plan for live connections and server restarts.

---

<!-- layout: statement -->
# Practical edge cases and common mistakes

- **Reconnects:** the browser WebSocket API does not reconnect automatically; define retry and resume behavior.
- **Health:** a connection may look open locally while the peer or network path is unusable; heartbeat timeouts are a policy choice.
- **Slow consumers:** browser WebSocket has no built-in receive-side backpressure; limit, coalesce, drop, or disconnect by policy.
- **Security:** check origin where appropriate; authenticate and authorize separately. Use `wss://` for transport encryption.
- **Masking is not encryption.** Client frames are masked by protocol requirement; masking does not protect data.

???
Browser JavaScript does not expose methods for sending protocol ping frames, so heartbeat implementation depends on the server and application design. Also plan what to do when producers outpace consumers; the right policy depends on whether updates are replaceable snapshots, events, or commands.

---

<!-- layout: statement -->
# Practise the design decision

For each feature, pick a communication model and explain why:

1. A report refreshed once per minute.
2. A live deployment log sent from server to browser.
3. A collaborative whiteboard where participants send edits and receive others’ edits.

Then sketch a chat reconnect policy:

- What happens to unsent messages?
- How does the client learn what it missed?
- How does it avoid applying a retried command twice?

???
A useful explanation connects the direction and frequency of updates to the communication model, rather than declaring one transport universally best. For reconnects, be explicit about missed events, unsent work, and duplicate commands; the protocol does not decide those application rules for you.

---

<!-- layout: recap -->
# Recap: choose the simplest model that fits

- **Polling** and **long polling** use repeated HTTP requests; **SSE** streams server-to-client events; **WebSockets** are bidirectional.
- The classic HTTP/1.1 handshake upgrades the connection; it is **not authentication**.
- Frames carry messages; ordering, durability, authorization, reconnects, and backpressure need application design.
- Practise by matching a feature to its communication pattern and writing down its recovery rules.

**Further reading:** RFC 6455 · WHATWG WebSockets · MDN WebSocket API · WHATWG Server-sent events · `ws` documentation

???
The key decision is whether an open, bidirectional channel is valuable enough to justify managing its lifecycle. Keep transport behavior distinct from application guarantees, and make recovery, security, and load policies explicit when the feature needs them.
