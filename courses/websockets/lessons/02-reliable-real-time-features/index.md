---
title: "Reliable Real-Time Features with WebSockets"
slug: "02-reliable-real-time-features"
number: 2
module: "reliable-real-time-features"
summary: "Design message contracts, manage reconnects and backpressure, and build a small live status feature."
objectives:
  - "Define room and event contracts for a WebSocket feature."
  - "Explain reconnects, heartbeats, message ordering, and backpressure."
  - "Build and run a live status feature that restores its latest state after reconnecting."
prerequisites: []
estimatedMinutes: 55
status: "draft"
sources:
  - title: "The WebSocket Protocol, RFC 6455"
    url: "https://www.rfc-editor.org/rfc/rfc6455"
  - title: "MDN WebSocket API"
    url: "https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API"
  - title: "WHATWG WebSockets Standard"
    url: "https://websockets.spec.whatwg.org/"
---


## Why this matters

Imagine a support dashboard showing that a service is healthy. An operator changes its status to “Investigating.” One colleague sees the update immediately; another loses connectivity for a few seconds and still sees “Healthy” after reconnecting. A third tab is on a slow network and accumulates updates until it becomes unresponsive. A persistent connection alone does not solve these problems. The feature needs rules for state, recovery, and slow consumers.

WebSockets provide a bidirectional connection after an HTTP-based opening handshake. They let either endpoint send messages without waiting for a new HTTP request. But the protocol does not define your application’s rooms, event meanings, authorization, durable history, or recovery policy. Those are design decisions.

The transport choice still matters:

| Approach | Direction | Useful when | Recovery concern |
|---|---|---|---|
| Short polling | Client asks repeatedly | Updates are infrequent or simple | Each request asks for current state; polling interval adds delay |
| Server-sent events (SSE) | Server to client | The browser mainly receives a stream | Client-to-server actions use another mechanism |
| WebSockets | Both directions | Clients and server exchange events interactively | The application must define reconnect and state recovery |

Choose the simplest mechanism that fits the interaction. A dashboard that only receives updates may work well with SSE. A chat or collaborative editor usually needs two-way communication. Neither WebSockets nor SSE automatically makes events durable.

## Mental model

Treat a WebSocket connection as a temporary delivery path, not as the source of truth. It can carry messages while open, but a browser can sleep, a network can change, or a server can restart. When the path returns, the application needs a way to discover what it missed.

For a live status feature, keep the authoritative status on the server. On connection, the client joins a room and receives a snapshot. Later changes arrive as events. Each snapshot or event carries a version so the client can ignore stale data. If a client disconnects, it reconnects and asks for a fresh snapshot rather than assuming it received every event.

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as Server
    participant R as Status state
    B->>S: WebSocket opening handshake
    S-->>B: Upgrade accepted
    B->>S: room.join
    S->>R: Read current state
    S-->>B: status.snapshot
    B->>S: status.set
    S->>R: Update value and version
    S-->>B: status.snapshot
