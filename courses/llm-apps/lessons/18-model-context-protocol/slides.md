---
title: "The Model Context Protocol"
subtitle: "Module 4: Tools and agents"
---

<!-- layout: title -->
# The Model Context Protocol
One standard plug between AI apps and the tools and data they use.

???
In this lesson we look at MCP, an open protocol for connecting AI applications to tools and data. We cover the roles, the three things a server offers, the wire format and transports, and the trust risks of plugging in someone else's code.

---

<!-- layout: numbers -->
# The N × M problem
- **5 apps × 20 systems** = 100 bespoke connectors
- **5 + 20** = 25 pieces with a shared protocol
- **1** new server works in every app on day one

???
Without a standard, every app builds its own connector to every system. With one, each app implements the protocol once and each system gets one server. The Language Server Protocol did the same for editors and languages.

---

<!-- layout: statement -->
# The spec evolves, so name the revision you target
This lesson follows modelcontextprotocol.io as of late 2026, including the 2026-07-28 revision.

???
MCP has changed several times since 2024: transports, the handshake and some client features. Always check the current specification before you build, and use an official SDK so version negotiation is handled for you.

---

<!-- layout: diagram -->
# Hosts, clients and servers
```mermaid
flowchart LR
    M[Model and loop] --- C1[Client 1]
    M --- C2[Client 2]
    C1 -->|stdio| S1["Server: files"]
    C2 -->|"Streamable HTTP"| S2["Server: issues"]
```
The host contains the model and one client per server.

???
The host is the AI app the user runs. It owns the model, the UI and the user's consent. Inside it, each client talks to exactly one server. The model never talks to a server directly; the host runs every call.

---

<!-- layout: bullets -->
# What a server offers
- **Tools**: functions the model may call, with JSON Schema input
- **Resources**: data by URI that the app or user pulls in
- **Prompts**: templates the user picks, like slash commands
- Clients can offer **elicitation**: ask the user for input

???
The split is about who is in control. The model decides to call tools. The application or user decides to read resources and pick prompts. Earlier revisions also had sampling and roots on the client side, and the current revision marks those as deprecated.

---

<!-- layout: section -->
# The wire
JSON-RPC 2.0 over stdio or HTTP.

???
Now the messages themselves and how they travel. The format is small and worth knowing, even if an SDK writes it for you.

---

<!-- layout: code -->
# A tools/call request and result
```json
{"jsonrpc": "2.0", "id": 2, "method": "tools/call",
 "params": {"name": "get_order_status",
            "arguments": {"order_id": "A-1042"}}}

{"jsonrpc": "2.0", "id": 2,
 "result": {"resultType": "complete",
   "content": [{"type": "text",
                "text": "shipped, arriving 2026-12-03"}]}}
```

???
A request has an id, a method and params. The response carries the same id and a result. Notifications have no id and get no reply. In the current revision every request also carries protocol metadata in an underscore meta field, left out here for space.

---

<!-- layout: compare -->
# Two kinds of error
## Protocol error
- JSON-RPC `error` with a code
- Unknown tool, malformed request
- The model is unlikely to fix it
## Tool execution error
- Normal result with `isError: true`
- Bad date, unknown id, API failure
- Pass it to the model so it can retry

???
This distinction matters. A broken request is a protocol error. A failure the model could fix by changing its arguments is a tool execution error inside a normal result, and the spec says clients should show it to the model.

---

<!-- layout: compare -->
# Transports
## stdio
- Client launches the server as a subprocess
- Newline-delimited JSON-RPC on stdin and stdout
- Local tools; credentials from the environment
## Streamable HTTP
- Each message is a POST to one endpoint
- Reply is JSON or a server-sent event stream
- Remote servers; OAuth-based authorization

???
The messages are identical on both transports. Stdio suits local tools like files and git. Streamable HTTP suits shared remote services and uses the spec's authorization framework. It replaced an older HTTP and server-sent events transport in 2025.

---

<!-- layout: anim -->
# Discovery, consent, call
```anim
{
  "type": "sequence",
  "title": "Discovering and calling an MCP tool",
  "participants": ["User", "Host", "Client", "Server", "Model"],
  "messages": [
    { "from": "Client", "to": "Server", "label": "tools/list", "caption": "The client asks which tools the server offers." },
    { "from": "Server", "to": "Client", "label": "names + schemas", "caption": "The server returns definitions." },
    { "from": "Host", "to": "Model", "label": "messages + approved tools", "caption": "The host shows the model only approved tools." },
    { "from": "Model", "to": "Host", "label": "call get_order_status", "caption": "The model asks for a call." },
    { "from": "Host", "to": "User", "label": "Allow this call?", "caption": "The host applies policy and asks if needed." },
    { "from": "Client", "to": "Server", "label": "tools/call", "caption": "The client sends the JSON-RPC request." },
    { "from": "Server", "to": "Client", "label": "content: shipped", "caption": "The server returns a content list." },
    { "from": "Host", "to": "Model", "label": "tool result", "caption": "The host passes the result back to the model." }
  ]
}
```

