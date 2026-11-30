---
title: "Architecture styles"
subtitle: "Lesson 27 · Design at scale and practice"
---

<!-- layout: title -->
# Architecture styles
Monoliths, microservices, events, serverless and cells

???
This lesson compares the main ways to structure a system. The goal is not to crown a winner but to match a style to your team, your domain and how much failure you can tolerate.

---

<!-- layout: compare -->
# Two teams, opposite mistakes
## 6 engineers, 14 services
- One feature touches five services
- Three coordinated deploys
- Half the time on plumbing
## 80 engineers, one codebase
- 50-minute test suite
- Deploys twice a week
- Report bug takes down checkout

???
The small team took on microservice costs it could not afford. The large team outgrew a shared deploy and a shared failure boundary. Both picked a style that did not fit their size.

---

<!-- layout: bullets -->
# A style is four boundaries
- **Code**: who may call which module, through what interface
- **Data**: who owns each table or store
- **Deploy**: what ships together
- **Failure**: what goes down together

???
Every style is a choice about these four boundaries. When you compare styles, ask which boundaries become real, and what each real boundary costs in network calls and operations.

---

<!-- layout: diagram -->
# More boundaries become real
```mermaid
flowchart LR
  M["Monolith"] --> MM["Modular monolith"]
  MM --> MS["Services"]
  MS --> C["Cells"]
```
Move right only when a shared boundary hurts more than splitting costs.

???
Moving right buys independence. It also adds network hops, operational load and harder consistency. Move only when the pain of the shared boundary is real and measured.

---

<!-- layout: statement -->
# Systems copy the org chart
Conway's law: match service boundaries to team boundaries

???
Melvin Conway observed in 1968 that system structure mirrors communication structure. Use it on purpose. A service owned by one team moves fast. A service shared by three teams creates meetings.

---

<!-- layout: bullets -->
# Modular monolith: the strong default
- One deployable, enforced module interfaces
- Each module owns its own schema
- In-process calls, real transactions where needed
- Seams already exist for a later split

???
A modular monolith gets most of the design benefit of services without the network. Architecture tests stop modules importing each other's internals. When you later need to extract a service, the boundary is already there.

---

<!-- layout: compare -->
# Microservices: what you buy and pay
## Gains
- Independent deploys per team
- Independent scaling and tech choice
- Fault isolation, if designed for
## Costs
- Network failures and latency per hop
- No cross-service transactions
- Pipelines, dashboards, on-call per service

???
Microservices shine when many teams are blocked on a shared deploy. The cost is real: every hop can fail, you need sagas instead of transactions, and each service carries operational overhead.

---

<!-- layout: numbers -->
# Availability multiplies down
- **99.9%** per service in a chain
- **5 services** in series on the critical path
- **~99.5%** best case for the whole request

???
If a request needs five services in series, their availabilities multiply. Five services at 99.9 percent give about 99.5 percent. The fix is to remove services from the critical path with async calls, caches and fallbacks.

---

<!-- layout: compare -->
# Event-driven coordination
## Choreography
- Services react to events
- Loosely coupled
- Flow is implicit and hard to see
## Orchestration
- A workflow drives each step
- Flow is explicit and observable
- Orchestrator must be reliable

???
Event-driven is a way services talk, not a separate world. Choreography suits fan-out side effects like emails and indexing. Orchestration suits business processes with steps and compensations, like booking and payment.

---

<!-- layout: bullets -->
# Serverless: a deployment model
- No servers, scale to zero, pay per invocation
- **Cold starts** add latency on new instances
- Platform limits on duration, memory, concurrency
- Can cost more than servers at steady load

???
Serverless is great for spiky traffic, event handlers and small teams. Watch cold starts, platform limits, and the bill at sustained high load. Also watch downstream systems: a thousand function instances can open a thousand database connections.

---

<!-- layout: diagram -->
# Cells: partition customers, not features
```mermaid
flowchart TD
  U["Requests"] --> CR["Cell router"]
  CR --> C1["Cell 1"]
  CR --> C2["Cell 2"]
  CR --> C3["Cell 3"]
```
Each cell is a full stack serving a fixed set of customers.

???
Microservices limit failure to a feature. Cells limit failure to a slice of customers. Each cell is a complete independent copy of the stack, and a thin router maps each customer to a cell.

---

<!-- layout: numbers -->
# Blast radius with cells
- **20 cells** of equal size
- **~5%** of customers hit by a cell failure
- **1 cell** at a time for each deploy

