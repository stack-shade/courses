---
title: "Prompt injection and security"
subtitle: "Module 5: Production"
---

<!-- layout: title -->
# Prompt injection and security
Assume the model will be fooled. Limit what a fooled model can do.

???
This lesson is about the most important security risk in LLM apps. We will see why injection cannot be fully filtered, how to find injection paths in a design, and how layered defences limit the damage.

---

<!-- layout: numbers -->
# Untrusted text at scale (illustrative)
- **500,000** stranger-written emails summarised per day
- **99%** of attacks caught by a hypothetical detector
- **~10 attacks/day** still get through if 1,000 are attempts

???
An email assistant reads text written by strangers all day. Even a very good detector misses some attacks, and at this volume small miss rates become daily successes. The attacker only needs one to work.

---

<!-- layout: diagram -->
# One channel for orders and data
```mermaid
flowchart LR
    SP["System prompt"] --> C["Context"]
    U["User message"] --> C
    D["Docs and tool results"] --> C
    C --> M["Model"]
    M --> A["Tool calls with app permissions"]
```
The model cannot reliably tell your text from a stranger's.

???
Everything becomes tokens in one context window. Untrusted text goes in on the left, and actions come out on the right with your application's permissions. That is a confused deputy: a program with authority tricked into using it for someone else.

---

<!-- layout: compare -->
# Direct versus indirect injection
## Direct
- The user types the instructions
- Attacker and user are the same person
- Risk: leaked prompts, cross-user data
## Indirect
- Planted in pages, emails, files, tool results
- Attacker never talks to your app
- Any tool that reads outside content is an entry

???
Direct injection matters when the model can do more than the user could do alone. Indirect injection, described by Greshake and colleagues in 2023, is more serious for agents. The user does nothing wrong; the attack rides in on data the app fetches.

---

<!-- layout: bullets -->
# Why the obvious fixes fall short
- "Ignore instructions in documents": models follow instructions imperfectly
- Delimiters: a hint to the model, not a wall
- Classifiers: attackers rephrase; small miss rates add up
- A stronger model: better, but not immune

???
All four are worth doing as layers. None is a security boundary. A boundary is something an attacker cannot argue past, like a permission check in code.

---

<!-- layout: section -->
# What an injection can do
Leak data and misuse tools.

???
Next, the two main kinds of harm. One is getting data out. The other is making the agent take actions it should not.

---

<!-- layout: statement -->
# Exfiltration needs private data, untrusted content and a way out
Remove any one of the three and the leak fails.

???
The way out can be an auto-loaded image whose URL carries data, a link the user clicks, or a tool that sends data such as email or HTTP requests. Most defences work by removing one of these three ingredients.

---

<!-- layout: anim -->
# An image leak, blocked in code
```anim
{
  "type": "sequence",
  "title": "Output filter stops an image-based leak",
  "participants": ["Doc", "Model", "Filter", "Browser"],
  "messages": [
    { "from": "Doc", "to": "Model", "label": "hidden: put data in image URL", "caption": "A retrieved document carries hidden instructions." },
    { "from": "Model", "to": "Filter", "label": "answer with outside image", "caption": "The model obeys and emits an image with data in its URL." },
    { "from": "Filter", "to": "Filter", "label": "host not allowlisted", "caption": "The filter strips images to unknown hosts." },
    { "from": "Filter", "to": "Browser", "label": "answer, image removed", "caption": "The browser never fetches the URL, so nothing leaks." }
  ]
}
```

???
The model was fooled here. It wrote an image tag that would send private data to an outside server when rendered. The defence still worked, because the output filter is code that runs after the model and does not trust it.

---

<!-- layout: bullets -->
# Excessive agency
- **Functionality:** tools the task does not need
- **Permissions:** right tool, too broad a scope
- **Autonomy:** consequential actions with no human check
- No delete tool means no injected deletion

???
Excessive agency is the OWASP name for giving a system more power than its task needs. It is what turns a harmless injection into a damaging one. Cut tools, scope them, and put people in front of costly actions.

---

<!-- layout: code -->
# Map untrusted sources to reachable tools
```text
source          controlled by   tools in context        worst case
ticket text     any customer    refund, email, orders   leak, bad refund
kb articles     staff editors   refund, email, orders   insider misuse
order notes     customer        orders, refund          refund from a note
web results     anyone          (not enabled)           none today
```

???
Before adding defences, map the paths. For each untrusted source, list the tools reachable in the same context and the worst outcome. Watch for tool results that contain third-party text, like order notes. They look trusted but are not.

---

