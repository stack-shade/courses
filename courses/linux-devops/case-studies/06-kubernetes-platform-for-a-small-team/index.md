---
title: "Design a Kubernetes platform for a small team"
slug: "06-kubernetes-platform-for-a-small-team"
number: 6
level: "advanced"
summary: "Give ten developers self-service deploys on a managed Kubernetes cluster through a small app contract, GitOps and guard rails, without making everyone a Kubernetes expert."
afterLesson: "27-kubernetes-in-practice"
estimatedMinutes: 45
status: "review"
sources:
  - title: "Kubernetes documentation: Multi-tenancy"
    url: "https://kubernetes.io/docs/concepts/security/multi-tenancy/"
  - title: "Kubernetes documentation: Pod Security Standards"
    url: "https://kubernetes.io/docs/concepts/security/pod-security-standards/"
  - title: "Kubernetes documentation: Resource Quotas"
    url: "https://kubernetes.io/docs/concepts/policy/resource-quotas/"
  - title: "Kubernetes documentation: Network Policies"
    url: "https://kubernetes.io/docs/concepts/services-networking/network-policies/"
  - title: "Gateway API documentation"
    url: "https://gateway-api.sigs.k8s.io/"
  - title: "OpenGitOps principles"
    url: "https://opengitops.dev/"
---

## The problem

A company has 10 developers in three small product teams. They run 15 services: a few HTTP APIs, two background workers, a scheduled report job and a web front end. Today each service runs on its own virtual machine, deployed by a shell script that one person wrote. Deploys take 30 minutes and happen once a week, because they are scary.

The company has decided to move to Kubernetes. The risk is obvious to anyone who has seen it go wrong: every developer now has to learn Deployments, Services, probes, resource requests, RBAC, network policies and certificate renewal. Within six months, each service has a different, half-correct set of manifests, and the one person who understands the cluster is on call every night.

There is no budget for a platform team. There is one senior engineer who can spend about half of their time on the platform. The design must let developers **deploy themselves** many times a day, through a contract small enough to learn in an afternoon, while the platform enforces safety by default.

This builds on [Kubernetes fundamentals](../../lessons/26-kubernetes-fundamentals/index.md) and [Kubernetes in practice](../../lessons/27-kubernetes-in-practice/index.md). It uses real Kubernetes APIs and mentions specific tools only as examples of a category.

## Requirements

### Functional requirements

- A developer can create a new service from a template and have it running in development within one hour.
- A developer can deploy a new version by merging a pull request. No `kubectl apply` from laptops.
- Each service gets HTTPS on a hostname, health checks, autoscaling, logs and basic metrics without writing that configuration.
- Secrets come from a central secrets store, not from Git.
- A bad release rolls back in under 5 minutes.
- Developers can see their pods, logs and events in every environment, and can debug in development.

### Non-functional requirements

- **Safe defaults:** containers run as non-root, with resource requests, probes and a disruption budget, unless an exception is reviewed.
- **Isolation:** one team's runaway service cannot starve or reach another team's pods without permission.
- **Low operating cost:** the platform takes no more than half of one engineer's time to run.
- **Reproducibility:** the whole cluster's configuration can be rebuilt from Git.
- **Availability:** production survives the loss of one availability zone and routine node upgrades.

### Clarifying questions worth asking

- Is the team allowed a managed Kubernetes service, or must it run its own control plane? (Managed, here.)
- Are there compliance needs, such as audit logs of every production change?
- Do any services keep state on disk, or do they all use managed databases? (Managed databases, here. State stays outside the cluster.)
- How many environments? (Development, staging and production.)

## Estimates

All figures are illustrative. Prices are hypothetical.

**Workloads.** 15 services. In production each runs 3 replicas on average, spread over 3 zones, so about 45 application pods. Autoscaling may double the busiest five at peak, adding about 15 pods. Platform components (gateway controller, GitOps controller, certificate manager, secrets sync, metrics and log agents) add about 25 pods, many of them one per node.

