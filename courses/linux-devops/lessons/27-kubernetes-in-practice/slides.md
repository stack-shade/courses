---
title: "Kubernetes in practice"
subtitle: "Module 6: Operating in production"
---

<!-- layout: title -->
# Kubernetes in practice
Config, secrets, probes, resources, autoscaling and a way in.

???
Last lesson got an app running on a cluster. This lesson makes it survive production. We will fix four real failure types with four Kubernetes features, then route traffic in from the internet.

---

<!-- layout: bullets -->
# One bad week
- **Monday**: traffic hits pods before they warm up
- **Tuesday**: a leak grows one pod to **7 GiB**
- **Wednesday**: traffic triples; scaled by hand **25 min** later
- **Thursday**: a password pushed to Git as "only base64"

???
Each of these is a common first-week failure. Readiness probes fix Monday, memory limits fix Tuesday, the autoscaler fixes Wednesday, and treating Secrets properly fixes Thursday. Keep these four in mind as we go.

---

<!-- layout: diagram -->
# The production pod spec
```mermaid
flowchart LR
    U[Internet] --> I["Ingress or Gateway"]
    I --> S[Service]
    S --> P[Pods]
    C["ConfigMap and Secret"] --> P
    H[HPA] -->|"replicas"| D[Deployment]
    D --> P
```
Each addition is another object with its own controller.

???
The pods now read config and secrets, carry probes and resource numbers, and sit behind an entry point. The autoscaler only edits the replicas field of the Deployment. The Deployment controller does the rest, exactly as in lesson twenty-six.

---

<!-- layout: compare -->
# ConfigMap versus Secret
## ConfigMap
- Non-secret settings and files
- Env vars read once at start
- Mounted files update in place
## Secret
- Values are **base64**, not encrypted
- Separate RBAC, tmpfs on nodes
- Encrypted in etcd **only if configured**

???
Both inject data without rebuilding the image. A Secret is only base64 encoded, which anyone can decode in one command. Its real protections are separate permissions, in-memory storage on nodes and encryption at rest, which an admin must turn on.

---

<!-- layout: code -->
# Base64 is an encoding
```bash
echo 'cGFzc3dvcmQxMjM=' | base64 -d
# password123

# No key needed. A Secret in Git is a leaked secret.
```

???
This is the whole attack. If a Secret manifest with real values reaches Git, the password is public to everyone who can read the repository. Rotate it, then create Secrets from a secret store at deploy time.

---

<!-- layout: section -->
# Probes
Is it started, is it ready, is it alive?

???
The kubelet runs health checks against every container. There are three kinds, and the difference is in what happens when they fail.

---

<!-- layout: bullets -->
# Three probes, three actions
- **Startup**: wait for slow starts; other probes paused
- **Readiness**: fail means leave the Service; no restart
- **Liveness**: fail means kill and restart the container
- Defaults: every **10 s**, **1 s** timeout, act after **3** fails

???
Startup gives a slow app time without weakening liveness forever. Readiness is gentle and reversible. Liveness is drastic, so it must only check the process itself, never a shared dependency.

---

<!-- layout: anim -->
# One pod through its probes

```anim
{
  "type": "graph",
  "title": "Probe outcomes for one pod",
  "nodes": [
    { "id": "k", "label": "kubelet", "col": 0, "row": 1 },
    { "id": "p", "label": "Pod web-1", "col": 2, "row": 1 },
    { "id": "e", "label": "Endpoints", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "k", "to": "p", "label": "probe" },
    { "from": "p", "to": "e", "label": "ready" }
  ],
  "frames": [
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "starting" }, "caption": "Startup probe runs alone." },
    { "active": ["p", "e"], "edges": [["p", "e"]], "status": { "p": "ready", "e": "6 pods" }, "caption": "Readiness passes: the pod gets traffic." },
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "not ready", "e": "5 pods" }, "caption": "Readiness fails: removed, still running." },
    { "active": ["p", "e"], "edges": [["p", "e"]], "status": { "p": "ready", "e": "6 pods" }, "caption": "It recovers and rejoins." },
    { "active": ["k", "p"], "edges": [["k", "p"]], "status": { "p": "restarting", "e": "5 pods" }, "caption": "Liveness fails 3 times: container restarted." }
  ]
}
```

Readiness steers traffic; liveness restarts.

???
The startup probe runs first and holds the others back. Once ready, the pod joins the Service endpoints. Under overload it goes unready and leaves, then rejoins without a restart. Only a liveness failure, such as a deadlock, kills the container.

---

<!-- layout: statement -->
# Never make liveness depend on the database
A database blip would restart every pod at once.

???
If liveness checks a shared dependency, all pods fail together and the kubelet restarts all of them. That fixes nothing and causes a reconnect storm when the database comes back. Keep liveness local to the process.

