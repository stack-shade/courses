---
title: "Continuous delivery and deployment strategies"
slug: "23-continuous-delivery-and-deployment-strategies"
number: 23
module: "automation"
summary: "Environments and promotion, rolling, blue-green and canary deploys, feature flags, and rolling back fast and safely."
objectives:
  - "Promote one build artifact through environments with gates"
  - "Choose rolling, blue-green or canary for a given service"
  - "Separate deploy from release with feature flags, and roll back fast and safely"
prerequisites: ["22-continuous-integration"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "GitHub Docs: Managing environments for deployment"
    url: "https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments"
  - title: "Kubernetes documentation: Deployments (rolling update strategy)"
    url: "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/"
  - title: "Google SRE Workbook: Canarying releases"
    url: "https://sre.google/workbook/canarying-releases/"
  - title: "BlueGreenDeployment (Martin Fowler)"
    url: "https://martinfowler.com/bliki/BlueGreenDeployment.html"
  - title: "Feature Toggles (Pete Hodgson, martinfowler.com)"
    url: "https://martinfowler.com/articles/feature-toggles.html"
  - title: "The Twelve-Factor App: Build, release, run"
    url: "https://12factor.net/build-release-run"
---

## Why this matters

A shop's API serves 1,000 requests per second across 20 servers. On Thursday a release goes out to all 20 at once. It contains a bug that fails 4% of checkout requests: a missing null check on one payment type. Monitoring raises an alert after 5 minutes. Rolling back takes another 2 minutes because someone has to find the previous version number.

That is 7 minutes at 1,000 × 0.04 = 40 failed requests per second, or about 16,800 failed requests. Every customer was exposed.

Now run the same bad release differently. Send it first to 5% of traffic and watch for 10 minutes. Failures are 1,000 × 0.05 × 0.04 = 2 per second. An automated check compares the error rates and stops the release. Even if it needs the whole 10-minute step, that is about 1,200 failed requests, 14 times fewer, and 95% of customers never saw the bug.

The code was equally bad both times. What changed was the **deployment strategy**. This lesson covers how a tested artifact moves to production and the four main ways to expose it to users: rolling, blue-green, canary and feature flags. It also covers the part people forget until they need it: rolling back.

## Mental model

Treat a release as a dial, not a switch. Continuous integration (lesson 22) produced one artifact, an image tagged with a commit SHA. **Delivery** moves that same artifact through environments. **Deployment strategy** decides how quickly the dial turns from 0% to 100% of users in production, and how fast you can turn it back.

```mermaid
flowchart LR
    CI["CI: build once, image sha-9fceb02"] --> S["staging"]
    S --> G{"checks and approval"}
    G -->|"pass"| P["production"]
    P --> D{"strategy"}
    D --> R["rolling"]
    D --> BG["blue-green"]
    D --> C["canary"]
    D --> F["feature flag"]
```

Notice that the same image moves from staging to production. Nothing is rebuilt. The environments differ only in configuration (lesson 25) and in who uses them.

Two terms are often mixed up:

- **Continuous delivery:** every change that passes the pipeline *can* be released at any time, usually with a human pressing the button for production.
- **Continuous deployment:** every change that passes the pipeline *is* released to production automatically.

Both need the same pipeline. The difference is one approval gate.

## Environments and promotion

An **environment** is a full running copy of the system with its own configuration and data: for example `dev`, `staging` and `production`. **Promotion** means deploying the exact artifact that passed one environment into the next.

What makes promotion trustworthy:

- **Same artifact.** Deploy by immutable reference: the image digest or the commit SHA tag, never `latest`.
- **Config outside the artifact.** The image is the same; only environment variables and secrets differ. The Twelve-Factor App calls this separating build, release and run: a release is a build combined with one environment's config.
- **Gates between stages.** Automated checks (smoke tests, error rates) and, where needed, a human approval.
- **Staging that resembles production.** Same OS, same database engine and major version, same network shape. It can be smaller.

GitHub Actions models this with **environments**. A job that names an environment can be held until required reviewers approve, can be restricted to certain branches, and gets that environment's secrets only. Other CI systems have equivalents, such as GitLab environments and protected environments.

```yaml
jobs:
  deploy-staging:
    runs-on: ubuntu-latest
    environment: staging
    steps:
      - uses: actions/checkout@v7
      - run: ./scripts/deploy.sh staging "registry.example.com/shop/api:${{ github.sha }}"

  deploy-production:
    needs: deploy-staging
    runs-on: ubuntu-latest
    environment: production
    steps:
      - uses: actions/checkout@v7
      - run: ./scripts/deploy.sh production "registry.example.com/shop/api:${{ github.sha }}"
```

If the `production` environment has required reviewers, the second job pauses after staging succeeds and waits for an approval. The image reference is identical in both jobs.

## Rolling, blue-green and canary

### Rolling deploys

A **rolling deploy** replaces old instances with new ones a few at a time. A load balancer only sends traffic to instances that pass a readiness check, so users hit a mix of old and new during the rollout.

Kubernetes Deployments do this by default. Two settings control the pace: `maxSurge`, how many extra pods may exist above the desired count, and `maxUnavailable`, how many may be missing. Both default to 25%. With 20 replicas, that is 5 extra pods and 5 unavailable at most, so the rollout moves in batches of roughly 5 to 10.

```anim
{
  "type": "array",
  "title": "Rolling deploy across 8 instances, 2 at a time",
  "frames": [
    { "values": ["v1", "v1", "v1", "v1", "v1", "v1", "v1", "v1"], "caption": "All 8 instances run v1." },
    { "values": ["v2", "v2", "v1", "v1", "v1", "v1", "v1", "v1"], "highlight": [0, 1], "caption": "Two instances drain, update to v2 and pass readiness checks." },
    { "values": ["v2", "v2", "v2", "v2", "v1", "v1", "v1", "v1"], "highlight": [2, 3], "caption": "The next two follow. Users now hit both versions." },
    { "values": ["v2", "v2", "v2", "v2", "v2", "v2", "v1", "v1"], "highlight": [4, 5], "caption": "Six of eight instances run v2." },
    { "values": ["v2", "v2", "v2", "v2", "v2", "v2", "v2", "v2"], "done": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "All instances run v2 with no extra servers needed." }
  ]
}
```

Notice that both versions serve traffic at the same time for the whole rollout. Your v2 must work alongside v1: same database schema, compatible API responses, compatible messages on queues.

Rolling deploys are cheap (little or no extra capacity) and built into most platforms. Their weakness is rollback: undoing a rolling deploy is another rolling deploy, which takes as long as the first. And unless you pause the rollout, a bad release reaches everyone in minutes.

### Blue-green deploys

A **blue-green deploy** runs two full production environments. Blue serves all traffic. You deploy the new version to green, test it there with production config, then switch the router so green gets all traffic. Blue stays running, idle, as an instant rollback.

```anim
{
  "type": "graph",
  "title": "Blue-green switch",
  "nodes": [
    { "id": "u", "label": "Users", "col": 0, "row": 1 },
    { "id": "lb", "label": "Router", "col": 1, "row": 1 },
    { "id": "b", "label": "Blue v1", "col": 3, "row": 0 },
    { "id": "g", "label": "Green v2", "col": 3, "row": 2 },
    { "id": "db", "label": "Database", "col": 5, "row": 1 }
  ],
  "edges": [
    { "from": "u", "to": "lb" },
    { "from": "lb", "to": "b" },
    { "from": "lb", "to": "g" },
    { "from": "b", "to": "db" },
    { "from": "g", "to": "db" }
  ],
  "frames": [
    { "active": ["u", "lb", "b", "db"], "edges": [["u", "lb"], ["lb", "b"], ["b", "db"]], "status": { "b": "live" }, "caption": "Blue runs v1 and takes all traffic." },
    { "active": ["g"], "status": { "b": "live", "g": "deploying" }, "caption": "Green gets v2 while blue keeps serving users." },
    { "active": ["g", "db"], "edges": [["g", "db"]], "status": { "b": "live", "g": "smoke tests" }, "caption": "Smoke tests hit green directly, with production config and data." },
    { "active": ["u", "lb", "g", "db"], "edges": [["u", "lb"], ["lb", "g"], ["g", "db"]], "status": { "g": "live", "b": "standby" }, "caption": "The router switches all traffic to green in one step." },
    { "active": ["u", "lb", "b", "db"], "edges": [["u", "lb"], ["lb", "b"], ["b", "db"]], "status": { "b": "live", "g": "rolled back" }, "caption": "If errors rise, switching back to blue takes seconds." }
  ]
}
```

Notice that both environments share one database. The switch is instant for code, but the schema must suit both versions, exactly as with rolling deploys.

Blue-green gives fast, simple rollback and a chance to test the real environment before users arrive. It costs double capacity during the switch, and the switch exposes 100% of users at once. Long-lived connections, such as WebSockets, also need draining from the old side.

### Canary deploys

A **canary deploy** sends a small share of real traffic to the new version, compares its health to the old version, and increases the share in steps only while the new version looks as good as the old. The name comes from the canaries miners once carried to detect gas.

```anim
{
  "type": "bars",
  "title": "Canary traffic shift",
  "unit": "% of traffic",
  "max": 100,
  "frames": [
    { "bars": [{ "label": "v1 stable", "value": 100 }, { "label": "v2 canary", "value": 0 }], "caption": "Before the release, v1 takes all traffic." },
    { "bars": [{ "label": "v1 stable", "value": 95 }, { "label": "v2 canary", "value": 5 }], "highlight": ["v2 canary"], "caption": "Step 1: 5% goes to v2 for 10 minutes while error rates are compared." },
    { "bars": [{ "label": "v1 stable", "value": 75 }, { "label": "v2 canary", "value": 25 }], "highlight": ["v2 canary"], "caption": "v2 matches v1, so the share rises to 25%." },
    { "bars": [{ "label": "v1 stable", "value": 50 }, { "label": "v2 canary", "value": 50 }], "highlight": ["v2 canary"], "caption": "Still healthy, so traffic splits evenly." },
    { "bars": [{ "label": "v1 stable", "value": 0 }, { "label": "v2 canary", "value": 100 }], "highlight": ["v2 canary"], "caption": "v2 takes all traffic and v1 is scaled down." }
  ]
}
```

Notice that each step is a decision point. If the canary's error rate or latency is worse than the stable version's at any step, traffic goes back to 100% v1, and only the canary's small share of users was affected.

How to make canaries work:

- **Compare, do not just threshold.** Compare the canary with the stable version over the same window. A rise in errors across both is probably not the release; a rise in the canary only probably is.
- **Get enough traffic.** At 1,000 requests per second, 5% for 10 minutes is 30,000 requests. If the normal error rate is 0.5%, you expect about 150 errors on the canary; a jump to 1,200 is unmistakable. A subtle change from 0.5% to 0.6% needs far more traffic to tell apart from noise. Low-traffic services need longer steps or larger shares.
- **Automate the decision.** Tools such as Argo Rollouts, Flagger or cloud deploy services can move traffic and roll back from metrics. A person watching dashboards at step 4 of 5 at midnight is a weak gate.
- **Route consistently.** Pin each user to one version, for example by a hash of the user ID, so one person does not flip between versions on each click.

Canaries cost little extra capacity and limit the blast radius best. They need good metrics, a router that can split traffic by percentage, and patience.

## Feature flags: deploy is not release

A **feature flag** is a runtime condition that turns code on or off without a new deploy:

```python
if flags.enabled("new_checkout", user_id=user.id):
    return new_checkout(cart)
return old_checkout(cart)
```

Flags separate two events that strategies so far have tied together:

- **Deploy:** new code is running on servers.
- **Release:** users experience the new behaviour.

With a flag, you deploy the code dark (flag off), then release by turning the flag on for staff, then 1% of users, then everyone. Turning a feature off is a configuration change that takes effect in seconds, with no rollback deploy.

```mermaid
flowchart LR
    D["deploy with flag off"] --> S["on for staff"]
    S --> P1["on for 1% of users"]
    P1 --> P2["on for 50%"]
    P2 --> A["on for all"]
    A --> R["remove flag and old code"]
    P1 -->|"errors rise"| OFF["flag off in seconds"]
```

Notice the last box. A flag is temporary code. Once the feature is fully released, delete the flag and the old path.

Kinds of flags, each with a different lifetime:

| Kind | Purpose | Lifetime |
|---|---|---|
| Release flag | Hide unfinished or risky work | Days to weeks |
| Experiment flag | A/B test variants | Weeks |
| Ops flag (kill switch) | Turn off an expensive feature under load | Long-lived, documented |
| Permission flag | Enable features per customer or plan | Long-lived, really product config |

Flags have costs. Each one doubles the code paths it guards, so two flags make four combinations to test. Flags left on forever become **flag debt**. The flag service becomes a dependency, so decide what each flag defaults to if the service is unreachable. Give every release flag an owner and a removal date.

## Rolling back safely

Every strategy needs a fast, practised way back.

- **Roll back:** run the previous artifact. Fast if you deploy by immutable tag and keep the previous version available. Blue-green and canaries make this nearly instant.
- **Roll forward:** ship a new fix. Sometimes it is the only option, for example after a data migration, but it is slower under stress because the fix must pass the pipeline.
- **Flag off:** for flagged features, the fastest of all.

The hard part is the database. Code rolls back in seconds; a dropped column does not come back. Use the **expand and contract** pattern so every deploy is compatible with the version before it:

```mermaid
flowchart LR
    E["1 expand: add new column, nullable"] --> W["2 deploy code that writes both"]
    W --> B["3 backfill old rows"]
    B --> R["4 deploy code that reads new column"]
    R --> C["5 contract: drop old column later"]
```

Notice that at every step, both the current and the previous version of the code work with the schema. That is what makes it safe to roll back the code at any step, and safe to run v1 and v2 side by side during a rolling or canary deploy. The contract step happens only after you are sure you will not need to roll back.

## Worked example

The shop from the opening has 1,000 requests per second on 20 instances. Baseline error rate is 0.5%. The bad release fails 4% of requests. Detection by threshold alerting takes 5 minutes; a manual rollback takes 2 more. Compare strategies for this bad release. All numbers are illustrative.

**All at once.** 100% exposure for 7 minutes (420 seconds). Extra failures: 1,000 × (0.04 − 0.005) × 420 ≈ **14,700**. (The 16,800 in the opening counted all failed requests, including the 0.5% baseline.)

**Rolling, 25% batches, about 2 minutes per batch.** Exposure grows: 25% for minutes 0 to 2, 50% for 2 to 4, 75% for 4 to 5, when the alert fires. The team pauses and rolls back, which reverses the batches over about 4 more minutes. Adding it up: 25% × 2 + 50% × 2 + 75% × 1 = 225 percent-minutes before detection, and about 150 during the rollback, so roughly 42% average exposure over 9 minutes (540 seconds): 1,000 × 0.42 × 0.035 × 540 ≈ **7,900**. Better, but rollback is slow because it is another rollout.

**Blue-green.** Smoke tests on green may not hit the failing payment type, so assume the switch happens. Exposure is 100%, but rollback is a router flip of a few seconds. 5 minutes to detect plus about 10 seconds to switch back is 310 seconds: 1,000 × 0.035 × 310 ≈ **10,850**. Rollback is quick; detection is the slow part.

**Canary at 5% with automated analysis.** The analysis compares canary and stable error rates each minute. After about 2 minutes the canary has seen 1,000 × 0.05 × 120 = 6,000 requests, with about 240 errors against 30 expected at baseline. The gap is clear and the rollout aborts. Extra failures: 1,000 × 0.05 × 0.035 × 120 ≈ **210**.

**Feature flag at 1%.** If the change sat behind a flag at 1% of users, extra failures over 5 minutes would be 1,000 × 0.01 × 0.035 × 300 ≈ **105**, and turning it off takes seconds without a deploy.

| Strategy | Exposure at detection | Rollback time | Extra failed requests |
|---|---|---|---|
| All at once | 100% | 2 min | ~14,700 |
| Rolling 25% | 75% | ~4 min | ~7,900 |
| Blue-green | 100% | ~10 s | ~10,850 |
| Canary 5%, automated | 5% | seconds | ~210 |
| Flag at 1% | 1% | seconds | ~105 |

The team picks canary deploys for the API and feature flags for large user-facing changes. They keep blue-green for the batch worker, which has too little traffic for a canary to measure but benefits from instant switch-back.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Rolling | Cheap, built into platforms | Mixed versions; slow rollback; fast exposure | Low-risk changes, stateless services |
| Blue-green | Instant switch-back; test real env first | Double capacity; 100% exposure on switch | Low-traffic services, risky infra changes |
| Canary | Smallest blast radius from real traffic | Needs traffic splitting, metrics, time | High-traffic services with good monitoring |
| Feature flag | Release in seconds, per user, no deploy | Code paths multiply; flag debt | User-facing features, gradual launches |
| Manual approval gate | A person checks before production | Slower; people approve without looking | Regulated or rare, high-risk releases |

Failure modes to plan for:

- **Incompatible schema change.** v2 drops a column v1 still reads, so a rollback or mixed-version period fails. Use expand and contract.
- **Canary too small to see the bug.** A bug that affects 1 user in 10,000 will not show in 30,000 canary requests. Combine canaries with good tests and longer bake times.
- **Sticky sessions break the split.** Users stuck to old instances skew canary metrics. Route by a stable user key.
- **The previous artifact is gone.** A registry cleanup deleted the old image. Keep the last several production artifacts.

## Common mistakes

- **Deploying `latest`:** you cannot say which build is running or roll back to a specific one. Deploy by commit SHA tag or digest.
- **Calling a canary healthy because nothing paged:** absence of alerts is not evidence. Compare canary metrics with the stable version over the same window.
- **Dropping a column in the same release that stops using it:** rollback then breaks. Contract only after the new code has been stable for a while.
- **Never practising rollback:** the first rollback happens during an outage, under pressure. Roll back on purpose in staging regularly.
- **Leaving flags forever:** every flag doubles test paths. Set an owner and a removal date when creating it.
- **Staging that does not resemble production:** a different database version hides real bugs. Match engines and versions, even at smaller scale.

## In an interview

The question usually sounds like "How would you release a risky change to a service with 10 million users?" or "What deployment strategy would you use, and why?"

A strong answer builds once and promotes the same artifact through environments with gates. It picks a strategy by traffic and risk: a canary with automated comparison against the stable version for high traffic, blue-green for instant switch-back where traffic is low, rolling for routine low-risk changes. It separates deploy from release with feature flags, and addresses the database with expand and contract so rollback stays possible.

Likely follow-ups:

- **"How do you know the canary is healthy?"** Compare its error rate, latency and key business metrics against the stable version over the same period, with enough requests to tell a real difference from noise.
- **"Can you always roll back?"** Code yes, data not always. Keep each release compatible with the previous schema, and roll forward when a migration cannot be undone.
- **"Blue-green or canary?"** Blue-green gives instant rollback but full exposure; canary limits exposure but needs traffic and metrics. Many teams combine them.

## Practice

1. A service handles 200 requests per second. You canary at 10% for 15 minutes. How many requests does the canary see? Would that reliably detect an error rate rising from 1% to 1.1%?

> [!TIP]
> **Answer:** 200 × 0.1 × 900 s = 18,000 requests. At 1% you expect about 180 errors and at 1.1% about 198. Random variation on 180 events is about √180 ≈ 13 errors, so a gap of 18 is less than 1.5 times the noise and would not be detected reliably. Run the step longer, use a larger share, or rely on tests for small regressions.

2. A release renames the `user_name` column to `username`. Plan the deploys so that you can roll back the code at any point.

> [!TIP]
> **Answer:** Deploy 1: add `username` as nullable. Deploy 2: code writes both columns and reads `user_name`. Backfill `username` for old rows. Deploy 3: code reads `username`, still writes both. After a safe period, deploy 4: stop writing `user_name`; then drop it. Each step works with the previous version.

3. Your batch worker processes 50 jobs per minute and runs on 2 instances. Which strategy fits, and why not a canary?

> [!TIP]
> **Answer:** Blue-green, or rolling with a pause after the first instance. A canary needs enough traffic to compare error rates; 50 jobs a minute split 5% gives 2 or 3 jobs a minute to the canary, far too few to measure. Blue-green gives an instant switch-back instead.

## Recap

- Build one artifact in CI and promote it unchanged through environments; only configuration differs.
- Continuous delivery means always releasable; continuous deployment means released automatically.
- Rolling deploys replace instances in batches; cheap, but rollback is slow and versions mix.
- Blue-green switches all traffic at once between two environments; rollback takes seconds.
- Canary deploys shift traffic in steps and compare health with the stable version; smallest blast radius.
- Feature flags separate deploy from release; remove them when the feature is done.
- Keep every release schema-compatible with the previous one using expand and contract, and practise rollback.

## Further reading

- [GitHub Docs: Managing environments for deployment](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments): required reviewers, branch rules and environment secrets.
- [Kubernetes: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/): rolling update strategy, `maxSurge`, `maxUnavailable` and rollout undo.
- [Google SRE Workbook: Canarying releases](https://sre.google/workbook/canarying-releases/): how to size, measure and evaluate canaries.
- [BlueGreenDeployment (Martin Fowler)](https://martinfowler.com/bliki/BlueGreenDeployment.html): the original short description of the pattern and its database caveat.
- [Feature Toggles (Pete Hodgson)](https://martinfowler.com/articles/feature-toggles.html): categories of flags and how to manage their cost.
- [The Twelve-Factor App: Build, release, run](https://12factor.net/build-release-run): why a release is a build plus config.
