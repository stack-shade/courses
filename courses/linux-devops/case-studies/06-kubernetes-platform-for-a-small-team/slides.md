---
title: "Design a Kubernetes platform for a small team"
subtitle: "Case study 6: self-service deploys without making everyone a Kubernetes expert"
---

<!-- layout: title -->
# Design a Kubernetes platform for a small team
Ten developers, fifteen services, half of one platform engineer

???
A small team moving to Kubernetes can easily end up with fifteen different, half-correct sets of manifests. In this case study we design a platform that lets developers deploy many times a day through a tiny contract. The cluster enforces safety by default, and one engineer can run it part-time.

---

<!-- layout: bullets -->
# Requirements
- New service running in dev within **one hour**
- Deploy by merging a PR; no `kubectl apply` from laptops
- HTTPS, probes, autoscaling and logs without writing them
- Rollback in under **5 minutes**
- One team cannot starve or reach another team's pods

???
The functional requirements are about speed for developers. The non-functional ones are about safety and running cost. The scarce resource is not nodes, it is the platform engineer's time, so every choice must reduce operating effort.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **~60 pods** at peak in production, 15 services
- **~19 cores** and 23 GiB of requests, platform included
- **9 nodes** of 4 vCPU across 3 zones
- **~1,155** per month for prod nodes and control plane (hypothetical)

???
Sixty pods at a quarter core each is fifteen cores, plus about four for platform components. With about three and a half allocatable cores per node, that is six nodes, plus headroom for drains. Nine nodes give three per zone, so losing a zone still leaves enough for off-peak load.

---

<!-- layout: code -->
# The app contract
```yaml
name: checkout
team: payments
image: registry.example.com/payments/checkout
port: 8080
replicas: { min: 3, max: 10 }
resources: { cpu: 250m, memory: 256Mi }
health: { ready: /healthz/ready, live: /healthz/live }
route: { host: checkout.example.com }
secrets: [checkout-db]
```

???
This short file is the whole interface developers learn. The platform chart turns it into a Deployment, Service, route, autoscaler, disruption budget and network policy. Every field added here is a field every developer must understand, so keep it small.

---

<!-- layout: diagram -->
# High-level design
```mermaid
flowchart LR
  SR["Service repo"] --> CI["CI"]
  CI --> REG[("Registry")]
  CI --> DR["Deployment repo"]
  DR --> GO["GitOps controller"]
  GO --> K["Prod cluster"]
  U["Users"] --> GW["Gateway"]
  GW --> K
```
Only the GitOps controller writes to production.

???
Developers touch only their service repository. CI builds the image and commits the new tag to the deployment repository. A GitOps controller pulls that change and makes the cluster match. Users arrive through a shared Gateway owned by the platform.

---

<!-- layout: diagram -->
# A deploy, step by step
```mermaid
sequenceDiagram
  participant CI as CI pipeline
  participant G as Deployment repo
  participant A as GitOps controller
  participant K as Cluster
  CI->>G: Commit tag a1b2c3d
  A->>G: See change
  A->>K: Apply manifests
  K-->>A: Rollout healthy
```

???
A deploy is just a commit that changes one image tag. The controller notices, applies the rendered manifests and reports health back. Promotion to staging and production is the same commit in another folder, with a required review for production.

---

<!-- layout: bullets -->
# Safe defaults in the chart
- Memory limit equals request; CPU request, no CPU limit
- `maxUnavailable: 0`: capacity never drops during a rollout
- Spread replicas across zones with topology spread
- Non-root, no privilege escalation, drop all capabilities
- HPA owns replicas; PDB allows one eviction at a time

???
Each line removes a decision developers would otherwise get wrong. The security context meets the restricted Pod Security Standard. The Deployment leaves out the replicas field so the autoscaler and GitOps do not fight over it.

---

<!-- layout: diagram -->
# Four guard rails per namespace
```mermaid
flowchart TD
  NS["team-payments-prod"] --> Q["Quota and LimitRange"]
  NS --> R["RoleBinding: view"]
  NS --> NP["NetworkPolicy: default deny"]
  NS --> PS["Pod Security: restricted"]
```
Applied by the platform repo; teams cannot remove them.

???
The namespace is the unit of tenancy. Quota caps what a team can request and LimitRange fills in missing requests. RBAC gives developers view in production and edit in development. Network policy blocks traffic by default, and pod security rejects privileged pods.

---

