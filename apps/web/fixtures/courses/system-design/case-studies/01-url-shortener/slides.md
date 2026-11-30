<!-- layout: title -->
# Design a URL shortener
Short codes and fast redirects

???
We design a URL shortener end to end.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  C["Client"] --> API["API"]
  API --> KV[("KV store")]
```

???
The API writes to a key-value store and reads from it on redirect.

---

<!-- layout: recap -->
# Recap
- Base62 codes
- Cache hot links

???
That is the design.