```

The opening handshake establishes the WebSocket connection; application messages come after it. In this lesson, `room.join`, `status.set`, and `status.snapshot` are application-level names, not WebSocket protocol commands.

The animation below uses frames with a caption, highlighted participants, and a duration in milliseconds.

```json
{
  "frames": [
    {
      "caption": "The browser opens a WebSocket connection.",
      "highlight": ["browser", "server"],
      "durationMs": 800
    },
    {
      "caption": "The browser joins the status room.",
      "highlight": ["browser", "server", "status-room"],
      "durationMs": 800
    },
    {
      "caption": "The server replies with the current snapshot.",
      "highlight": ["server", "status-state", "browser"],
      "durationMs": 1000
    }
  ]
}
```

## Rooms, events, and message contracts

A room is an application-level grouping used to direct messages to a set of connections. For example, a chat service might have `room.join` and `room.leave` events, then broadcast a message only to members of the relevant room. A room is not a built-in WebSocket feature. Your server must track membership and remove disconnected clients.

Define the contract before writing handlers. For each event, specify its type, required fields, validation, and who may send it. A compact contract for the example is:

| Direction | Event | Fields | Meaning |
|---|---|---|---|
| Client → server | `room.join` | `room` | Subscribe to the permitted status room |
| Client → server | `status.set` | `value` | Request a new status value |
| Server → client | `status.snapshot` | `room`, `value`, `version` | Current authoritative state |
| Server → client | `system.error` | `message` | Explain a rejected request |

JSON is a convenient choice, but it is not a WebSocket requirement. Validate parsed messages as untrusted input: check the event type, field types, lengths, and whether the sender is allowed to perform the action. Do not treat a requested room name as proof of authorization. A production application should authenticate users and check access to each room and action.

Give events stable meanings. A `status.set` request is a command; a `status.snapshot` is server-confirmed state. Keeping those ideas separate prevents the client from displaying a change as accepted before the server validates it. If the server rejects a request, report that clearly rather than silently pretending it succeeded.

For the example, state lives in one server process and has one integer version. That is enough to demonstrate ordering, but it is not durable storage. A restart resets the value and version. Multiple server instances would need shared state and a strategy for distributing updates between instances. A chat product with message history would also need persistence; reconnecting to a current snapshot cannot reconstruct old messages.

## Reconnects, heartbeats, and backpressure

A reconnect loop should wait after a failed connection instead of retrying continuously. Exponential backoff increases the delay across repeated failures; jitter adds randomness so many clients are less likely to retry at precisely the same time. Set an upper bound so the wait does not grow without limit. Reset the retry counter only after the connection has remained healthy for a while; resetting immediately on every brief open can create a rapid retry loop during a flapping connection.

After reconnecting, rejoin the required rooms and recover state. The example requests a fresh snapshot. That is suitable for a status value, where the latest state matters more than every intermediate change. For chat, collaborative editing, or audit history, a snapshot alone is not enough: use durable event identifiers, a cursor or sequence number, and a defined replay or resynchronization process.

Heartbeats help detect connections that no longer respond. WebSocket control frames include Ping and Pong. The server can periodically send a Ping and decide what to do if the expected response does not arrive. The `ws` library automatically sends Pong in response to Ping by default; the code below uses that behavior and tracks Pong events. Heartbeat intervals and timeout policies are application choices, not universal protocol defaults.

```mermaid
stateDiagram-v2
    [*] --> Connecting
    Connecting --> Open: connection established
    Connecting --> Waiting: connection fails
    Open --> Waiting: connection closes
    Open --> Open: heartbeat response received
    Waiting --> Connecting: backoff timer expires
    Waiting --> [*]: application stops
```

Backpressure occurs when a sender produces data faster than a recipient can consume it. Sending without limits can allow queued data and memory use to grow. The WebSocket API exposes buffered data information, but does not choose your overload policy. Options include dropping replaceable updates, coalescing them into a newer snapshot, pausing production, or closing a persistently slow connection so it can reconnect and recover.

For a status dashboard, the newest snapshot can replace older unsent snapshots. For chat, silently dropping a message is generally unacceptable; persist it and let the client recover from a cursor. The example uses a deliberately chosen buffer threshold and closes a slow connection. It is a demonstration policy, not a recommended universal number.

```mermaid
flowchart TD
    A[State changes] --> B{Peer buffer below app threshold?}
    B -->|Yes| C[Send snapshot]
    B -->|No| D[Close slow connection]
    D --> E[Client reconnects]
    E --> F[Send current snapshot]
```

## Build a live status feature

The worked example uses Node.js and the `ws` package. It serves one page and accepts WebSocket connections at `/live`. Every browser joins the `status` room. A user can submit a new value, and the server broadcasts the updated snapshot. Reconnecting clients receive the latest in-memory snapshot.

Assumptions and limits: this is a local teaching example with no authentication, one server process, and volatile state. The server accepts only one room and status values of at most 80 JavaScript string code units. It deliberately limits WebSocket message payloads and uses a 64 KiB buffered-data threshold as example policies. Neither limit is a protocol default or a universal recommendation. Put authentication, authorization, persistence, and deployment-specific limits in place before adapting this to a real service.

Create a directory, install the dependency, and save the following as `server.mjs`:

```sh
mkdir realtime-status
cd realtime-status
npm init -y
npm install ws
```

```js
import { createServer } from "node:http";
import { WebSocket, WebSocketServer } from "ws";