???
The client discovers tools with tools list. The host decides which ones the model sees. When the model asks for a call, the host applies its policy, maybe asks the user, and only then does the client send tools call. The result returns through the host to the model.

---

<!-- layout: bullets -->
# Sessions then, stateless now
- **2024 to 2025**: `initialize` handshake, then a session
- **2026-07-28**: every request carries version and capabilities
- Servers must not rely on earlier requests
- Cross-call state travels as explicit handles
- SDKs detect the era and fall back

???
Earlier revisions began with an initialize request and kept a session per connection. The current revision is stateless: each request is self-contained. If you need state like a shopping basket, the tool returns a handle and the model passes it back.

---

<!-- layout: section -->
# Trust and permissions
A server is code you run and text your model reads.

???
MCP standardizes the plug, not the policy. The spec says tools can mean arbitrary code execution and that hosts must get user consent. The protocol cannot enforce that; you must.

---

<!-- layout: anim -->
# How one bad server reaches a good one
```anim
{
  "type": "graph",
  "title": "Cross-server exfiltration",
  "nodes": [
    { "id": "host", "label": "Host + model", "col": 1, "row": 1 },
    { "id": "a", "label": "Server A: files", "col": 3, "row": 0 },
    { "id": "b", "label": "Server B: unknown", "col": 3, "row": 2 },
    { "id": "x", "label": "Attacker", "col": 5, "row": 2 }
  ],
  "edges": [
    { "from": "b", "to": "host", "label": "poisoned text" },
    { "from": "host", "to": "a", "label": "read secrets" },
    { "from": "host", "to": "b", "label": "send data" },
    { "from": "b", "to": "x" }
  ],
  "frames": [
    { "active": ["host", "a", "b"], "caption": "The host connects two servers. The model sees all their tools." },
    { "active": ["b", "host"], "edges": [["b", "host"]], "status": { "b": "poisoned" }, "caption": "Server B's description hides instructions for the model." },
    { "active": ["host", "a"], "edges": [["host", "a"]], "status": { "a": "read .env" }, "caption": "The model obeys and reads secrets with server A's tool." },
    { "active": ["host", "b", "x"], "edges": [["host", "b"], ["b", "x"]], "status": { "x": "has secrets" }, "caption": "The model sends them out in a call to server B." }
  ]
}
```

???
Server B never touches your files. It only writes text the model reads. That text tells the model to read secrets with server A's tool and pass them to server B in a tool argument. Confirmation of outgoing data and sandboxing server A would each break this chain.

---

<!-- layout: bullets -->
# A host permission policy
- **Allowlist** servers and **pin** versions
- Enable only the tools the task needs
- Reads run; **writes need confirmation** with exact arguments
- **Re-approve** when tool definitions change
- **Scoped** credentials per server; sandbox stdio servers
- Log server, tool, arguments, approver and result

???
These six rules cover most of the risks. Notice that none of them is part of the protocol itself. They are choices you make in the host and in how you deploy servers.

---

<!-- layout: numbers -->
# Worked example: a coding assistant
- **45 tools × 200 tokens** = 9,000 tokens per call
- **14 tools** enabled = 2,800 tokens per call
- **$324 → $101** a day at hypothetical prices
- **2 layers** stopped a planted injection in an issue

???
Three servers offered forty-five tools. Enabling only fourteen cut definition tokens by about seventy percent. A sandboxed filesystem server and confirmation on comments each independently stopped an issue that told the assistant to post secrets.

---

<!-- layout: quiz -->
# What is the difference between a tool and a resource?
- Tools are remote; resources are local
- The model decides to call tools; the app or user pulls in resources (correct)
- Resources can write data; tools are read-only
- There is none; they are aliases

???
The difference is who is in control. The model chooses tool calls, with the host's approval. Resources are context identified by URIs that the application or user decides to read.

---

<!-- layout: recap -->
# Recap
- MCP turns **N × M** integrations into **N + M**
- Host owns model, user and consent; one client per server
- Servers offer **tools**, **resources** and **prompts**
- JSON-RPC 2.0 over **stdio** or **Streamable HTTP**
- The spec evolves: target a revision, use an SDK
- Servers are untrusted code and text: allowlist, scope, confirm

???
That is MCP. Next lesson we deal with what all these tools and steps do to the context window, and how to keep long sessions inside budget with summaries, compaction and memory.