**CPU and memory.** The average service requests 250 millicores (0.25 of a core) and 256 MiB per pod. Peak application requests: 60 pods × 0.25 = 15 cores and 60 × 256 MiB = 15 GiB. Platform pods request about 4 cores and 8 GiB together. Total peak requests: about 19 cores and 23 GiB.

**Nodes.** A node with 4 vCPU and 16 GiB has about 3.5 cores and 13 GiB allocatable after system reservations (the exact amount depends on the provider). For 19 cores that is 19 / 3.5 ≈ 5.4 nodes. Add one node of headroom so that draining a node during an upgrade does not leave pods pending: 7 nodes. Round to 9 so each of 3 zones has 3 nodes and the loss of a zone still leaves 6 nodes, enough for the off-peak load of about 14 cores.

**Environments.** Production gets its own cluster. Development and staging share a second, smaller cluster, separated by namespace, with 1 replica per service and smaller requests: about 4 nodes.

**Deploy rate.** 10 developers × 2 merges per working day = 20 deploys per day to development, about 10 per day to staging and production each.

**Cost (hypothetical).** If a 4 vCPU / 16 GiB node costs 120 per month and a managed control plane 75 per month, production costs 9 × 120 + 75 = 1,155 per month, and the non-production cluster 4 × 120 + 75 = 555. Load balancers, storage and data transfer come on top. The platform engineer's half-time costs far more than the nodes, which is why the design optimises for low operating effort.

| Quantity | Non-production cluster | Production cluster |
|---|---|---|
| Namespaces | 2 per team (dev, staging) | 1 per team |
| Application pods | ~30 | ~45 to 60 |
| Nodes (4 vCPU / 16 GiB) | 4 | 9 across 3 zones |
| Monthly cost (hypothetical) | ~555 | ~1,155 |
| Who can change resources | Developers in dev, pipeline in staging | GitOps controller only |

## API

The platform has three interfaces. The first is the one developers touch every day. The other two are for the platform engineer.

### The app contract

Developers describe a service in a short values file in their service repository. The platform turns it into a dozen Kubernetes objects. This file is the product's API, and it must stay small. Every field added is a field everyone must understand.

```yaml
# deploy/app.yaml: the whole platform contract for one service
name: checkout
team: payments
image: registry.example.com/payments/checkout
port: 8080
replicas:
  min: 3
  max: 10
resources:
  cpu: 250m
  memory: 256Mi
health:
  ready: /healthz/ready
  live: /healthz/live
route:
  host: checkout.example.com
secrets:
  - checkout-db
```

The contract hides decisions developers should not have to make: security context, spread across zones, disruption budget, network policy and autoscaling target. A developer who needs something outside the contract asks for it in a pull request to the platform chart, which keeps exceptions visible.

### The deploy interface

A deploy is a commit. The service's CI pipeline builds and pushes an image with an immutable tag (the commit SHA), then opens or merges a commit in the deployment repository that changes one line: the image tag for that service and environment. A GitOps controller, such as Argo CD or Flux, watches the deployment repository and makes the cluster match it.

Rollback is also a commit: `git revert` of the tag change. The controller converges back to the previous version.

### The read interface

Developers get read access with `kubectl` and a web console, scoped by namespace:

| Action | Development | Staging | Production |
|---|---|---|---|
| `kubectl get`, `describe`, `logs` | Yes | Yes | Yes |
| `kubectl exec`, `port-forward` | Yes | Yes | No (break-glass only) |
| Create or change objects | Yes | No, GitOps only | No, GitOps only |
| Read Secret objects | Yes | No | No |

The built-in `edit` ClusterRole covers the development column. The built-in `view` ClusterRole covers the read-only columns, and it deliberately excludes Secrets.

## Data model

The source of truth is Git. The cluster's own database, etcd, holds the live state, but it is treated as a cache that can be rebuilt.