<!-- layout: anim -->
# Where quota errors hide
```anim
{
  "type": "terminal",
  "title": "A rollout stalls on quota",
  "frames": [
    { "lines": ["$ kubectl -n team-payments-dev get deploy checkout", "NAME       READY   UP-TO-DATE   AVAILABLE   AGE", "checkout   2/3     1            2           4d"], "caption": "Only 2 of 3 pods are ready." },
    { "lines": ["$ kubectl -n team-payments-dev get events --field-selector reason=FailedCreate", "12s   Warning   FailedCreate   replicaset/checkout-6d8f9c7b5"], "caption": "Simplified output: the ReplicaSet could not create a pod." },
    { "lines": ["$ kubectl -n team-payments-dev get events --field-selector reason=FailedCreate", "12s   Warning   FailedCreate   replicaset/checkout-6d8f9c7b5", "  exceeded quota: compute, requested: requests.cpu=2,", "  used: requests.cpu=7, limited: requests.cpu=8"], "caption": "The pod wants 2 cores; only 1 core of quota is left." }
  ]
}
```

???
The apply succeeded, so the developer thinks the deploy worked. The Deployment shows two of three ready. The real error is an event on the ReplicaSet: the new pod asked for two cores and the namespace has one left. The platform should surface these events in the controller's health status.

---

<!-- layout: compare -->
# Gateway API ownership split
## Platform owns
- The Gateway, listeners and ports
- Wildcard certificate and renewal
- Which namespaces may attach routes
## Teams own
- HTTPRoutes in their namespace
- Hostnames and path matches
- Backend Service and port

???
The Gateway API is built around this split of roles. The platform controls the shared entry point and its certificates. Teams attach their own routes without touching anything shared. New platforms should start here, especially since the community Ingress NGINX controller was announced for retirement.

---

<!-- layout: anim -->
# Rollback is a Git revert
```anim
{
  "type": "graph",
  "title": "A bad release and a revert",
  "nodes": [
    { "id": "g", "label": "Deploy repo", "col": 0, "row": 1 },
    { "id": "a", "label": "GitOps ctrl", "col": 2, "row": 1 },
    { "id": "v1", "label": "Pods v41", "col": 4, "row": 0 },
    { "id": "v2", "label": "Pods v42", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "g", "to": "a" },
    { "from": "a", "to": "v1" },
    { "from": "a", "to": "v2" }
  ],
  "frames": [
    { "active": ["v1"], "status": { "v1": "3 ready" }, "caption": "Production runs v41." },
    { "active": ["g", "a", "v2"], "edges": [["g", "a"], ["a", "v2"]], "status": { "v2": "0/1 ready" }, "caption": "v42 starts but fails readiness; v41 keeps serving." },
    { "active": ["g", "a"], "edges": [["g", "a"]], "status": { "g": "revert" }, "caption": "The developer reverts the tag commit." },
    { "active": ["a", "v1"], "edges": [["a", "v1"]], "status": { "v1": "3 ready" }, "muted": ["v2"], "caption": "The controller removes v42. No capacity was lost." }
  ]
}
```

???
Production runs version forty-one. Version forty-two starts one pod, which fails its readiness probe. Because maxUnavailable is zero, no old pod was removed and no user hit the broken version. The developer reverts the commit and the controller converges back.

---

<!-- layout: bullets -->
# Failure modes
- **Wrong requests**: wasted nodes or noisy neighbours; report weekly
- **Upgrades**: a few minor versions a year; non-prod first
- **PDB traps**: one replica with zero disruptions blocks drains
- **Controller down**: workloads run, deploys stop; break-glass path
- **Zone loss**: 6 of 9 nodes remain; autoscaler adds more

???
None of these is exotic. Upgrades are the steady cost of Kubernetes, so budget a day per cluster per upgrade. The chart prevents the disruption budget trap by enforcing two replicas in production.

---

<!-- layout: statement -->
# Do you need Kubernetes at all?
For fifteen stateless HTTP services, a managed container service may be cheaper to run.

???
Say this in an interview. Kubernetes earns its cost when you need extensibility, many workload types or portability. Showing that you weighed the simpler option proves you are choosing, not defaulting.

---

<!-- layout: quiz -->
# Why does the Deployment omit the replicas field?
- Kubernetes forbids replicas when probes are set
- So the HPA owns the count and GitOps sync does not reset it (correct)
- To force exactly one pod per zone
- Because the PDB sets the replica count

???
If both the Deployment manifest and the autoscaler set replicas, every sync from Git resets the count the autoscaler chose. Leaving it out lets the autoscaler own it. A disruption budget never sets replicas; it only limits voluntary evictions.

---

<!-- layout: recap -->
# Recap
- A tiny app contract hides Kubernetes detail
- One chart renders safe defaults for every service
- Quota, RBAC, network policy and pod security per namespace
- GitOps: deploy and roll back by commit
- Shared Gateway with a clean ownership split

???
The platform succeeds when developers ship often without learning every Kubernetes object. Guard rails make the safe path the easy path. In an interview, design for the platform's users and for the one person who runs it.