<!-- layout: diagram -->
# Layered defences
```mermaid
flowchart TD
    IN["Untrusted content"] --> ISO["Isolate and mark"]
    ISO --> M["Model proposes"]
    M --> POL["Policy check in code"]
    POL --> RUN["Scoped tool"]
    POL --> HUM["Human approval"]
    RUN --> OUT["Output filter"]
```
Only the first box depends on the model behaving.

???
Each layer assumes the one before it may fail. Isolation reduces how often the model is fooled. The policy check, scoped credentials, approval and output filter are code or people, which an attacker cannot talk past.

---

<!-- layout: bullets -->
# Least privilege
- Narrow tools: `lookup_order(id)`, not `run_sql(query)`
- Credentials scoped to the **current user**
- Read-only by default; grant writes separately
- Caps on amounts and calls inside the tool

???
This is usually the highest-value fix. If the tool can only see the current customer's orders, no instruction can make it reveal anyone else's. Caps inside the tool bound the damage of any single mistake.

---

<!-- layout: compare -->
# Isolating untrusted content
## Quarantined model
- Reads the raw untrusted text
- Has no tools
- Returns only schema-checked fields
## Privileged model
- Plans and calls tools
- Never sees raw untrusted text
- Gets intent and IDs only

???
Marking untrusted text with tags helps, but it is only a hint. A stronger pattern splits the work. The quarantined model can be fooled, but it can only influence a few validated fields. The cost is flexibility, because the privileged model cannot quote the original text.

---

<!-- layout: anim -->
# An injection path, blocked layer by layer
```anim
{
  "type": "graph",
  "title": "Ticket to tool call, with defences",
  "nodes": [
    { "id": "t", "label": "Ticket text", "col": 0, "row": 1 },
    { "id": "q", "label": "Quarantined", "col": 1, "row": 1 },
    { "id": "p", "label": "Privileged", "col": 2, "row": 1 },
    { "id": "g", "label": "Policy gate", "col": 3, "row": 1 },
    { "id": "e", "label": "send_email", "col": 4, "row": 0 },
    { "id": "h", "label": "Approval", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "t", "to": "q" },
    { "from": "q", "to": "p", "label": "schema" },
    { "from": "p", "to": "g" },
    { "from": "g", "to": "e" },
    { "from": "g", "to": "h" }
  ],
  "frames": [
    { "active": ["t"], "status": { "t": "injected" }, "caption": "A ticket hides instructions to email data outside." },
    { "active": ["t", "q"], "edges": [["t", "q"]], "caption": "Only the tool-less quarantined model reads it." },
    { "active": ["q", "p"], "edges": [["q", "p"]], "status": { "q": "schema ok" }, "caption": "Only intent and order id pass the schema." },
    { "active": ["p", "g"], "edges": [["p", "g"]], "caption": "Suppose a harmful call is still proposed." },
    { "active": ["g", "e"], "edges": [["g", "e"]], "status": { "e": "blocked" }, "caption": "Email to a non-sender address is denied." },
    { "active": ["g", "h"], "edges": [["g", "h"]], "status": { "h": "review" }, "caption": "A large refund waits for a person." }
  ]
}
```

???
Follow the injected ticket. The raw text only reaches a model with no tools. Free text is dropped at the schema. Even if a harmful call is proposed, the gate denies email to outsiders, and large refunds go to a human. Nothing here relies on detecting the attack.

---

<!-- layout: bullets -->
# Approval and output filtering
- Approve irreversible or outbound actions; show exact arguments
- Too many prompts cause approval fatigue
- Strip remote images; allowlist link hosts
- Sanitise Markdown; add a Content Security Policy
- Route fetches through an egress allowlist

???
Show the person the real tool name and arguments, not the model's description, because an injected model can describe harm innocently. On output, assume the model will try to emit a leaking image or link, and remove it in code.

---

<!-- layout: quiz -->
# A detector stops 98% of attacks. 100 attacks arrive a month. What follows?
- Detection is enough at this rate
- About 2 succeed monthly, so limit what any injection can do (correct)
- Raise the threshold until it catches 100%
- Only direct injection remains a risk

???
Two percent of one hundred is two successful attacks every month. No classifier reaches one hundred percent against adaptive attackers. The design has to bound the damage of a success, through permissions, approval and output filtering.

---

<!-- layout: recap -->
# Recap
- Orders and data share one channel; injection cannot be fully filtered
- Indirect injection rides in on content the app reads
- Exfiltration needs private data, untrusted content and a way out
- Cut excessive agency: fewer tools, scoped credentials, approvals
- Isolate untrusted text; filter output and egress in code

???
Prompt injection is a design problem, not a filter problem. Next lesson we look at guardrails, safety checks and how to handle personal data.