| Data | Where it lives | Written by | Notes |
|---|---|---|---|
| App contract (`app.yaml`) | Service repository | Developers | Reviewed with the code |
| Platform chart | Platform repository, versioned | Platform engineer | Renders the contract into manifests |
| Desired state per environment | Deployment repository | CI (image tags), developers (contract) | One folder per app per environment |
| Cluster baseline | Platform repository | Platform engineer | Namespaces, quotas, RBAC, gateway, controllers |
| Live objects | etcd, inside the managed control plane | GitOps controller | Rebuildable from Git |
| Images | Container registry | CI | Immutable tags, scanned on push |
| Secret values | External secrets store | Security owner, services | Synced into namespaces by a controller |
| Logs and metrics | Observability backend | Agents on each node | Not stored in the cluster |

The deployment repository has a predictable shape:

```text
deploy/
  apps/
    checkout/
      dev/values.yaml        # image tag + env overrides
      staging/values.yaml
      prod/values.yaml
  platform/
    namespaces/  quotas/  rbac/  gateway/  controllers/
```

Each team gets a namespace per environment, with a fixed baseline. The namespace is the unit of tenancy: quota, RBAC, network policy and pod security all attach to it.

```mermaid
flowchart TD
  C["Production cluster"] --> NS1["team-payments-prod"]
  C --> NS2["team-catalog-prod"]
  C --> NS3["team-growth-prod"]
  C --> GW["gateway-system"]
  NS1 --> Q["ResourceQuota and LimitRange"]
  NS1 --> R["RoleBinding: view"]
  NS1 --> NP["NetworkPolicy: default deny"]
  NS1 --> PS["Pod Security: restricted"]
```

Notice that every team namespace carries the same four guard rails, applied by the platform repository, not by the teams. A team cannot remove its own quota.

## High-level design

```mermaid
flowchart LR
  DEV["Developer"] --> SR["Service repo"]
  SR --> CI["CI: test, build, scan"]
  CI --> REG[("Registry")]
  CI --> DR["Deployment repo"]
  DR --> GO["GitOps controller"]
  GO --> K["Cluster API"]
  K --> P["Pods"]
  U["Users"] --> GW["Gateway"]
  GW --> P
  SS["Secrets store"] --> K
```

Read it left to right. Developers only touch the service repository. CI is the only writer to the registry and to image tags in the deployment repository. The GitOps controller is the only writer to the production cluster. Users reach pods through a shared Gateway that terminates TLS.

The deploy, step by step:

```mermaid
sequenceDiagram
  participant D as Developer
  participant CI as CI pipeline
  participant R as Registry
  participant G as Deployment repo
  participant A as GitOps controller
  participant K as Cluster
  D->>CI: Merge PR to main
  CI->>CI: Test, build, scan
  CI->>R: Push image tag a1b2c3d
  CI->>G: Commit new tag for dev
  A->>G: Poll or webhook, see change
  A->>K: Apply rendered manifests
  K-->>A: Rollout healthy
  A-->>D: Status in chat and UI
```

Promotion to staging and production uses the same mechanism: a commit that copies the tag into the next environment's values file. Production commits require a review from someone other than the author. The controller reports health back, so a failed rollout is visible where developers already look.

## Deep dives

### The golden path: one chart, safe by default

The platform chart is a Helm chart (Kustomize bases work too) that renders the app contract into these objects: a Deployment, a Service, an HTTPRoute, a HorizontalPodAutoscaler, a PodDisruptionBudget, a ServiceAccount and a NetworkPolicy allow rule. Here is the Deployment it produces for `checkout`, trimmed to the parts that matter:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: checkout
  labels:
    app.kubernetes.io/name: checkout
