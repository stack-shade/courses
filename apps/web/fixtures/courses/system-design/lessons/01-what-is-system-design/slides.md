---
title: "What system design is"
subtitle: "The design loop"
---

<!-- layout: title -->
# What system design is
How to approach any design problem

???
Welcome. In this lesson we learn the design loop. It works for every problem in this course.

---

<!-- layout: section -->
# Part 1: The loop
Requirements to trade-offs

???
We start with the loop itself. Everything else hangs off it.

---

<!-- layout: bullets -->
# The design loop
- Pin down **requirements**
- Estimate load with `numbers`
- Draw a first design
- Find bottlenecks and trade-offs

???
Here are the four steps. We repeat them until the riskiest requirement is covered.

---

<!-- layout: statement -->
# Every design decision is a trade-off
Name what you gain and what you pay.

???
If you remember one thing, remember this. There are no free choices.

---

<!-- layout: numbers -->
# Why size for the peak
- **231 req/s** average load
- **700 req/s** at a 3× peak
- **12 ms** per database query

???
The average looks small. The peak is three times bigger. Size for the peak.

---

<!-- layout: compare -->
# One server or many
## One server
- Simple to run
- Single point of failure
## Many servers
- Survives a crash
- Needs a load balancer

???
Compare the two options. One server is simple. Many servers survive failure but need coordination.

---

<!-- layout: diagram -->
# A first design
```mermaid
flowchart LR
  U["Users"] --> LB["Load balancer"]
  LB --> A["App servers"]
  A --> DB[("Database")]
```
Three tiers, each with one job.

???
Here is the classic three-tier design. Users hit the load balancer, which spreads requests across app servers backed by one database.

---

<!-- layout: code -->
# Estimate in code
```python
dau = 1_000_000
avg_qps = dau * 20 / 86_400
print(round(avg_qps * 3))  # peak
```

???
The estimate fits in four lines. Run it yourself and change the numbers.

---

<!-- layout: quiz -->
# What should you size a system for?
- The average load
- The peak load (correct)
- The minimum load

???
Pause and answer. The right answer is the peak, because averages hide the spike that takes you down.

---

<!-- layout: recap -->
# Recap
- Design is a loop
- Size for the peak
- Every choice is a trade-off

???
That is the loop. Next lesson we go deep on requirements.
