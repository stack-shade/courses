---
title: "Continuous delivery and deployment strategies"
subtitle: "Module 5: CI/CD and infrastructure as code"
---

<!-- layout: title -->
# Continuous delivery and deployment strategies
Turn a release into a dial you can turn back.

???
CI gave us one tested artifact. This lesson moves it to production safely. We cover environments and promotion, rolling, blue-green and canary deploys, feature flags, and how to roll back.

---

<!-- layout: numbers -->
# Same bad release, two outcomes
- **1,000 req/s**, release fails **4%** of requests
- **~16,800** failed requests deployed to everyone at once
- **~1,200** failed requests with a 5% canary for 10 minutes

???
The code is equally broken in both cases. Deployed to everyone, it fails about sixteen thousand eight hundred requests before rollback. Sent to five percent of traffic first and stopped by an automated check, it fails about twelve hundred. The strategy made the difference, not the code.

---

<!-- layout: diagram -->
# Build once, promote, then choose a strategy
```mermaid
flowchart LR
    CI["image sha-9fceb02"] --> S["staging"]
    S --> G{"checks and approval"}
    G --> P["production"]
    P --> D{"strategy"}
    D --> C["canary"]
    D --> BG["blue-green"]
```
The same image everywhere; only config changes.

???
The image built in CI goes to staging, passes gates, then goes to production unchanged. Environments differ only in configuration. Then a deployment strategy decides how fast production users see it.

---

<!-- layout: compare -->
# Delivery versus deployment
## Continuous delivery
- Every passing change **can** ship
- A person approves production
- Gate: required reviewers on the environment
## Continuous deployment
- Every passing change **does** ship
- No human gate
- Needs strong tests and automated rollback

???
The two terms differ by one approval. Continuous delivery keeps main releasable and a human presses the button. Continuous deployment removes the button, which only works if the pipeline and the rollout checks are trustworthy.

---

<!-- layout: code -->
# Environments in a workflow
```yaml
deploy-production:
  needs: deploy-staging
  runs-on: ubuntu-latest
  environment: production
  steps:
    - uses: actions/checkout@v7
    - run: ./scripts/deploy.sh production "$IMAGE"
      env:
        IMAGE: registry.example.com/shop/api:${{ github.sha }}
```

???
The production job needs the staging job and names the production environment. If that environment has required reviewers, the job waits for approval and only then receives production secrets. The image reference is the commit SHA, the same one staging used.

---

<!-- layout: section -->
# Three ways to replace running code
Rolling, blue-green and canary.

???
Each strategy answers two questions differently. How many users see the new version, how quickly? And how fast can you go back?

---

<!-- layout: bullets -->
# Rolling deploys
- Replace instances in batches behind a load balancer
- Kubernetes: `maxSurge` and `maxUnavailable`, default **25%** each
- Little extra capacity needed
- v1 and v2 serve traffic **at the same time**
- Rollback is another rollout, just as slow

???
Rolling is the default on most platforms. It is cheap, but both versions run together for the whole rollout, so they must be compatible. And undoing it takes as long as doing it.

---

<!-- layout: anim -->
# Blue-green switch

```anim
{
  "type": "graph",
  "title": "Blue-green",
  "nodes": [
    { "id": "lb", "label": "Router", "col": 0, "row": 1 },
    { "id": "b", "label": "Blue v1", "col": 2, "row": 0 },
    { "id": "g", "label": "Green v2", "col": 2, "row": 2 },
    { "id": "db", "label": "Database", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "lb", "to": "b" },
    { "from": "lb", "to": "g" },
    { "from": "b", "to": "db" },
    { "from": "g", "to": "db" }
  ],
  "frames": [
    { "active": ["lb", "b", "db"], "edges": [["lb", "b"], ["b", "db"]], "status": { "b": "live" }, "caption": "Blue serves all traffic." },
    { "active": ["g", "db"], "edges": [["g", "db"]], "status": { "b": "live", "g": "smoke tests" }, "caption": "Green gets v2 and is tested directly." },
    { "active": ["lb", "g", "db"], "edges": [["lb", "g"], ["g", "db"]], "status": { "g": "live", "b": "standby" }, "caption": "The router flips all traffic to green." },
    { "active": ["lb", "b", "db"], "edges": [["lb", "b"], ["b", "db"]], "status": { "b": "live", "g": "rolled back" }, "caption": "Flipping back takes seconds." }
  ]
}
```

???
Blue serves users while green receives the new version and gets smoke-tested with production config. The router then flips everything to green. If errors rise, it flips back in seconds. Notice both share one database, so the schema must suit both versions.

---

<!-- layout: anim -->
# Canary traffic shift