spec:
  selector:
    matchLabels:
      app.kubernetes.io/name: checkout
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 0
      maxSurge: 1
  template:
    metadata:
      labels:
        app.kubernetes.io/name: checkout
    spec:
      serviceAccountName: checkout
      securityContext:
        runAsNonRoot: true
        seccompProfile:
          type: RuntimeDefault
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector:
            matchLabels:
              app.kubernetes.io/name: checkout
      containers:
        - name: app
          image: registry.example.com/payments/checkout:a1b2c3d
          ports:
            - name: http
              containerPort: 8080
          resources:
            requests:
              cpu: 250m
              memory: 256Mi
            limits:
              memory: 256Mi
          readinessProbe:
            httpGet:
              path: /healthz/ready
              port: http
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /healthz/live
              port: http
            periodSeconds: 10
            failureThreshold: 3
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop: ["ALL"]
```

The Deployment has no `replicas` field on purpose. The HorizontalPodAutoscaler owns the replica count. If both set it, every GitOps sync would reset the count that the autoscaler chose.

Each choice in the template removes a decision from developers:

- **Memory limit equals request.** A pod that leaks memory is killed and restarted rather than pushing the node into memory pressure. CPU has a request but no limit, so idle CPU on the node is not wasted. This is a common default, not a law; latency-sensitive services sometimes want a CPU limit for predictability.
- **`maxUnavailable: 0`** means a rollout adds a new pod and waits for it to pass readiness before removing an old one. Capacity never drops during a deploy.
- **Topology spread** puts replicas in different zones when it can. `ScheduleAnyway` prefers spreading but does not block scheduling when a zone is full.
- **The security context** meets the Kubernetes "restricted" Pod Security Standard, so the namespace can enforce that standard without exceptions.

The chart also renders an autoscaler and a disruption budget:

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: checkout
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: checkout
  minReplicas: 3
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: checkout
spec:
  maxUnavailable: 1
  selector:
    matchLabels:
      app.kubernetes.io/name: checkout
```

CPU utilisation here is measured against the **request**, which is one more reason every pod must have a request. The disruption budget lets a node drain evict only one `checkout` pod at a time, so routine node upgrades never take the service below two replicas.

### Guard rails: quota, RBAC, pod security and network policy

A shared cluster needs four guard rails per namespace. Together they turn "please be careful" into rules the API server enforces.

**Pod security.** Namespace labels switch on the built-in Pod Security Admission controller. A pod that runs as root or asks for privileges is rejected at creation.

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: team-payments-prod
  labels:
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/enforce-version: latest
    platform.example.com/expose: "true"
```

**Quota and defaults.** A ResourceQuota caps what a namespace can request in total. A LimitRange fills in defaults for any container that forgets them, which matters because a quota on `requests.cpu` rejects pods without a CPU request.

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: compute
  namespace: team-payments-prod
spec:
  hard:
    requests.cpu: "8"
    requests.memory: 16Gi
    limits.memory: 16Gi
    pods: "60"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: defaults
  namespace: team-payments-prod
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 100m
        memory: 128Mi
      default:
        memory: 128Mi
```

Quota failures are easy to miss, because they surface on the ReplicaSet, not on the `kubectl apply` that created the Deployment:

```anim
{
  "type": "terminal",
  "title": "A rollout stalls on namespace quota",
  "frames": [
    { "lines": ["$ kubectl -n team-payments-dev get deploy checkout", "NAME       READY   UP-TO-DATE   AVAILABLE   AGE", "checkout   2/3     1            2           4d"], "caption": "The rollout is stuck: only 2 of 3 pods are ready." },
    { "lines": ["$ kubectl -n team-payments-dev get events --field-selector reason=FailedCreate", "LAST SEEN   TYPE      REASON         OBJECT", "12s         Warning   FailedCreate   replicaset/checkout-6d8f9c7b5"], "caption": "Simplified output: the ReplicaSet failed to create a pod." },
    { "lines": ["$ kubectl -n team-payments-dev get events --field-selector reason=FailedCreate", "LAST SEEN   TYPE      REASON         OBJECT", "12s         Warning   FailedCreate   replicaset/checkout-6d8f9c7b5", "  Error creating: pods \"checkout-6d8f9c7b5-x2k4p\" is forbidden:", "  exceeded quota: compute, requested: requests.cpu=2,", "  used: requests.cpu=7, limited: requests.cpu=8"], "caption": "The new pod asks for 2 cores, but only 1 core of quota is left." }
  ]
}
```