const page = `<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Live status</title></head>
<body>
  <h1>Live status</h1>
  <p id="connection">Connecting…</p>
  <p>Current status: <output id="current">Waiting for snapshot</output></p>
  <label>New status <input id="value" maxlength="80"></label>
  <button id="send">Update</button>
  <p id="notice"></p>
  <script>
    const connection = document.querySelector("#connection");
    const current = document.querySelector("#current");
    const input = document.querySelector("#value");
    const notice = document.querySelector("#notice");
    let socket;
    let retry = 0;
    let lastVersion = -1;

    function connect() {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(scheme + "://" + location.host + "/live");

      socket.addEventListener("open", () => {
        connection.textContent = "Connected";
        socket.send(JSON.stringify({ type: "room.join", room: "status" }));
        setTimeout(() => {
          if (socket.readyState === WebSocket.OPEN) retry = 0;
        }, 10000);
      });

      socket.addEventListener("message", (event) => {
        let message;
        try {
          message = JSON.parse(event.data);
        } catch {
          notice.textContent = "Received an unreadable message.";
          return;
        }

        if (message.type === "status.snapshot" &&
            Number.isInteger(message.version) &&
            message.version >= lastVersion) {
          lastVersion = message.version;
          current.textContent = message.value;
          notice.textContent = "Version " + message.version;
        } else if (message.type === "system.error") {
          notice.textContent = message.message;
        }
      });

      socket.addEventListener("close", () => {
        connection.textContent = "Disconnected; reconnecting…";
        const base = Math.min(1000 * (2 ** retry), 30000);
        retry += 1;
        const delay = Math.floor(base * (0.5 + Math.random()));
        setTimeout(connect, delay);
      });

      socket.addEventListener("error", () => socket.close());
    }

    document.querySelector("#send").addEventListener("click", () => {
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "status.set", value: input.value }));
        notice.textContent = "Update sent; waiting for server confirmation.";
      } else {
        notice.textContent = "Not connected; try again after reconnect.";
      }
    });

    connect();
  </script>
</body>
</html>`;

const httpServer = createServer((request, response) => {
  if (request.url === "/") {
    response.writeHead(200, { "content-type": "text/html; charset=utf-8" });
    response.end(page);
  } else {
    response.writeHead(404);
    response.end("Not found");
  }
});

const wss = new WebSocketServer({
  server: httpServer,
  path: "/live",
  maxPayload: 1024
});

const rooms = new Map([["status", new Set()]]);
let value = "All systems operational";
let version = 0;
const maxBufferedBytes = 64 * 1024;

function send(peer, message) {
  if (peer.readyState === WebSocket.OPEN) {
    peer.send(JSON.stringify(message));
  }
}

function snapshot() {
  return { type: "status.snapshot", room: "status", value, version };
}

function broadcast(message) {
  for (const peer of rooms.get("status")) {
    if (peer.readyState !== WebSocket.OPEN) continue;
    if (peer.bufferedAmount > maxBufferedBytes) {
      peer.close(1013, "Slow consumer");
      continue;
    }
    send(peer, message);
  }
}

wss.on("connection", (peer) => {
  peer.isAlive = true;
  peer.on("pong", () => { peer.isAlive = true; });

  peer.on("message", (raw) => {
    let message;
    try {
      message = JSON.parse(raw.toString());
    } catch {
      send(peer, { type: "system.error", message: "Invalid JSON." });
      return;
    }

    if (message?.type === "room.join") {
      if (message.room !== "status") {
        send(peer, { type: "system.error", message: "Unknown room." });
        return;
      }
      rooms.get("status").add(peer);
      send(peer, snapshot());
      return;
    }

    if (message?.type === "status.set") {
      if (!rooms.get("status").has(peer)) {
        send(peer, { type: "system.error", message: "Join the room first." });
        return;
      }
      if (typeof message.value !== "string" ||
          message.value.trim().length === 0 ||
          message.value.length > 80) {
        send(peer, { type: "system.error", message: "Use 1–80 characters." });
        return;
      }
      value = message.value.trim();
      version += 1;
      broadcast(snapshot());
      return;
    }

    send(peer, { type: "system.error", message: "Unknown event." });
  });

  peer.on("close", () => {
    for (const members of rooms.values()) members.delete(peer);
  });
});

const heartbeat = setInterval(() => {
  for (const peer of wss.clients) {
    if (peer.readyState !== WebSocket.OPEN) continue;
    if (peer.isAlive === false) {
      peer.terminate();
      continue;
    }
    peer.isAlive = false;
    peer.ping();
  }
}, 30000);
heartbeat.unref();

