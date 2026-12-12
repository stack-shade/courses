---
title: "The WebSocket Connection Model"
slug: "01-connection-model"
number: 1
module: "connection-model"
summary: "Understand when persistent connections help, how the WebSocket handshake upgrades an HTTP connection, and what happens to frames and messages over a connection’s lifecycle."
objectives:
  - "Explain why repeated HTTP polling can be inefficient for frequently changing data."
  - "Describe the classic HTTP/1.1 WebSocket handshake and what it does not provide."
  - "Distinguish WebSocket frames from messages and recognize key lifecycle states."
  - "Identify practical connection, ordering, and heartbeat edge cases."
prerequisites: []
estimatedMinutes: 25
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

Imagine a support dashboard that shows new customer messages. A browser loads the page, then asks the server for updates every second. If nothing has changed, the server still has to receive and answer each request. If a message arrives just after a poll, the browser waits until its next request to learn about it. Shortening the interval may reduce that wait, but creates more requests. Lengthening it reduces requests, but makes updates feel slower.

WebSockets offer another connection model: after an HTTP-based opening handshake, the client and server can exchange messages in either direction over one connection. The server can send an update when it has one, without waiting for the client to ask again.

That does not make WebSockets the right choice for every application. They add connection lifecycle work, and they do not make data durable or guarantee that an application will process messages successfully. The useful decision is not “WebSockets are faster.” It is: **does this feature benefit from an open, bidirectional channel enough to justify managing it?**

## Mental model

Think of a WebSocket as a conversation that begins with a request to change protocols. The initial exchange uses HTTP; once the server accepts the upgrade, both sides use the WebSocket protocol on that connection. Each side can send data independently while the connection remains usable.

Keep three layers separate:

1. **Handshake:** negotiates whether the connection changes from HTTP to WebSocket.
2. **Protocol:** carries frames, which are grouped into messages.
3. **Application:** decides what a message means, who may send it, and what to do if it is missed or duplicated.

The protocol provides a communication channel. It does not define your chat room membership, message storage, permissions, or reconnect strategy.

## When polling is not enough

With ordinary polling, a client sends a new HTTP request on a schedule. This is often a good fit for data that changes infrequently, pages where updates can wait, or systems that benefit from familiar request-response handling. Each request has HTTP overhead, and the client may ask when no new data exists.

Long polling reduces the gap between checks: the server can hold a request until it has data or a timeout condition, then the client makes another request. It can be useful where a persistent bidirectional channel is unsuitable, but it still involves repeated HTTP requests and usually requires a new request after a response.

Server-sent events (SSE) provide a persistent stream of server-to-client events over HTTP. They fit one-way updates such as a live status feed. The client can still send commands through ordinary HTTP requests, but the event stream itself is not a two-way channel.

| Approach | Direction of updates | Typical shape | Useful when |
|---|---|---|---|
| Short polling | Client asks; server answers | Repeated HTTP requests | Updates are infrequent or simplicity matters |
| Long polling | Client asks; server answers later | A held request, followed by another request | You want event-like delivery over HTTP |
| SSE | Server to client | Persistent HTTP event stream | Updates are one-way |
| WebSocket | Both directions | Persistent connection with messages | Both sides need to exchange updates interactively |

No row wins universally. Consider the deployment environment, expected connection counts, intermediary behavior, message frequency, and how much operational complexity the feature can support. A small dashboard that refreshes every minute may be simpler with polling. Collaborative editing, where clients send edits and receive others’ edits, is a stronger candidate for WebSockets.

```mermaid
flowchart LR
  P[Short polling: client asks repeatedly] -->|HTTP response| C[Client]
  L[Long polling: client request waits] -->|HTTP response, then another request| C
  S[SSE: server sends events] -->|One-way event stream| C
  W[WebSocket: either side sends] <--> C
```

## The WebSocket handshake

For the classic HTTP/1.1 handshake defined by RFC 6455, the client sends an HTTP `GET` request with upgrade-related headers. A simplified request looks like this:

```http
GET /updates HTTP/1.1
Host: example.test
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Key: aBase64EncodedNonce==
Sec-WebSocket-Version: 13
```

The key is a nonce encoded in Base64. It is not a password. A successful classic handshake receives a `101 Switching Protocols` response with headers confirming the upgrade, including `Sec-WebSocket-Accept`. The server computes that value from the supplied key and a protocol-defined GUID, then hashes and encodes the result. This confirms that the server understood the WebSocket handshake; it is not authentication.

A client may also request a **subprotocol**, such as a named application protocol, using `Sec-WebSocket-Protocol`. The server may select one of the offered protocols in its response. Extensions can also be negotiated. Do not assume a subprotocol or extension was accepted merely because the client requested it.

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  B->>S: HTTP GET with Upgrade and WebSocket headers
  S->>S: Validate request and compute accept value
  S-->>B: 101 Switching Protocols, if accepted
  Note over B,S: WebSocket messages can now flow both ways
  B->>S: Application message
  S-->>B: Application message