```anim
{
  "type": "bars",
  "title": "Canary traffic shift",
  "unit": "% of traffic",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "v1 stable", "value": 100 }, { "label": "v2 canary", "value": 0 }], "caption": "v1 takes all traffic." },
    { "bars": [{ "label": "v1 stable", "value": 95 }, { "label": "v2 canary", "value": 5 }], "highlight": ["v2 canary"], "caption": "5% to v2 while metrics are compared." },
    { "bars": [{ "label": "v1 stable", "value": 75 }, { "label": "v2 canary", "value": 25 }], "highlight": ["v2 canary"], "caption": "Healthy, so 25%." },
    { "bars": [{ "label": "v1 stable", "value": 50 }, { "label": "v2 canary", "value": 50 }], "highlight": ["v2 canary"], "caption": "Still healthy, so 50%." },
    { "bars": [{ "label": "v1 stable", "value": 0 }, { "label": "v2 canary", "value": 100 }], "highlight": ["v2 canary"], "caption": "v2 takes all traffic." }
  ]
}
```

???
The canary starts with five percent of real traffic. At each step an analysis compares its error rate and latency with the stable version over the same window. Only if they match does the share go up to twenty-five, fifty, then one hundred percent. If they diverge at any step, traffic returns to v1.

---

<!-- layout: bullets -->
# Making canaries trustworthy
- **Compare** with the stable version, not a fixed threshold
- Enough traffic: **5% of 1,000 req/s for 10 min = 30,000** requests
- Automate promote and abort from metrics
- Pin each user to one version by user ID hash

???
A rise in errors on both versions is probably not your release; a rise on the canary only probably is. Small regressions need many requests to see. Automation decides faster and more consistently than a tired person at midnight.

---

<!-- layout: statement -->
# Deploy is not release
Feature flags put new code on servers with the behaviour switched off.

???
A feature flag is a runtime condition. You deploy code dark, then release it to staff, one percent of users, then everyone. Turning it off is a config change that takes seconds, with no deploy.

---

<!-- layout: diagram -->
# A flag's life
```mermaid
flowchart LR
    D["deploy, flag off"] --> S["staff"]
    S --> P1["1% of users"]
    P1 --> A["all users"]
    A --> R["delete flag"]
    P1 -->|"errors"| OFF["flag off"]
```
Every flag needs an owner and a removal date.

???
The flag widens in steps and can be switched off at any point. Once the feature is fully out, delete the flag and the old path. Flags left in place multiply test paths and become debt.

---

<!-- layout: diagram -->
# Expand and contract keeps rollback possible
```mermaid
flowchart LR
    E["add new column"] --> W["write both"]
    W --> B["backfill"]
    B --> R["read new"]
    R --> C["drop old, later"]
```
Every step works with the previous code.

???
Code rolls back in seconds; a dropped column does not. Expand and contract keeps each release compatible with the one before. Only drop the old column once you are sure you will not roll back.

---

<!-- layout: numbers -->
# Worked example: extra failed requests
- **~14,700** all at once, 7 minutes to recover
- **~10,850** blue-green, slow detection, 10 s switch-back
- **~210** canary at 5%, aborted after 2 minutes
- **~105** feature flag at 1%, off in seconds

???
These are illustrative numbers for the same bad release. Blue-green rolls back fast but exposes everyone until the alert fires. The canary limits exposure and is caught by comparison within two minutes. A flag at one percent is smaller still.

---

<!-- layout: compare -->
# Choosing a strategy
## Canary
- High traffic, good metrics
- Smallest blast radius
- Needs traffic splitting and time
## Blue-green
- Low traffic, instant switch-back
- Double capacity during switch
- 100% exposure at the flip

???
For a busy API with solid monitoring, canaries win. For a low-traffic worker, a canary cannot gather enough data, so blue-green's instant switch-back is the better tool. Many teams combine strategies with feature flags.

---

<!-- layout: quiz -->
# A release drops a column that the previous version reads. What breaks?
- Nothing, the new code does not need the column
- Only the canary's metrics
- Rollback and any mixed-version period (correct)
- The CI pipeline

???
During a rolling or canary deploy, old instances still read that column and fail. And if you roll back, the old code cannot run at all. Expand and contract avoids this.

---

<!-- layout: recap -->
# Recap
- Build once; promote the same artifact with gates
- Rolling: cheap, slow rollback; blue-green: instant switch-back
- Canary: shift traffic in steps, **compare** with stable
- Feature flags separate deploy from release
- Expand and contract; practise rollback before you need it

???
A deployment strategy is how you control blast radius and recovery time. Pick by traffic and risk, and keep the database compatible both ways. Next lesson we apply the same discipline to the infrastructure itself.
