---
title: "Kubernetes in practice"
slug: "27-kubernetes-in-practice"
number: 27
module: "production"
summary: "Turn a Deployment that merely runs into one that survives production: config and secrets, three kinds of probe, resource requests and limits, autoscaling and HTTP routing from outside."
objectives:
  - "Inject configuration with ConfigMaps and Secrets, and explain why base64 is not encryption"
  - "Configure liveness, readiness and startup probes, and resource requests and limits"
  - "Scale workloads automatically with a HorizontalPodAutoscaler"
  - "Expose services through Ingress, and know the Gateway API that succeeds it"
prerequisites: ["26-kubernetes-fundamentals", "25-configuration-and-secrets"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Kubernetes docs: Configure Liveness, Readiness and Startup Probes"
    url: "https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/"
  - title: "Kubernetes docs: Resource Management for Pods and Containers"
    url: "https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/"
  - title: "Kubernetes docs: Secrets"
    url: "https://kubernetes.io/docs/concepts/configuration/secret/"
  - title: "Kubernetes docs: Horizontal Pod Autoscaling"
    url: "https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/"
  - title: "Kubernetes docs: Ingress"
    url: "https://kubernetes.io/docs/concepts/services-networking/ingress/"
  - title: "Gateway API (Kubernetes SIG Network)"
    url: "https://gateway-api.sigs.k8s.io/"
---

## Why this matters

The web app from lesson 26 now runs as 6 replicas on a cluster. It works in the demo. Then real traffic arrives, and four things go wrong in the first week.

- **Monday.** A rollout sends traffic to new pods 2 seconds after they start, but the app takes 15 seconds to warm its cache and connect to the database. For about 15 seconds per pod, 1 request in 6 gets a 502. Across 6 pods that is a minute and a half of errors on every deploy.
- **Tuesday.** A memory leak grows one pod to 7 GiB. The node runs out of memory, and the Linux OOM killer (lesson 9) kills a database client pod that belonged to another team.
- **Wednesday.** A marketing email triples traffic at 10:00. CPU on all 6 pods hits 100%, p99 latency climbs from 120 ms to 4 s, and someone scales by hand at 10:25.
- **Thursday.** A developer pastes the database password into a Deployment file and pushes it to Git, because "it is only base64".

Each failure has a specific Kubernetes feature as its fix: readiness probes for Monday, requests and limits for Tuesday, the HorizontalPodAutoscaler for Wednesday, and Secrets handled properly for Thursday. This lesson covers each, plus how traffic from the internet reaches your Services.

## Mental model

Think of a pod spec as a job description for a worker. Lesson 26 said only "run this image, 6 copies". A production job description also says:

- **What to read on arrival**: configuration and credentials (ConfigMaps and Secrets).
- **How to tell they are ready and still alive**: probes.
- **How much desk space they need, and the most they may take**: requests and limits.
- **When to hire more**: an autoscaler.
- **How customers find them**: Ingress or a Gateway in front of the Service.

```mermaid
flowchart LR
    U[Internet] --> I["Ingress or Gateway"]
    I --> S[Service]
    S --> P["Pods (probes, requests, limits)"]
    CM[ConfigMap] --> P
    SE[Secret] --> P
    H[HorizontalPodAutoscaler] -->|"sets replicas"| D[Deployment]
    D --> P
```

Notice that every addition is still a separate object reconciled by a controller. The autoscaler does not start pods; it only edits the Deployment's `replicas` field, and the Deployment controller does the rest.

## Configuration and Secrets

Lesson 25 said to keep config out of the image. Kubernetes gives you two objects for that.

### ConfigMaps

A **ConfigMap** holds non-secret key-value data or whole config files. A pod can read it as environment variables or as files in a mounted volume.

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: web-config
data:
  LOG_LEVEL: "info"
  FEATURE_NEW_CHECKOUT: "false"
  app.toml: |
    [cache]
    ttl_seconds = 60
```

The two ways to consume it behave differently when the ConfigMap changes:

- **Environment variables** are read once, when the container starts. A change has no effect until the pod restarts.
- **Mounted files** are updated in place by the kubelet after a short delay (typically under a minute), except when mounted with `subPath`. Your app must notice and reload.

Many teams avoid both surprises by including a hash of the config in the pod template, so any config change triggers a normal rolling update.

### Secrets, and why base64 is not encryption

A **Secret** looks like a ConfigMap but is meant for passwords, tokens and keys. In the YAML, values under `data` are base64-encoded:

```bash
echo 'cGFzc3dvcmQxMjM=' | base64 -d     # prints: password123
```

Base64 is an **encoding**, not encryption. It exists so binary data survives YAML. Anyone who can read the manifest can decode it in one command, with no key. A Secret in Git is a leaked secret.

So what does a Secret actually give you over a ConfigMap?

- It is a separate kind, so you can grant permission to read ConfigMaps without granting permission to read Secrets (RBAC).
- The kubelet keeps Secret volumes in memory (tmpfs) on the node, not on disk, and only on nodes that run a pod that needs them.
- The API server can encrypt Secrets at rest in etcd, but **only if a cluster admin configures encryption at rest**. By default they are stored unencrypted. Managed offerings often enable or offer this; check yours.

> [!WARNING]
> Anyone who can create a pod in a namespace can mount any Secret in that namespace and read it. Treat "can create pods" as "can read secrets" when you design permissions.

Good practice, building on lesson 25:

1. Never commit Secret manifests with real values. Create them from a secret store at deploy time, or use an operator that syncs from an external store, or commit only values encrypted with a key the cluster holds.
2. Turn on encryption at rest for etcd.
3. Restrict `get`, `list` and `watch` on Secrets with RBAC. Note that `list` returns the values too.
4. Prefer mounting secrets as files over environment variables. Environment variables leak into crash dumps, child processes and debug output more easily.

## Probes: is it alive, is it ready?

The kubelet can run three kinds of health check, called **probes**, against each container. Each probe is an HTTP GET, a TCP connect, a gRPC health check or a command run inside the container. They answer different questions and trigger different actions.

| Probe | Question | On failure | Typical check |
|---|---|---|---|
| Startup | Has the app finished starting? | Keeps waiting until `failureThreshold`, then restarts the container | Same endpoint as liveness, with a long allowance |
| Readiness | Should this pod receive traffic right now? | Removes the pod from Service endpoints; no restart | Can I serve requests: warmed up, not overloaded |
| Liveness | Is the process stuck beyond repair? | Kills and restarts the container | Is the process responsive at all |

While a startup probe is defined and has not yet succeeded, the liveness and readiness probes do not run. That lets a slow-starting app have a long start allowance without a slow liveness probe for the rest of its life.

The defaults for each probe are: check every 10 seconds (`periodSeconds`), time out after 1 second, and act after 3 failures in a row (`failureThreshold`). So by default a hung container is restarted roughly 30 seconds after it stops answering.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 6
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: web
          image: registry.example.com/shop/web:1.42.0
          ports:
            - containerPort: 8080
          envFrom:
            - configMapRef:
                name: web-config
          volumeMounts:
            - name: db-credentials
              mountPath: /etc/web/secrets
              readOnly: true
          resources:
            requests:
              cpu: 500m
              memory: 512Mi
            limits:
              memory: 768Mi
          startupProbe:
            httpGet:
              path: /healthz
              port: 8080
            periodSeconds: 5
            failureThreshold: 24
          readinessProbe:
            httpGet:
              path: /ready
              port: 8080
            periodSeconds: 5
            failureThreshold: 2
          livenessProbe:
            httpGet:
              path: /healthz
              port: 8080
            periodSeconds: 10
            failureThreshold: 3
      volumes:
        - name: db-credentials
          secret:
            secretName: web-db
```

Here the startup probe allows up to 24 × 5 s = 120 s to start. After that, readiness is checked every 5 s and liveness every 10 s.

```anim
{
  "type": "graph",
  "title": "What each probe does to one pod",
  "nodes": [
    { "id": "k", "label": "kubelet", "col": 0, "row": 1 },
    { "id": "p", "label": "Pod web-1", "col": 2, "row": 1 },
    { "id": "e", "label": "Service endpoints", "col": 4, "row": 1 },
    { "id": "c", "label": "Clients", "col": 4, "row": 3 }
  ],
  "edges": [
    { "from": "k", "to": "p", "label": "probe" },
    { "from": "p", "to": "e", "label": "ready" },
    { "from": "c", "to": "e", "label": "requests" }
  ],
  "frames": [
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "starting" }, "caption": "The startup probe runs; other probes wait until it passes." },
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "started" }, "caption": "Startup passes after 15 s; readiness and liveness begin." },
    { "active": ["p", "e", "c"], "edges": [["p", "e"], ["c", "e"]], "status": { "p": "ready", "e": "6 pods" }, "caption": "Readiness passes, so the pod joins the endpoints and gets traffic." },
    { "active": ["k", "p", "e"], "edges": [["k", "p"]], "status": { "p": "not ready", "e": "5 pods" }, "muted": ["c"], "caption": "Readiness fails twice under overload; the pod leaves endpoints but keeps running." },
    { "active": ["p", "e", "c"], "edges": [["p", "e"], ["c", "e"]], "status": { "p": "ready", "e": "6 pods" }, "caption": "It recovers and rejoins, with no restart." },
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "restarting", "e": "5 pods" }, "caption": "Later a deadlock fails liveness 3 times; the kubelet restarts the container." }
  ]
}
```

Notice the difference in action. Readiness failure is gentle and reversible: stop sending traffic. Liveness failure is drastic: kill the process.

### Writing good probe endpoints

- **Liveness checks only the process itself.** Never make liveness depend on a database or another service. If the database is down and liveness checks it, every pod fails liveness at once and the kubelet restarts all of them in a loop, which fixes nothing and adds a reconnect storm when the database returns.
- **Readiness may check what the pod needs to serve**, such as a warm cache or local resources. Be careful with shared dependencies there too: if all pods go unready together, the Service has zero endpoints and every request fails anyway.
- **Keep probes cheap.** They run every few seconds on every pod. A probe that runs a database query on 50 pods every 5 s is 10 queries per second of pure overhead.

## Requests, limits and quality of service

Each container can state two numbers per resource.

- A **request** is what the container is guaranteed. The scheduler only places a pod on a node whose unreserved capacity covers the sum of its requests. Requests are a booking, not a measurement.
- A **limit** is the most it may use. The kernel enforces it with cgroups (lesson 16).

CPU and memory behave differently at the limit, because CPU time can be delayed but memory cannot be taken back:

- **CPU over limit:** the container is **throttled**. It gets no more CPU time in that scheduling period (100 ms by default), so it slows down. It is not killed.
- **Memory over limit:** the kernel's OOM killer kills a process in the container, and the container restarts with reason `OOMKilled` (exit code 137, which is 128 + signal 9).

CPU is measured in cores: `500m` means 500 millicores, half a core. Memory uses bytes with binary suffixes: `512Mi` is 512 × 2²⁰ bytes.

From requests and limits, Kubernetes assigns each pod a **quality of service (QoS) class**, which decides who is evicted first when a node runs short of memory:

| QoS class | Rule | Eviction order under node memory pressure |
|---|---|---|
| Guaranteed | Every container has CPU and memory requests equal to limits | Last |
| Burstable | At least one request or limit set, but not Guaranteed | Middle, roughly by how far over request |
| BestEffort | No requests or limits at all | First |

How to choose the numbers:

1. Measure real usage under normal peak load, for example from the metrics in lesson 28.
2. Set the **memory request** near the typical peak, and the **memory limit** at or a little above it. A memory leak then kills one container instead of a node.
3. Set the **CPU request** near the typical usage. CPU limits are debated: they protect neighbours, but throttling adds latency even when the node has idle CPU. Many teams set CPU requests on every container and CPU limits only where noisy neighbours are a real problem.

Tuesday's incident from the opening would have ended differently with a 768 MiB memory limit: the leaking container would be OOM-killed and restarted alone, and the other team's pod would never notice.

## Autoscaling with the HPA

A **HorizontalPodAutoscaler** (HPA) is a controller that changes a Deployment's replica count to keep a metric near a target. For CPU, the metric is utilization **as a percentage of the request**, which is one more reason requests must be set.

The core formula, from the Kubernetes docs:

```text
desiredReplicas = ceil( currentReplicas × currentMetricValue / desiredMetricValue )
```

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: web
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: web
  minReplicas: 6
  maxReplicas: 30
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 60
```

Behaviour worth knowing:

- Resource metrics come from the **metrics server**, an add-on that must be installed. Without it the HPA reports that it cannot fetch metrics and does nothing.
- The HPA re-evaluates every 15 seconds by default, and ignores changes within a 10% tolerance of the target.
- Scale-down is deliberately slow: by default it uses the highest recommendation from the last 5 minutes, so a brief dip does not remove pods you need a minute later.
- You can also scale on custom or external metrics, such as requests per second or queue length, through an adapter that exposes them to the metrics API.
- When the HPA manages `replicas`, remove `replicas` from the Deployment file you apply, or every apply will reset it.

```mermaid
flowchart LR
    M[Metrics server] -->|"pod CPU usage"| H[HPA controller]
    H -->|"compare with 60% of request"| H
    H -->|"set replicas"| D[Deployment]
    D --> RS[ReplicaSet]
    RS --> P[Pods]
    P -.->|"usage"| M
```

Notice that the HPA only scales pods. If the new pods do not fit on any node, they stay `Pending`. A separate **cluster autoscaler** (or a provider's node autoscaler) adds nodes when pods are pending for lack of room, which takes minutes, not seconds.

## Ingress and the Gateway API

A `LoadBalancer` Service per app means one cloud load balancer, and one bill, per app. For HTTP, you usually want one entry point that routes by host name and path.

**Ingress** is the original API for that. An Ingress object lists rules: "requests for `shop.example.com/api` go to Service `api` port 80". An **ingress controller**, a proxy such as one based on Nginx or Envoy that you install separately, watches Ingress objects and configures itself. Without a controller, an Ingress object does nothing.

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: shop
spec:
  ingressClassName: public
  tls:
    - hosts:
        - shop.example.com
      secretName: shop-tls
  rules:
    - host: shop.example.com
      http:
        paths:
          - path: /api
            pathType: Prefix
            backend:
              service:
                name: api
                port:
                  number: 80
          - path: /
            pathType: Prefix
            backend:
              service:
                name: web
                port:
                  number: 80
```

`ingressClassName` names an IngressClass installed in your cluster (here an illustrative one called `public`). TLS is terminated at the controller with the certificate in Secret `shop-tls`, often issued automatically as in lesson 12.

```mermaid
flowchart LR
    U[Browser] -->|"HTTPS shop.example.com"| LB["Cloud load balancer"]
    LB --> IC["Ingress controller pods"]
    IC -->|"/api"| A["Service api"]
    IC -->|"/"| W["Service web"]
    A --> AP[api pods]
    W --> WP[web pods]
```

Notice there is one external load balancer for the whole cluster, and the routing table lives in Kubernetes objects.

Ingress has limits. It only describes basic host and path routing; anything else (header matching, traffic splitting for canaries, timeouts) went into controller-specific annotations that differ between controllers. The Kubernetes project has frozen the Ingress API: it still works, but new features go into its successor.

The successor is the **Gateway API** (`gateway.networking.k8s.io`). It splits the job into roles:

- **GatewayClass**: which kind of proxy implements gateways (set up by the platform provider).
- **Gateway**: one actual entry point with listeners, ports and certificates (owned by the cluster operator).
- **HTTPRoute** and other route types: the routing rules (owned by app teams), with header matching and weighted backends built in.

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: shop-api
spec:
  parentRefs:
    - name: public-gateway
  hostnames:
    - shop.example.com
  rules:
    - matches:
        - path:
            type: PathPrefix
            value: /api
      backendRefs:
        - name: api
          port: 80
```

For a new cluster, check whether your provider or controller supports the Gateway API and prefer it. You will still meet Ingress in most existing clusters.

## Worked example

Back to the 6-replica web app and its bad week. Facts (illustrative): each pod uses about 0.4 cores and 450 MiB at normal peak, warms up in 15 s, and serves about 100 requests per second at 60% of a 500m CPU request. Nodes have 4 cores and 16 GiB.

**Step 1: requests and limits.** Set `cpu: 500m` and `memory: 512Mi` as requests, `memory: 768Mi` as the limit, and no CPU limit. The pod is Burstable. A node fits 8 pods by CPU request (4 cores / 0.5 cores), and the memory requests of those 8 pods, 4 GiB, fit easily. Allow some room for system pods, so plan on 7 per node.

**Step 2: probes.** Startup probe with a 120 s allowance; readiness on `/ready`, which returns 200 only after the cache is warm; liveness on `/healthz`, which checks only that the HTTP loop answers. Monday's deploy errors disappear, because no pod receives traffic until it is warm.

**Step 3: the HPA.** `minReplicas: 6`, `maxReplicas: 30`, target 60% CPU. At 10:00 the email lands and traffic triples from 600 to 1,800 requests per second.

```anim
{
  "type": "bars",
  "title": "Average CPU per pod as the HPA reacts",
  "unit": "% of request",
  "max": 200,
  "frames": [
    { "bars": [{ "label": "6 pods, 09:59", "value": 60 }], "caption": "Before the email: 600 rps on 6 pods at 60% of request." },
    { "bars": [{ "label": "6 pods, 09:59", "value": 60 }, { "label": "6 pods, 10:00", "value": 180 }], "highlight": ["6 pods, 10:00"], "caption": "Traffic triples; pods run at 180% of request, borrowing idle node CPU." },
    { "bars": [{ "label": "6 pods, 09:59", "value": 60 }, { "label": "6 pods, 10:00", "value": 180 }, { "label": "18 pods, 10:01", "value": 60 }], "highlight": ["18 pods, 10:01"], "caption": "The HPA computes ceil(6 × 180 / 60) = 18 replicas; once ready, load is back at 60%." }
  ]
}
```

Notice two things. First, pods could run above 100% of their request only because there was no CPU limit and the nodes had idle cores; with a 500m limit they would have been throttled at 100%. Second, the HPA's answer, 18, needs 18 / 7 ≈ 2.6 nodes of capacity. The 4-node cluster has room for 28 such pods, so the new pods fit. The default scale-up policy allows at most doubling (or adding 4 pods, whichever is more) per 15 seconds, so the HPA goes 6 → 12 → 18 over two cycles. With 15 seconds of warm-up per pod, recovery takes about a minute instead of 25.

**Step 4: the secret.** Remove the password from Git, rotate it (it has leaked), store it in the team's secret store, and create the Secret at deploy time. Mount it as a file at `/etc/web/secrets`. Turn on etcd encryption at rest and limit Secret reads to the deploy service account.

**Step 5: the entry point.** Route `shop.example.com/` to `web` and `/api` to `api` through one Ingress, or one Gateway and two HTTPRoutes on a new cluster.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Memory limit equal to request | Predictable; a leak kills one container | No burst room; OOM kills if sized too low | Almost always for memory |
| No CPU limit, CPU request set | Uses idle CPU, no throttling latency | A busy pod can slow neighbours to their requests | Latency-sensitive services with sane requests |
| CPU limit set | Hard isolation between tenants | Throttling even on idle nodes | Untrusted or noisy batch workloads |
| HPA on CPU | Built in, simple | CPU may not track load for I/O-bound apps | CPU-bound web services |
| HPA on requests per second or queue length | Tracks real demand | Needs a metrics adapter | I/O-bound services, queue workers |
| Ingress | Supported everywhere today | Frozen; features live in annotations | Existing clusters and tools |
| Gateway API | Richer routing, role split, portable | Newer; check controller support | New clusters |

Failure modes:

- **Liveness restart storm.** Liveness checks a shared dependency; the dependency blips; every pod restarts at once. Keep liveness local.
- **CPU throttling.** p99 latency rises while average CPU looks fine, because a pod hits its CPU limit in short bursts. Look for throttling counters in the cgroup statistics, and raise or remove the CPU limit.
- **OOMKilled loop.** The memory limit is below the app's real working set. Restart counts climb and `describe` shows `OOMKilled`. Measure and raise the limit, or fix the leak.
- **HPA flapping or stuck.** Missing requests make CPU utilization undefined; a missing metrics server leaves the HPA blind. `kubectl describe hpa` shows the reason.
- **Scaled pods stuck `Pending`.** The HPA asked for more pods than the nodes can hold. Add a node autoscaler or headroom.

## Common mistakes

- **Treating base64 as protection:** anyone can decode it in one command, so a Secret in Git is leaked. Keep real values out of Git and enable encryption at rest.
- **Liveness probe that checks the database:** a database blip restarts every pod at once. Check only the process in liveness.
- **No readiness probe:** pods get traffic before they can serve, so every rollout causes errors. Add a readiness endpoint that reflects warm-up.
- **No resource requests:** the scheduler packs pods blindly, the pods are BestEffort and evicted first, and the HPA cannot compute CPU utilization. Set requests on every container.
- **Memory limit far below real use:** containers are OOM-killed in a loop. Size from measurements plus a margin.
- **Keeping `replicas` in a Deployment the HPA manages:** every apply resets the count, undoing the autoscaler. Remove the field from the applied file.

## In an interview

Expect "What is the difference between liveness and readiness?", "Requests versus limits?", or "How would you autoscale this service?"

A strong answer covers: readiness controls traffic and liveness controls restarts, with startup protecting slow starts; liveness must not depend on other services; requests drive scheduling and QoS, limits are enforced by cgroups, CPU throttles and memory kills; the HPA formula and that utilization is relative to the request; Ingress needs a controller and the Gateway API is its successor; Secrets are only base64-encoded and need encryption at rest and RBAC.

Likely follow-ups:

- **"Your pods are OOMKilled. What do you do?"** Confirm with `describe` (reason `OOMKilled`, exit code 137), compare usage with the limit, then raise the limit or fix the leak. Do not just remove the limit.
- **"Why is p99 latency high when average CPU is 40%?"** Possibly CPU throttling from a CPU limit during bursts. Check throttling metrics.
- **"Can the HPA scale to zero?"** Not with the default HPA, whose `minReplicas` is at least 1. Event-driven autoscalers built on top of it can.

## Practice

1. A Deployment runs 4 pods with a 250m CPU request each and an HPA targeting 50% CPU. Average usage is 200m per pod. What replica count does the HPA want?

> [!TIP]
> **Answer:** Utilization is 200 / 250 = 80% of request. desired = ceil(4 × 80 / 50) = ceil(6.4) = 7 replicas.

2. A team's pods restart every few hours with exit code 137 and reason `OOMKilled`. Their memory limit is 256Mi and their request is 128Mi. What QoS class are they, and what would you change first?

> [!TIP]
> **Answer:** Burstable, because the request and limit differ. Measure the working set at peak. If it legitimately exceeds 256Mi, raise both request and limit to cover it; if it grows without bound, fix the leak. Setting request equal to limit would also make them Guaranteed if CPU is set the same way.

3. Your readiness probe calls the shared database. The database is down for 2 minutes. What happens to traffic, and is that what you want?

> [!TIP]
> **Answer:** All pods go unready, the Service has zero endpoints, and clients get connection errors instead of a fast, clear error from your app. Usually it is better for readiness to reflect only local state, and for the app to return a 503 with a useful message when the database is down.

## Recap

- ConfigMaps hold config; Secrets hold credentials, but base64 is encoding, not encryption. Enable encryption at rest and restrict reads.
- Startup protects slow starts, readiness controls traffic, liveness restarts stuck processes. Liveness checks only the process.
- Requests drive scheduling and QoS; limits are enforced by cgroups. CPU throttles, memory kills.
- The HPA computes `ceil(current × metric / target)` with CPU relative to the request; it needs the metrics server and node room.
- Ingress routes HTTP by host and path through a controller; the Gateway API is its successor with a role-based design.

## Further reading

- [Kubernetes docs: Configure Liveness, Readiness and Startup Probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/): probe types, fields and defaults.
- [Kubernetes docs: Resource Management for Pods and Containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/): requests, limits and how they map to the kernel.
- [Kubernetes docs: Secrets](https://kubernetes.io/docs/concepts/configuration/secret/): what Secrets protect, and the good-practice list including encryption at rest.
- [Kubernetes docs: Horizontal Pod Autoscaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/): the algorithm, tolerance and scaling behaviour.
- [Kubernetes docs: Ingress](https://kubernetes.io/docs/concepts/services-networking/ingress/): rules, path types, TLS and the note on the frozen API.
- [Gateway API](https://gateway-api.sigs.k8s.io/): the successor to Ingress, its resources and roles.
