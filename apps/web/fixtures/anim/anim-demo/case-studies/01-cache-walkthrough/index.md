---
title: "A cache walkthrough"
slug: "01-cache-walkthrough"
number: 1
level: "Beginner"
summary: "A fixture case study with one anim block."
afterLesson: "01-animated-figures"
estimatedMinutes: 5
status: "review"
sources: []
---

## The problem

Reads are slow.

```anim
{
  "type": "bars",
  "title": "Read latency with and without a cache",
  "unit": "ms",
  "frames": [
    { "bars": [{ "label": "no cache", "value": 12 }], "caption": "Every read goes to the database: 12 ms." },
    { "bars": [{ "label": "no cache", "value": 12 }, { "label": "95% hits", "value": 1.2 }], "highlight": ["95% hits"], "caption": "With a 95% hit ratio the average read drops to about 1.2 ms." }
  ]
}
```

The cache cuts the average read time by about ten times.