Notice that the error is on the ReplicaSet's events, not the Deployment's. The platform should surface FailedCreate events in the GitOps controller's health status or as an alert, so developers do not have to know where to look.

**RBAC.** Developers belong to a group in the company identity provider. A RoleBinding gives that group the built-in `edit` role in development namespaces and `view` in staging and production.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: team-payments-view
  namespace: team-payments-prod
subjects:
  - kind: Group
    name: team-payments
    apiGroup: rbac.authorization.k8s.io
roleRef:
  kind: ClusterRole
  name: view
  apiGroup: rbac.authorization.k8s.io
```

**Network policy.** By default, any pod can reach any other pod in the cluster. A default-deny ingress policy in each namespace, plus an allow rule for the gateway namespace and for same-namespace traffic, limits what a compromised pod can reach. Network policies only take effect if the cluster's network plugin enforces them, so check that first.

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-ingress
  namespace: team-payments-prod
spec:
  podSelector: {}
  policyTypes: ["Ingress"]
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-gateway-and-same-namespace
  namespace: team-payments-prod
spec:
  podSelector: {}
  policyTypes: ["Ingress"]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: gateway-system
        - podSelector: {}
```

The two entries under `from` are separate list items, so they are ORed: traffic from the gateway namespace, or from any pod in this namespace.

### Traffic and TLS through a shared Gateway

All HTTP traffic enters through one Gateway, owned by the platform. Teams attach routes to it from their own namespaces. This uses the Gateway API, which splits responsibility cleanly: the platform owns the Gateway (listeners, certificates, which namespaces may attach) and teams own HTTPRoutes. The Kubernetes project announced in November 2025 that the community Ingress NGINX controller would be retired, with maintenance ending in March 2026, which is one more reason to start a new platform on the Gateway API.

```mermaid
flowchart LR
  U["Users"] --> LB["Cloud load balancer"]
  LB --> GW["Gateway: platform owns"]
  GW --> R1["HTTPRoute: payments"]
  GW --> R2["HTTPRoute: catalog"]
  R1 --> S1["Service checkout"]
  R2 --> S2["Service search"]
  S1 --> P1["checkout pods"]
  S2 --> P2["search pods"]
```

Notice where ownership changes. Everything up to the Gateway belongs to the platform. From the HTTPRoute onwards, each team owns its own objects in its own namespace, and the Gateway decides which namespaces may attach routes at all.

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: Gateway
metadata:
  name: public
  namespace: gateway-system
spec:
  gatewayClassName: example-gateway-class
  listeners:
    - name: https
      protocol: HTTPS
      port: 443
      hostname: "*.example.com"
      tls:
        mode: Terminate
        certificateRefs:
          - name: wildcard-example-com
      allowedRoutes:
        namespaces:
          from: Selector
          selector:
            matchLabels:
              platform.example.com/expose: "true"
---
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: checkout
  namespace: team-payments-prod
spec:
  parentRefs:
    - name: public
      namespace: gateway-system
  hostnames: ["checkout.example.com"]
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /
      backendRefs:
        - name: checkout
          port: 80
