# Animated visuals (`anim` blocks)

Articles and slide decks can embed step-by-step animated visuals. An animation is a fenced code block with the language `anim` whose body is one JSON object. The website renders it as an animated, steppable figure. The `.pptx` export renders its final frame as an image and lists every step caption in the speaker notes.

Use an animation when change over time is the point: an algorithm stepping through an array, a request moving through components, a table filling in, a queue growing. Use a mermaid diagram for a static structure.

## Rules

- The body is strict JSON: double quotes, no comments, no trailing commas.
- Every animation has a `type`, a `title` and 2 to 12 steps. Every step has a `caption` of one short sentence (≤ 20 words) that says what changed.
- Labels are short plain text. No Markdown, no HTML.
- The first step shows the starting state. The last step shows the result.
- Animations never carry information that is not also in the prose or the speaker notes, because readers may pause or skip them.
- Optional top-level keys for every type: `"interval"` (milliseconds per step, 800 to 4000, default 1800) and `"caption"` (a one-line figure caption under the figure).

## Types

### `array`: a row of cells with pointers

For arrays, strings, buffers, queues, hash buckets, sliding windows and sorting.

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

Frame keys: `values` (1 to 16 numbers or short strings, required), `highlight`, `muted`, `done` (lists of indices), `pointers` (name to index; ≤ 4 pointers), `caption`.

### `graph`: boxes and arrows on a grid

For request flows, pipelines, trees, linked lists, replication, agent loops and state changes. Nodes are placed on a grid: `col` 0 to 5 left to right, `row` 0 to 4 top to bottom.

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

Top-level: `nodes` (2 to 12, each `id`, `label`, `col`, `row`; no two nodes share a cell), `edges` (each `from`, `to`, optional `label`; edges are always drawn, dim when inactive). Frame keys: `active` (node ids), `edges` (active `[from, to]` pairs that exist in `edges`), `status` (node id to a short badge, ≤ 12 characters), `muted` (node ids), `caption`.

### `bars`: a bar chart that changes

For latency, cost, throughput, memory or counts changing across steps or options.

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

Top-level: `unit` (required), optional `max` (fixed axis maximum). Frame keys: `bars` (1 to 8, each `label` ≤ 16 characters and a non-negative `value`), `highlight` (labels), `caption`.

### `table`: a grid that fills in

For dynamic programming tables, query results, lock tables, KV caches, comparison matrices.

```anim
{
  "type": "table",
  "title": "Fill the coin-change table for amount 4",
  "columns": ["amount", "0", "1", "2", "3", "4"],
  "frames": [
    { "rows": [["coins", "0", "-", "-", "-", "-"]], "highlight": [[0, 1]], "caption": "Zero coins make amount 0." },
    { "rows": [["coins", "0", "1", "1", "2", "2"]], "highlight": [[0, 5]], "caption": "Amount 4 needs two coins: 2 + 2." }
  ]
}
```

Top-level: `columns` (1 to 8 headers). Frame keys: `rows` (1 to 8 rows, each with exactly as many cells as `columns`; cells are short strings or numbers), `highlight` (`[row, column]` pairs), `highlightRows` (row indices), `caption`.

### `terminal`: a shell session

For commands and their output. Each frame is the full screen at that moment, so later frames usually repeat earlier lines.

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

Frame keys: `lines` (1 to 12 lines, each ≤ 90 characters; lines starting with `$ ` or `# ` are commands), `caption`. Output must be realistic for the stated command; mark simplified output in the caption.

### `sequence`: messages between participants

For protocols and call chains. Each message is one step; earlier messages stay visible.

```anim
{
  "type": "sequence",
  "title": "A tool call round trip",
  "participants": ["App", "Model", "Weather API"],
  "messages": [
    { "from": "App", "to": "Model", "label": "user question + tools", "caption": "The app sends the question and the tool list." },
    { "from": "Model", "to": "App", "label": "call get_weather", "caption": "The model asks the app to run a tool." },
    { "from": "App", "to": "Weather API", "label": "GET /weather", "caption": "The app, not the model, runs the call." },
    { "from": "App", "to": "Model", "label": "tool result", "caption": "The result goes back to the model." },
    { "from": "Model", "to": "App", "label": "final answer", "caption": "The model answers using the result." }
  ]
}
```

Top-level: `participants` (2 to 5 short names), `messages` (2 to 12, each `from`, `to`, `label` ≤ 32 characters, `caption`). A message may go from a participant to itself.

## Where to use them

- **Lesson article:** at least 2 `anim` blocks, placed in the topic sections or the worked example, each followed by a sentence that says what to notice.
- **Lesson deck:** at least 2 slides with `<!-- layout: anim -->`: `# Heading`, then exactly one `anim` block, then an optional one-line caption, then `???` notes that walk through the steps.
- **Case study:** at least 1 `anim` block in the article and 1 `anim` slide.
- Keep mermaid diagrams for structure. The `anim` blocks do not count towards the mermaid minimums.

## Website behaviour

The figure autoplays once when it scrolls into view, then stops on the last step. Readers can play, pause, step back, step forward and restart, and the current caption is announced to screen readers. With reduced motion turned on, nothing autoplays and transitions are instant. In the presenter, the right arrow key advances an `anim` slide one step at a time before moving to the next slide.