???
With twenty equal cells, one cell failing hits about five percent of customers. Deploys roll out cell by cell, so a bad change is caught small. Cells also have a capped size you can load-test.

---

<!-- layout: anim -->
# One fault, two blast radii

```anim
{
  "type": "bars",
  "title": "Customers hit by one fault",
  "unit": "% of customers",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "No cells", "value": 100 }], "highlight": ["No cells"], "caption": "A bad payments deploy hits every customer." },
    { "bars": [{ "label": "No cells", "value": 100 }, { "label": "20 equal cells", "value": 5 }], "highlight": ["20 equal cells"], "caption": "With 20 cells, one cell fault hits about 5%." }
  ]
}
```

Cells cap the share of customers one failure can reach.

???
Microservices isolate functions, not customers, so a bad deploy in payments still reaches everyone. Split the same stack into twenty equal cells and a cell-level fault reaches about five percent of customers. Nothing became more reliable; the failure simply has a smaller boundary.

---

<!-- layout: bullets -->
# Rules for cells
- Pick a partition key: customer, tenant or account
- Keep the router minimal, cached, statically stable
- Cap cell size; grow by adding cells
- Plan cross-cell reporting on a separate path

???
The router is the one shared component, so keep it to a lookup and a forward that works from cached mappings. Big tenants may need their own cell. Admin reports that span cells need their own pipeline.

---

<!-- layout: diagram -->
# Splitting with the strangler fig
```mermaid
flowchart LR
  C["Clients"] --> F["Facade"]
  F --> S["New service"]
  F --> M["Monolith"]
  M -.-> S
```
Route one capability at a time, then move data ownership.

???
Put a facade in front, carve one capability out, feed it change events, shift traffic gradually, then make the new service the source of truth. Finally delete the old code, the step everyone skips.

---

<!-- layout: anim -->
# The strangler fig, step by step

```anim
{
  "type": "graph",
  "title": "Strangling out search",
  "nodes": [
    { "id": "c", "label": "Clients", "col": 0, "row": 1 },
    { "id": "f", "label": "Facade", "col": 1, "row": 1 },
    { "id": "m", "label": "Monolith", "col": 3, "row": 2 },
    { "id": "s", "label": "Search service", "col": 3, "row": 0 }
  ],
  "edges": [
    { "from": "c", "to": "f" },
    { "from": "f", "to": "m" },
    { "from": "f", "to": "s", "label": "/search" },
    { "from": "m", "to": "s" }
  ],
  "frames": [
    { "active": ["c", "f", "m"], "edges": [["c", "f"], ["f", "m"]], "muted": ["s"], "caption": "All traffic still reaches the monolith via the facade." },
    { "active": ["m", "s"], "edges": [["m", "s"]], "status": { "s": "building" }, "caption": "Change events feed the new service." },
    { "active": ["c", "f", "m", "s"], "edges": [["c", "f"], ["f", "m"], ["f", "s"]], "status": { "s": "small share" }, "caption": "A small share of search traffic moves and results are compared." },
    { "active": ["c", "f", "s"], "edges": [["c", "f"], ["f", "s"]], "status": { "s": "owns data", "m": "code deleted" }, "caption": "Search moves fully, owns its data, and old code is deleted." }
  ]
}
```

Move traffic first, data ownership second, deletion last.

???
The facade goes in first, while every request still reaches the monolith. Change events then feed the new search service. A small share of search traffic moves over and results are compared before all of it moves. Finally the service owns its data and the old code is deleted.

---

<!-- layout: bullets -->
# Finding good seams
- Business capabilities and bounded contexts
- Tables rarely joined with other modules
- Low change coupling in version control
- Very different scaling or reliability needs

???
Good seams come from the domain, from data ownership, from what changes together in commits, and from operational differences. If two modules change together most of the time, keep them together.

---

<!-- layout: quiz -->
# Pricing and promotions change together 70% of the time. Split them?
- Yes, two teams means two services
- Yes, but share one database
- No, keep them together or find a cleaner seam first (correct)
- No, merge everything into one service

???
High change coupling means most features would need two coordinated deploys, a distributed monolith. Keep them in one service, or refactor toward a stable interface before splitting.

---

<!-- layout: recap -->
# Recap
- A style chooses code, data, deploy and failure boundaries
- Start modular; split when a shared boundary hurts
- Keep non-essential calls off the critical path
- Serverless trades servers for cold starts and limits
- Cells bound blast radius by customer
- Strangle gradually and delete the old code

???
Match the style to team size, domain stability and failure tolerance. Next we turn designs into numbers: fleet sizes, storage and a monthly bill.