httpServer.listen(3000, () => {
  console.log("Listening on http://localhost:3000");
});
```

Run it:

```sh
node server.mjs
```

Expected terminal output:

```text
Listening on http://localhost:3000
```

Open `http://localhost:3000` in two browser tabs. Both should receive the initial snapshot. Enter “Investigating” in one tab and choose **Update**. Both tabs should display the new value and the same incremented version. To test recovery, close a tab’s network connection temporarily or stop and restart the server. After reconnecting to the running server, the page rejoins and receives its current snapshot. Restarting the process resets this example’s in-memory value and version; that is an intentional limitation, not durable recovery.

The client ignores snapshots whose version is lower than the last one it displayed. WebSocket messages are ordered on an individual connection, but versions are still useful when state can arrive through multiple paths or when application logic changes. Here, one process increments versions in sequence. A multi-instance service needs a shared ordering strategy rather than independent counters.

The second animation follows the slow-consumer recovery path:

```json
{
  "frames": [
    {
      "caption": "A slow peer has more data buffered than the app allows.",
      "highlight": ["server", "slow-peer"],
      "durationMs": 900
    },
    {
      "caption": "The server closes that connection rather than queueing indefinitely.",
      "highlight": ["server", "close-policy"],
      "durationMs": 900
    },
    {
      "caption": "After reconnecting, the peer receives the latest snapshot.",
      "highlight": ["slow-peer", "server", "status-snapshot"],
      "durationMs": 1100
    }
  ]
}
```

## Worked example

Start with a small case involving Rooms, events and message contracts, Reconnects, heartbeats and backpressure. State the input and the expected outcome. Apply the main idea one step at a time, recording each intermediate result. Check the final outcome against the original requirement and explain why the steps are correct.

## Trade-offs and failure modes

The example optimizes for “show the latest status.” It does not guarantee that every intermediate status is observed. If the value changes from “Healthy” to “Investigating” to “Resolved” while a client is offline, that client may reconnect and see only “Resolved.” This is correct for a replaceable snapshot and incorrect for a workflow that must record every transition.

A reconnect is also not a transaction. The server may process a command even if the connection drops before its response reaches the client. If a client blindly resends a non-idempotent command, it may apply the action twice. For important commands, attach a client-generated request ID, record processed IDs, and return a result the client can reconcile. For durable streams, persist events and define acknowledgement and replay behavior.

Heartbeats detect some dead connections but do not prove that an application is healthy. A Pong says the connection responded to a control frame; it does not prove that a database is available or a queued job completed. Set operational timeouts with the expected network and infrastructure in mind. Proxies may also impose idle timeouts, so deploy and test through the same path used by real clients.

Finally, every connection consumes resources. Authenticate connections, validate origin where appropriate for browser deployments, authorize room membership, cap message sizes, and plan for connection limits. Use secure WebSockets (`wss`) in production. If state is shared across instances, use shared storage and a distribution mechanism; an in-memory room map only reaches clients connected to that process.

## Common mistakes

- **Assuming reconnect restores missed messages.** A new connection is a new delivery path. Explicitly request a snapshot or resume from a durable cursor.
- **Broadcasting every update to every client.** Filter by room and authorize membership. Otherwise users can receive data they should not see.
- **Trusting client-provided fields.** Validate type, length, room, and permissions on the server. Browser validation improves usability but is not a security boundary.
- **Retry

## In an interview

Restate the problem and constraints first. Explain a simple baseline, then show how the module's main technique improves correctness, clarity, or reliability. Trace a small example and discuss boundary cases. Finish by explaining the trade-off you would monitor in production.

## Practice

1. Explain rooms, events and message contracts and give a small example.
2. Change one assumption and predict what changes.
3. Add a failure case and explain how you would detect and recover from it.

> [!TIP]
> **Answer:** State the assumptions, show the intermediate steps, and check both a normal case and a meaningful edge case.

## Recap

- Identify the input and constraints before choosing a technique.
- Apply rooms, events and message contracts with explicit assumptions.
- Compare options by correctness, cost, and failure handling.
- Verify the result with a repeatable check.

## Further reading

- [The WebSocket Protocol, RFC 6455](https://www.rfc-editor.org/rfc/rfc6455)
- [MDN WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API)
- [WHATWG WebSockets Standard](https://websockets.spec.whatwg.org/)
