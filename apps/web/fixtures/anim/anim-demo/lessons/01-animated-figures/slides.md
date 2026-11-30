---
title: "Animated figures"
subtitle: "Every anim type"
---

<!-- layout: title -->
# Animated figures
Every anim type on a slide

???
Welcome. This deck checks every layout.

---

<!-- layout: bullets -->
# What we will see
- An **array** with pointers
- A **graph** with moving requests
- A **terminal** that types
- A **sequence** that draws in

???
Four bullets that stagger in.

---

<!-- layout: numbers -->
# Why cache at all?
- **20,000 req/s** during a launch spike
- **12 ms** per uncached product query
- **95%** hit ratio cuts database load 20×

???
The numbers count up.

---

<!-- layout: anim -->
# Binary search

```anim
{
  "type": "array",
  "title": "Binary search for 23",
  "frames": [
    { "values": [2, 5, 8, 12, 16, 23, 38, 56], "pointers": { "lo": 0, "mid": 3, "hi": 7 }, "highlight": [3], "caption": "Check the middle: 12 is less than 23." },
    { "values": [2, 5, 8, 12, 16, 23, 38, 56], "pointers": { "lo": 4, "mid": 5, "hi": 7 }, "highlight": [5], "muted": [0, 1, 2, 3], "caption": "Discard the left half. The middle is now 23." },
    { "values": [2, 5, 8, 12, 16, 23, 38, 56], "pointers": { "mid": 5 }, "done": [5], "muted": [0, 1, 2, 3, 4, 6, 7], "caption": "Found 23 at index 5 after two comparisons." }
  ]
}
```

Two comparisons instead of six.

???
Step through: the middle, then the right half, then found.

---

<!-- layout: anim -->
# A cache miss

```anim
{
  "type": "graph",
  "title": "A cache miss",
  "nodes": [
    { "id": "c", "label": "Client", "col": 0, "row": 1 },
    { "id": "a", "label": "App", "col": 1, "row": 1 },
    { "id": "r", "label": "Cache", "col": 2, "row": 0 },
    { "id": "d", "label": "Database", "col": 2, "row": 2 }
  ],
  "edges": [
    { "from": "c", "to": "a" },
    { "from": "a", "to": "r", "label": "get" },
    { "from": "a", "to": "d", "label": "query" }
  ],
  "frames": [
    { "active": ["c", "a"], "edges": [["c", "a"]], "caption": "The request reaches the app." },
    { "active": ["a", "r"], "edges": [["a", "r"]], "status": { "r": "miss" }, "caption": "The cache has no entry: a miss." },
    { "active": ["a", "d"], "edges": [["a", "d"]], "caption": "The app reads the database, about 12 ms." },
    { "active": ["r"], "edges": [["a", "r"]], "status": { "r": "stored" }, "caption": "The app stores the row so the next read hits." }
  ]
}
```

???
Walk the request: app, cache miss, database, store.

---

<!-- layout: anim -->
# Who owns port 8080?

```anim
{
  "type": "terminal",
  "title": "Find what is listening on port 8080",
  "frames": [
    { "lines": ["$ ss -ltnp | grep 8080"], "caption": "List listening TCP sockets and filter for the port." },
    { "lines": ["$ ss -ltnp | grep 8080", "LISTEN 0 511 0.0.0.0:8080 0.0.0.0:* users:((\"node\",pid=4121,fd=19))"], "caption": "A node process with PID 4121 owns the socket." }
  ]
}
```

???
Type the command, then read the owner.

---

<!-- layout: anim -->
# A tool call

```anim
{
  "type": "sequence",
  "title": "A tool call round trip",
  "participants": ["App", "Model", "Weather API"],
  "messages": [
    { "from": "App", "to": "Model", "label": "user question + tools", "caption": "The app sends the question and the tool list." },
    { "from": "Model", "to": "App", "label": "call get_weather", "caption": "The model asks the app to run a tool." },
    { "from": "App", "to": "Weather API", "label": "GET /weather", "caption": "The app, not the model, runs the call." },
    { "from": "App", "to": "Model", "label": "tool result", "caption": "The result goes back to the model." }
  ]
}
```

???
Each arrow draws in on the next key press.

---

<!-- layout: compare -->
# Mermaid or anim?
## Mermaid
- Static structure
- Many boxes
## Anim
- Change over time
- Steps with captions

???
Columns slide in from their sides.

---

<!-- layout: quiz -->
# Which type types commands?
- array
- terminal (correct)
- bars

???
Press R to reveal.

---

<!-- layout: recap -->
# Recap
- Six types
- Steps advance with the arrow key

???
That is all.