```

The `gatewayClassName` names whichever implementation the cluster runs; each provides its own class. A certificate controller such as cert-manager keeps the wildcard certificate renewed, so no developer ever handles a certificate.

### GitOps: rollout, rollback and self-healing

The GitOps controller holds one Application per service per environment. Here is the production entry for `checkout`, using Argo CD's resource as an example:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: checkout-prod
  namespace: argocd
spec:
  project: payments
  source:
    repoURL: https://git.example.com/platform/deploy.git
    targetRevision: main
    path: apps/checkout/prod
  destination:
    server: https://kubernetes.default.svc
    namespace: team-payments-prod
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

`selfHeal` means a manual change in the cluster is reverted to what Git says. `prune` deletes objects that were removed from Git. Together they make Git the only way to change production. A real `path` holding a Helm chart with values also needs the chart and values wired in, which the platform's template handles.

```anim
{
  "type": "graph",
  "title": "A bad release and a Git revert",
  "nodes": [
    { "id": "g", "label": "Deploy repo", "col": 0, "row": 1 },
    { "id": "a", "label": "GitOps ctrl", "col": 2, "row": 1 },
    { "id": "v1", "label": "Pods v41", "col": 4, "row": 0 },
    { "id": "v2", "label": "Pods v42", "col": 4, "row": 2 }
  ],
  "edges": [
    { "from": "g", "to": "a", "label": "watch" },
    { "from": "a", "to": "v1" },
    { "from": "a", "to": "v2" }
  ],
  "frames": [
    { "active": ["v1"], "status": { "v1": "3 ready" }, "caption": "Production runs v41 with 3 ready pods." },
    { "active": ["g", "a"], "edges": [["g", "a"]], "status": { "g": "tag v42" }, "caption": "CI commits tag v42. The controller sees the change." },
    { "active": ["a", "v2"], "edges": [["a", "v2"]], "status": { "v2": "0/1 ready", "v1": "3 ready" }, "caption": "One v42 pod starts but fails readiness. v41 keeps serving." },
    { "active": ["g", "a"], "edges": [["g", "a"]], "status": { "g": "revert" }, "caption": "The developer reverts the commit in Git." },
    { "active": ["a", "v1"], "edges": [["a", "v1"]], "status": { "v1": "3 ready" }, "muted": ["v2"], "caption": "The controller removes v42. Production never lost capacity." }
  ]
}
```

Notice how `maxUnavailable: 0` and the readiness probe protect users. The broken version never received traffic, because it never became ready, and the old pods were never removed. The revert is a normal commit, so the history shows exactly what happened and who did it.

## Bottlenecks and failure modes

- **Missing or wrong requests.** Requests far above real use waste nodes. Requests far below cause noisy neighbours and evictions. Show each team a weekly report of request versus actual use and adjust the defaults.
- **Cluster upgrades.** Managed Kubernetes still needs a minor version upgrade a few times a year, and old versions leave support. Upgrade non-production first, check for removed APIs, and rely on disruption budgets during node replacement. Budget a day per upgrade per cluster.
- **A PDB that blocks drains.** A service with 1 replica and `maxUnavailable: 0` makes node drains hang forever. The chart enforces at least 2 replicas in production and never renders `maxUnavailable: 0` on a disruption budget.
- **GitOps controller down.** Running workloads keep running; only new deploys stop. Keep a documented break-glass path to apply manifests from the deployment repository by hand, with an alert on its use.
- **Single shared Gateway.** A bad Gateway change affects every service. Change the Gateway only through the platform repository, with a staging cluster test, and run at least 2 gateway replicas across zones.
- **Secret sync lag.** A rotated secret takes up to the sync interval to reach pods, and pods may need a restart to read it. Document the interval and add a rollout restart to the rotation runbook.
- **Zone loss.** With 9 nodes in 3 zones, losing a zone removes 3 nodes and about one third of capacity. The remaining 6 nodes carry off-peak load. At peak, the autoscaler requests new nodes in the healthy zones, which takes minutes. Topology spread means each service still has pods in the surviving zones.

## Trade-offs and alternatives

| Decision | Gains | Costs | Choose when |
|---|---|---|---|
| Managed Kubernetes | No control plane to run | Provider version schedule, some lock-in | Almost always for a small team |
| Separate prod cluster | Strong blast-radius boundary | Two clusters to upgrade | Any real production workload |
| Namespaces for dev and staging | Cheap, fast to create | Weaker isolation than clusters | Non-production, trusted teams |
| Shared chart with small contract | Consistency, safe defaults | Less flexibility; chart owner is a bottleneck | Many similar HTTP services |
| GitOps pull model | Git is the audit log; self-healing | One more controller to run | You want rebuildable clusters |
| CI push with `kubectl apply` | Simplest to start | Cluster credentials in CI; no drift repair | Very small, short-lived setups |

Alternatives worth naming:

- **A platform-as-a-service or serverless containers.** For 15 stateless HTTP services, a managed container service that takes an image and a port may be cheaper to run than any cluster. Kubernetes wins when you need its extensibility, many workload types, or portability across providers. Say this in an interview: it shows you are choosing, not defaulting.
- **One cluster per team.** Stronger isolation, but three times the upgrade work for one half-time engineer. Not justified at this size.
- **Kustomize instead of Helm.** Kustomize patches plain YAML and avoids templating logic. Helm handles conditional features and packaging better. Either works for a golden path; pick the one the platform engineer will maintain.

## Evolution

**At 10×** (100 developers, 150 services):

- A small platform team forms. The app contract grows a few fields, such as background workers and scheduled jobs, but stays versioned.
- Policy moves from chart defaults to admission policies in the cluster, using the built-in ValidatingAdmissionPolicy or a policy engine, so that rules apply even to manifests that bypass the chart.
- A developer portal shows each service's owner, deploy history, dashboards and runbooks in one place.
- Cost reports per namespace drive request tuning, and node pools split by workload type (general, memory-heavy, batch on cheaper interruptible nodes).

**At 100×** (1,000 developers, thousands of services):

- Many clusters per region, created from code, with a fleet-level GitOps setup that targets clusters by label.
- Tenancy moves from "namespace per team" towards "cluster per business unit" for blast radius and upgrade independence.
- The platform becomes an internal product with its own roadmap, service level objectives and on-call rotation.

## Interview walkthrough

This is a DevOps or platform design interview. The interviewer is checking whether you design for the users of the platform (developers) and for the person who runs it, not just for the cluster.

| Minutes | Phase | What to say and draw |
|---|---|---|
| 0–5 | Clarify | Team size, number and type of services, managed or self-run, environments, compliance, stateful workloads |
| 5–10 | Estimate | 15 services, ~60 pods at peak, ~19 cores of requests, 9 nodes over 3 zones; hypothetical cost; the engineer's time is the scarce resource |
| 10–15 | Interfaces | The app contract, deploy-by-commit, read access table by environment |
| 15–20 | Data | Git as source of truth; deployment repo layout; etcd as rebuildable cache; secrets in an external store |
| 20–27 | High level | CI, registry, deployment repo, GitOps controller, Gateway; the deploy sequence diagram |
| 27–40 | Deep dives | Golden path chart and its defaults; four guard rails per namespace; Gateway ownership split; rollback by revert |
| 40–45 | Wrap-up | Upgrades, PDB traps, controller outage, zone loss; when not to use Kubernetes; 10× and 100× |

Likely follow-ups:

- **"A team needs a service the contract does not support, such as a WebSocket server with long connections."** Add the feature to the chart behind a reviewed field, such as a longer termination grace period and a route timeout. Do not let the team fork the chart; forks are how consistency dies.
- **"How do you stop someone deploying an image that was never scanned?"** Only CI can push to the registry, the registry scans on push, and an admission policy only allows images from the company registry. Signing images and verifying signatures at admission is the stronger next step.
- **"Why not let developers `kubectl apply` in production during incidents?"** Changes outside Git are reverted by self-healing and leave no review trail. Provide a break-glass role that is time-limited and alerting, and make the fix permanent through Git afterwards.

## Further reading

- [Kubernetes: Multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/): the official overview of namespace-based and cluster-based tenancy and their trade-offs.
- [Kubernetes: Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/): what the privileged, baseline and restricted levels require.
- [Kubernetes: Resource Quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/): how quotas and LimitRange defaults interact.
- [Kubernetes: Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/): selectors, default-deny patterns and the need for an enforcing network plugin.
- [Gateway API](https://gateway-api.sigs.k8s.io/): the role-oriented routing API and its Gateway and HTTPRoute resources.
- [OpenGitOps principles](https://opengitops.dev/): the four principles behind pull-based, declarative delivery.