---

<!-- layout: compare -->
# Requests versus limits
## Request
- Guaranteed amount; a booking
- Scheduler places pods by requests
- HPA utilization is % of request
## Limit
- Maximum, enforced by cgroups
- CPU over limit: **throttled**
- Memory over limit: **OOMKilled**, exit 137

???
Requests decide where a pod fits and what it is promised. Limits are the ceiling. CPU can be delayed so the container just slows down, but memory cannot be taken back, so the kernel kills a process.

---

<!-- layout: bullets -->
# QoS classes decide who is evicted first
- **Guaranteed**: requests equal limits for CPU and memory
- **Burstable**: some requests or limits set
- **BestEffort**: nothing set; evicted first
- Set memory limit near measured peak; CPU limit is a choice

???
When a node runs short of memory, BestEffort pods go first and Guaranteed pods last. Size memory from measurements. CPU limits protect neighbours but cause throttling even on idle nodes, so many teams set only CPU requests.

---

<!-- layout: code -->
# A HorizontalPodAutoscaler
```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata: { name: web }
spec:
  scaleTargetRef: { apiVersion: apps/v1, kind: Deployment, name: web }
  minReplicas: 6
  maxReplicas: 30
  metrics:
    - type: Resource
      resource:
        name: cpu
        target: { type: Utilization, averageUtilization: 60 }
```

???
The HPA targets sixty percent of the CPU request on average. It needs the metrics server installed and requests set on the containers. Remove replicas from the Deployment file you apply, or each apply will fight the autoscaler.

---

<!-- layout: anim -->
# Traffic triples at 10:00

```anim
{
  "type": "bars",
  "title": "Average CPU per pod",
  "unit": "% of request",
  "max": 200,
  "frames": [
    { "bars": [{ "label": "6 pods, 09:59", "value": 60 }], "caption": "600 rps on 6 pods: 60%." },
    { "bars": [{ "label": "6 pods, 09:59", "value": 60 }, { "label": "6 pods, 10:00", "value": 180 }], "highlight": ["6 pods, 10:00"], "caption": "Traffic triples: 180% of request." },
    { "bars": [{ "label": "6 pods, 09:59", "value": 60 }, { "label": "6 pods, 10:00", "value": 180 }, { "label": "18 pods, 10:01", "value": 60 }], "highlight": ["18 pods, 10:01"], "caption": "ceil(6 × 180 / 60) = 18 pods: back to 60%." }
  ]
}
```

desiredReplicas = ceil(current × metric / target)

???
Before the email, six pods sit at sixty percent of their request. Traffic triples and they run at one hundred and eighty percent, borrowing idle node CPU because there is no CPU limit. The HPA computes eighteen replicas, doubling per fifteen seconds, and once they are ready the load per pod is back at target.

---

<!-- layout: diagram -->
# One entry point for HTTP
```mermaid
flowchart LR
    B[Browser] --> LB["Load balancer"]
    LB --> IC["Ingress controller"]
    IC -->|"/api"| A["Service api"]
    IC -->|"/"| W["Service web"]
```
An Ingress object does nothing without a controller.

???
Instead of one cloud load balancer per app, one controller routes by host and path. The routing rules live in Ingress objects, and TLS terminates at the controller using a certificate stored in a Secret.

---

<!-- layout: compare -->
# Ingress versus Gateway API
## Ingress (networking.k8s.io/v1)
- Host and path rules only
- Extras in controller annotations
- API frozen; still everywhere
## Gateway API
- GatewayClass, Gateway, HTTPRoute
- Header matches, weights built in
- Roles split between ops and apps

???
Ingress works and you will meet it in most clusters, but the project has frozen it. The Gateway API is the successor, with richer routing in the spec itself and separate objects for the platform team and the app teams. Prefer it on new clusters where your controller supports it.

---

<!-- layout: quiz -->
# 4 pods, 250m CPU request, 200m used each, HPA target 50%. Desired replicas?
- 5
- 6
- 7 (correct)
- 8

???
Utilization is two hundred over two fifty, which is eighty percent. Four times eighty over fifty is six point four, and the HPA rounds up to seven.

---

<!-- layout: recap -->
# Recap
- Base64 is **not encryption**: encrypt etcd, restrict reads
- Readiness steers traffic; liveness restarts; keep liveness local
- Requests schedule; limits enforce: CPU **throttles**, memory **kills**
- HPA: `ceil(current × metric / target)`, CPU as % of request
- Ingress needs a controller; **Gateway API** is its successor

???
With these pieces your app starts safely, stays inside its budget, scales with demand and can be reached from outside. Next lesson we learn how to see what it is doing, with metrics, logs, traces and alerts.
