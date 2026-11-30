---
title: "Animated figures"
slug: "01-animated-figures"
number: 1
module: "basics"
summary: "One block of each anim type: array, graph, bars, table, terminal and sequence."
objectives:
  - "Watch each anim type"
prerequisites: []
estimatedMinutes: 10
status: "review"
sources: []
---

## Why this matters

Some ideas are about change over time. A still picture hides the steps.

## Array

```anim
{
  "type": "array",
  "title": "Binary search for 23",
  "caption": "Binary search halves the range on every comparison.",
  "frames": [
    { "values": [2, 5, 8, 12, 16, 23, 38, 56], "pointers": { "lo": 0, "mid": 3, "hi": 7 }, "highlight": [3], "caption": "Check the middle: 12 is less than 23." },
    { "values": [2, 5, 8, 12, 16, 23, 38, 56], "pointers": { "lo": 4, "mid": 5, "hi": 7 }, "highlight": [5], "muted": [0, 1, 2, 3], "caption": "Discard the left half. The middle is now 23." },
    { "values": [2, 5, 8, 12, 16, 23, 38, 56], "pointers": { "mid": 5 }, "done": [5], "muted": [0, 1, 2, 3, 4, 6, 7], "caption": "Found 23 at index 5 after two comparisons." }
  ]
}
```

Notice how the `lo` pointer jumps past the middle.

## Graph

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

The miss costs one extra hop to the database.

## Bars

```anim
{
  "type": "bars",
  "title": "p99 latency as load rises",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "100 rps", "value": 40 }, { "label": "500 rps", "value": 45 }], "caption": "At low load latency is flat." },
    { "bars": [{ "label": "100 rps", "value": 40 }, { "label": "500 rps", "value": 45 }, { "label": "900 rps", "value": 310 }], "highlight": ["900 rps"], "caption": "Near saturation the queue grows and p99 jumps." }
  ]
}
```

## Table

```anim
{
  "type": "table",
  "title": "Fill the coin-change table for amount 4",
  "columns": ["amount", "0", "1", "2", "3", "4"],
  "frames": [
    { "rows": [["coins", "0", "-", "-", "-", "-"]], "highlight": [[0, 1]], "caption": "Zero coins make amount 0." },
    { "rows": [["coins", "0", "1", "1", "-", "-"]], "highlight": [[0, 2], [0, 3]], "caption": "Amounts 1 and 2 need one coin each." },
    { "rows": [["coins", "0", "1", "1", "2", "2"]], "highlight": [[0, 5]], "caption": "Amount 4 needs two coins: 2 + 2." }
  ]
}
```

## Terminal

```anim
{
  "type": "terminal",
  "title": "Find what is listening on port 8080",
  "frames": [
    { "lines": ["$ ss -ltnp | grep 8080"], "caption": "List listening TCP sockets and filter for the port." },
    { "lines": ["$ ss -ltnp | grep 8080", "LISTEN 0 511 0.0.0.0:8080 0.0.0.0:* users:((\"node\",pid=4121,fd=19))"], "caption": "A node process with PID 4121 owns the socket." },
    { "lines": ["$ ss -ltnp | grep 8080", "LISTEN 0 511 0.0.0.0:8080 0.0.0.0:* users:((\"node\",pid=4121,fd=19))", "$ kill 4121", "$ ss -ltnp | grep 8080"], "caption": "After kill, nothing listens on 8080 any more." }
  ]
}
```

## Sequence

```anim
{
  "type": "sequence",
  "title": "A tool call round trip",
  "participants": ["App", "Model", "Weather API"],
  "messages": [
    { "from": "App", "to": "Model", "label": "user question + tools", "caption": "The app sends the question and the tool list." },
    { "from": "Model", "to": "App", "label": "call get_weather", "caption": "The model asks the app to run a tool." },
    { "from": "App", "to": "Weather API", "label": "GET /weather", "caption": "The app, not the model, runs the call." },
    { "from": "App", "to": "App", "label": "validate result", "caption": "The app checks the result before using it." },
    { "from": "App", "to": "Model", "label": "tool result", "caption": "The result goes back to the model." },
    { "from": "Model", "to": "App", "label": "final answer", "caption": "The model answers using the result." }
  ]
}
```

## Recap

- Every type renders.