```

The handshake is a useful place to apply connection policy. A server should decide whether the requested path, origin, identity, and requested subprotocol are acceptable. Browser clients send an `Origin` header, which a server can check against its own allowed origins. Origin checks help defend browser-based applications from unwanted cross-site connections, but they are not a replacement for authentication or authorization. Non-browser clients may not send an `Origin` header at all.

A WebSocket connection does not automatically mean that a user is logged in or allowed to subscribe to a particular room. Apply the application’s authentication and authorization rules, and validate every message. For browser code, the standard `WebSocket` constructor does not offer a general option to set arbitrary request headers. The right authentication design depends on the application; avoid treating a query string as a safe place for long-lived secrets, since URLs may be recorded in logs.

This lesson focuses on the classic HTTP/1.1 upgrade. Other transports and protocol versions have their own rules; do not assume every deployment uses the exact request exchange shown here.

## Frames, messages, and lifecycle

A WebSocket frame is a protocol unit. An application usually works with **messages**, which may be text or binary. A message can be carried in one frame or split across multiple frames. The browser’s `message` event exposes a completed message rather than asking application code to assemble protocol fragments.

Frames also carry control information, including close, ping, and pong. In the RFC, control frames cannot be fragmented and have a limited payload size. Client-to-server frames are masked as required by the protocol; server-to-client frames are not. Masking is not encryption. Use `wss://` (WebSocket over TLS) when the connection needs transport encryption and integrity protection.

A browser WebSocket moves through `CONNECTING`, `OPEN`, `CLOSING`, and `CLOSED` states. It is valid to send application data only when the connection is open. Calling `close()` begins the closing process; it does not mean the peer has already received or processed every application message. A sudden network failure may prevent a clean close exchange.

```mermaid
stateDiagram-v2
  [*] --> CONNECTING
  CONNECTING --> OPEN: handshake accepted
  CONNECTING --> CLOSED: handshake fails or connection ends
  OPEN --> CLOSING: close requested or received
  OPEN --> CLOSED: connection ends
  CLOSING --> CLOSED: close completes or transport ends
```

Ordering needs two careful distinctions. WebSocket data travels over one connection, so the protocol delivers its messages in connection order. But your application can start asynchronous work for each message and finish that work in a different order. Also, reconnecting creates a new connection: the protocol does not provide a durable history or a cross-connection ordering guarantee. If order matters across reconnects, use application-level identifiers, sequence numbers, acknowledgements, or a server-side event log as appropriate.

A connection can appear open locally while a network path or peer is no longer usable. Heartbeats can help detect this: a server may send protocol ping frames and expect pong responses, then close connections that fail its own timeout policy. Browser JavaScript’s standard WebSocket API does not expose methods for sending protocol ping frames. Heartbeat support and timeout rules are implementation and application choices, not universal timing defaults.

## Worked example

This small Node.js example accepts a WebSocket connection and echoes one text message. It uses the `ws` package. Run it locally in two terminals; it does not implement authentication, rooms, persistence, or production-grade connection limits.

1. Create a directory and install the dependency:

   ```sh
   mkdir websocket-demo
   cd websocket-demo
   npm init -y
   npm install ws
   ```

2. Save this as `server.mjs`:

   ```js
   import { WebSocketServer } from "ws";

   const server = new WebSocketServer({ port: 8080 });

   server.on("listening", () => {
     console.log("listening on ws://localhost:8080");
   });

   server.on("connection", (socket) => {
     console.log("connected");

     socket.on("message", (data, isBinary) => {
       const text = isBinary ? "[binary message]" : data.toString("utf8");
       console.log(`received: ${text}`);
       socket.send(`echo: ${text}`);
     });

     socket.on("close", () => {
       console.log("client closed");
     });

     socket.on("error", (error) => {
       console.error("socket error:", error.message);
     });
   });
   ```

3. Save this as `client.mjs` in the same directory:

   ```js
   import WebSocket from "ws";

   const socket = new WebSocket("ws://localhost:8080");

   socket.on("open", () => {
     console.log("open");
     socket.send("hello");
   });

   socket.on("message", (data) => {
     console.log(`message: ${data.toString("utf8")}`);
     socket.close();
   });

   socket.on("close", () => {
     console.log("closed");
   });

   socket.on("error", (error) => {
     console.error("socket error:", error.message);
   });
   ```

4. In the first terminal, start the server:

   ```sh
   node server.mjs
   ```

   Expected output:

   ```text
   listening on ws://localhost:8080
   ```

5. In a second terminal, run the client:

   ```sh
   node client.mjs
   ```

   Expected client output:

   ```text
   open
   message: echo: hello
   closed
   ```

   The server will also report the connection, received text, and close. Exact ordering of log lines between terminals can vary because the two processes print independently.

The flow is straightforward: the client constructs a WebSocket, the library performs the opening handshake, and the `open` event means the connection is ready for application messages. `send()` transmits the text. The server receives a message event, sends a response, and the client closes after receiving it. This illustrates a complete small exchange, not a guarantee that a real chat message is stored or delivered to every intended user.

Here is a compact animation of the same lifecycle:

```json
{
  "name": "WebSocket echo exchange",
  "frames": [
    {"label": "Connecting", "description": "Client requests a WebSocket connection"},
    {"label": "Open", "description": "Handshake is accepted"},
    {"label": "Message", "description": "Client sends hello; server replies"},
    {"label": "Closed", "description": "Client and server end the connection"}
  ]
}
```

## Trade-offs and failure modes

A persistent connection can avoid repeated request setup for frequent interactive updates, but the server must keep track of live connections. That brings operational questions: where connections are routed, how deployments handle a server restart, and how a message reaches clients connected to different server instances. A WebSocket connection also does not remove the need for ordinary HTTP endpoints; applications commonly use HTTP for page loads, history, and other request-response work.

A successful send call is not proof that the other application stored or acted on the message. A connection can close after a message is sent, and the application may not know whether the peer completed its work. If a client retries after a reconnect, the server may see the same logical command twice. For important actions, design idempotency and acknowledgements at the application layer rather than assuming transport delivery equals business completion.

A browser’s `bufferedAmount` reports data queued for sending, but the WebSocket API does not provide built-in receive-side backpressure. If producers can outpace consumers, an application needs a policy: limit message size, coalesce replaceable updates, drop low-value updates, or disconnect a client that cannot keep up. The right choice depends on whether messages represent snapshots, events, or commands.

```json
{
  "name": "Connection interruption and recovery",
  "frames": [
    {"label": "Open", "description": "Client and server exchange updates"},
    {"label": "Interrupted", "description": "Network path stops carrying traffic"},
    {"label": "Detected", "description": "Application notices a failed heartbeat or close"},
    {"label": "Recovering", "description": "Client reconnects and resumes using application rules"}
  ]
}
```

## Common mistakes

- **Using WebSockets for every update.** If updates are rare and can wait, polling or SSE may be easier to operate.
- **Treating the handshake as login.** The upgrade only establishes a protocol connection. Check identity and permission separately.
- **Assuming reconnect is automatic.** The browser WebSocket API does not reconnect on its own. The application must decide whether, when, and how to retry.
- **Assuming a clean close means all work completed.** A close handshake describes connection shutdown, not durable application processing.
- **Assuming messages stay ordered after asynchronous processing.** Preserve application order deliberately when handlers do concurrent work.
- **Ignoring connection health and load.** Plan for dead peers, server restarts, slow consumers, and deployment limits.
- **Confusing masking with encryption.** Masking is a protocol requirement for client frames; use TLS for encrypted transport.

## In an interview

A clear answer to “When would you use WebSockets?” starts with the interaction: both sides need to send timely updates over an open channel. Then compare alternatives. Choose polling for simpler, less frequent checks; SSE for one-way server updates; and WebSockets when bidirectional exchange is valuable.

If asked to explain the handshake, describe the HTTP/1.1 upgrade request, the server’s `101 Switching Protocols` response, and the key-based accept calculation. Add that the handshake does not authenticate the user. If asked about reliability, separate connection-level message ordering from application processing and durable delivery. Mention reconnects, duplicate commands, heartbeats, authorization, and backpressure as design responsibilities rather than properties supplied automatically by the protocol.

## Practice

1. For each feature, choose polling, SSE, or WebSockets and explain the trade-off: a once-per-minute report, a live deployment log, and a collaborative whiteboard.
2. In the example, change the client to send two messages. What event tells you the connection is ready? What additional application rule would you need if both responses must be processed in order?
3. Sketch a reconnect policy for a chat client. State what happens to unsent messages, how the client learns what it missed, and how it avoids applying a retried command twice.
4. Inspect a successful handshake in a development tool or library trace. Identify the upgrade request and response. Do not treat the nonce as a credential.

## Recap

A WebSocket begins with a handshake and then provides a persistent, bidirectional message channel. Polling, long polling, and SSE remain useful when their interaction model better fits the feature. Frames are protocol units; application code usually works with messages. Ordering applies within a connection, but reconnects, asynchronous handlers, durability, authentication, and backpressure require application design. Choose the simplest model that meets the feature’s communication needs.

## Further reading

- [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455) — handshake, framing, control frames, and closing.
- [WHATWG WebSockets Standard](https://html.spec.whatwg.org/multipage/web-sockets.html) — browser API and WebSocket behavior.
- [WHATWG Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html) — the SSE event stream model.
- [MDN: The WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API) — browser-facing overview and API references.
- [ws project documentation](https://github.com/websockets/ws) — Node.js WebSocket server and client usage.
