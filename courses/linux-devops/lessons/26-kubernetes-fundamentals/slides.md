---
title: "Kubernetes fundamentals"
subtitle: "Module 6: Operating in production"
---

<!-- layout: title -->
# Kubernetes fundamentals
Write down what you want, and let control loops make it true.

???
In this lesson we look at how a Kubernetes cluster is built and the one idea that drives it, the reconcile loop. Then we deploy an app with a Deployment and a Service and learn to read what the cluster is telling us.

---

<!-- layout: numbers -->
# Scripts do not notice when the world changes
- **6 VMs**, 12 containers, one deploy script
- **90 s** of errors before the load balancer notices a dead box
- **50 min** to replace the machine by hand
- **3 of 6** machines updated when the script failed halfway

???
Here is a typical setup before Kubernetes. A disk failure took out two containers and it took a person fifty minutes to restore capacity. A deploy script stopped halfway and nobody knew what done looked like. Both problems come from scripts that say what to do instead of what should be true.

---

<!-- layout: statement -->
# Declare the desired state; controllers close the gap
Like a thermostat: you set 21 °C, not "heat for 12 minutes".

???
Kubernetes stores records of what you want, called objects. Programs called controllers compare each object's spec with reality and act to close the gap. A dead machine is just another gap to close.

---

<!-- layout: diagram -->
# Everything goes through the API server
```mermaid
flowchart LR
    Y[kubectl] --> A[API server]
    A --> E[(etcd)]
    C[Controllers] --> A
    S[Scheduler] --> A
    K[kubelet] --> A
    K --> R[Runtime]
```
Components coordinate only by reading and writing objects.

???
The API server is the only front door, and only it talks to etcd. Controllers, the scheduler and every kubelet watch the API server and write back what they see. Because state lives in etcd and not in any component's memory, parts can restart without losing track.

---

<!-- layout: bullets -->
# The control plane
- **API server**: validates, authorises, stores, serves watches
- **etcd**: consistent store for every object, 3 or 5 members
- **Scheduler**: picks a node for each unscheduled pod
- **Controller manager**: Deployment, ReplicaSet, Node and other loops
- If it is down, pods keep running but nothing heals

???
These four parts make decisions and store state. etcd uses Raft, so three members tolerate one failure and five tolerate two. When the control plane is unavailable the cluster freezes rather than stops, which is a useful property during an outage.

---

<!-- layout: bullets -->
# On every node
- **kubelet** watches for pods assigned to its node
- Starts them through the **container runtime** via CRI
- Runs health checks and reports status back
- **kube-proxy** routes Service IPs to pod IPs

???
The kubelet is the node agent. It asks a runtime such as containerd to start containers using the namespaces and cgroups from lesson sixteen. kube-proxy programs packet rules so that a Service's virtual IP reaches a real pod.

---

<!-- layout: code -->
# The loop every controller runs
```text
# pseudocode
loop forever:
    desired = spec of objects I own
    actual  = what exists right now
    if actual != desired:
        take one step towards desired
    write observations into status
```

???
Every controller follows this shape. It is level-triggered, meaning it acts on the current gap rather than on the event that caused it. If a controller misses an event while restarting, it still sees the gap when it comes back.

---

<!-- layout: anim -->
# Watch the loop heal a lost node

```anim
{
  "type": "graph",
  "title": "Reconciling a 3-replica Deployment",
  "nodes": [
    { "id": "u", "label": "kubectl", "col": 0, "row": 1 },
    { "id": "a", "label": "API server", "col": 2, "row": 1 },
    { "id": "e", "label": "etcd", "col": 2, "row": 3 },
    { "id": "c", "label": "Controllers", "col": 1, "row": 0 },
    { "id": "s", "label": "Scheduler", "col": 3, "row": 0 },
    { "id": "k", "label": "kubelet", "col": 4, "row": 1 },
    { "id": "p", "label": "Pods", "col": 5, "row": 1 }
  ],
  "edges": [
    { "from": "u", "to": "a", "label": "apply" },
    { "from": "a", "to": "e", "label": "store" },
    { "from": "c", "to": "a", "label": "watch, create" },
    { "from": "s", "to": "a", "label": "bind" },
    { "from": "k", "to": "a", "label": "watch, report" },
    { "from": "k", "to": "p", "label": "run" }
  ],
  "frames": [
    { "active": ["u", "a", "e"], "edges": [["u", "a"], ["a", "e"]], "status": { "a": "want 3" }, "caption": "The Deployment wanting 3 replicas is stored." },
    { "active": ["c", "a"], "edges": [["c", "a"]], "status": { "c": "have 0" }, "caption": "Controllers see 0 of 3 and create 3 pods." },
    { "active": ["s", "k", "p"], "edges": [["s", "a"], ["k", "p"]], "status": { "p": "3 running" }, "caption": "Pods are scheduled and started." },
    { "active": ["p"], "edges": [["k", "a"]], "status": { "p": "2 running" }, "caption": "A node dies: 2 of 3 remain." },
    { "active": ["c", "s", "p"], "edges": [["c", "a"], ["s", "a"], ["k", "p"]], "status": { "p": "3 running" }, "caption": "The same loop creates and places a replacement." }
  ]
}
```

No special failure handler: the gap is the trigger.

???
You apply the Deployment and it lands in etcd. The controllers see three wanted and none existing, so they create three pods, and the scheduler and kubelets get them running. When a node dies, the count drops to two, and the very same loop creates a replacement on a healthy node.

---

<!-- layout: section -->
# Pods, Deployments and Services
The three objects you use every day.

???
Now that we know the machinery, let us look at the objects it manages. Most apps need exactly these three.

---

<!-- layout: compare -->
# Pod versus Deployment
## Pod
- One or more containers, one IP
- Disposable: replaced, never revived
- New IP every time
## Deployment
- Pod template plus replica count
- Owns one ReplicaSet per version
- Rolls out and rolls back

???
A pod is the unit that runs, but it is disposable and gets a new IP each time. You almost never create pods by hand. A Deployment owns ReplicaSets, and keeping the old ReplicaSet at zero pods is what makes rollback instant.

---

<!-- layout: code -->
# A minimal Deployment
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 3
  selector:
    matchLabels: { app: web }
  template:
    metadata:
      labels: { app: web }
    spec:
      containers:
        - { name: web, image: "registry.example.com/shop/web:1.42.0" }
```

???
The selector must match the labels in the pod template, because that is how the Deployment finds its own pods. Use an immutable version tag, never latest. In the article the same file also sets the rolling update strategy and the container port.

---

<!-- layout: anim -->
# A rolling update, one pod at a time

```anim
{
  "type": "array",
  "title": "maxSurge 1, maxUnavailable 0",
  "frames": [
    { "values": ["v1", "v1", "v1", "v1", "-"], "caption": "Four v1 pods serve." },
    { "values": ["v1", "v1", "v1", "v1", "v2 start"], "highlight": [4], "caption": "A surge pod with v2 starts." },
    { "values": ["v1 stop", "v1", "v1", "v1", "v2"], "highlight": [0], "done": [4], "caption": "v2 is ready, so one v1 stops." },
    { "values": ["v2", "v2", "v1 stop", "v1", "v2"], "highlight": [2], "done": [0, 1, 4], "caption": "One in, one out, repeated." },
    { "values": ["v2", "v2", "v2", "-", "v2"], "done": [0, 1, 2, 4], "muted": [3], "caption": "All four now run v2." }
  ]
}
```

Ready capacity never drops below four.

???
We start with four v1 pods. One extra v2 pod is created, and only when it passes readiness is a v1 pod taken out of the Service and stopped. That repeats until all four run v2, and the old ReplicaSet stays at zero for rollback.

---

<!-- layout: numbers -->
# Rollout knobs with 10 replicas
- **25%** default for both maxSurge and maxUnavailable
- **13 pods** at most: surge rounds 2.5 up to 3
- **8 pods** at least available: unavailable rounds 2.5 down to 2
- **600 s** default progress deadline before a rollout is marked failed

???
Percentages are rounded in the safe direction: surge up, unavailable down. A rollout that cannot make progress is reported as failed after the progress deadline, but Kubernetes does not roll back by itself. Your pipeline or you must run rollout undo.

---

<!-- layout: diagram -->
# A Service gives pods one stable name
```mermaid
flowchart LR
    C["Client pod"] -->|"http://web"| S["Service web"]
    S --> P1["Pod ready"]
    S --> P2["Pod ready"]
    S -.->|"no traffic"| P3["Pod not ready"]
```
Selected by label, filtered by readiness.

???
Pods change IPs, so clients call the Service name instead. Cluster DNS resolves it to a virtual IP, and kube-proxy forwards to a ready pod. A pod that fails readiness is dropped from the endpoints and gets no traffic.

---

<!-- layout: bullets -->
# Reading the cluster
- `kubectl get pods -o wide`: status, restarts, node
- `kubectl describe pod NAME`: events explain **why**
- `kubectl logs NAME --previous`: output before the crash
- `kubectl rollout status` and `rollout undo`

???
Use the same order every time. Get shows what state things are in, describe shows the events that say why, and logs with previous shows what the app printed before it died. FailedScheduling, ErrImagePull and BackOff are the events you will see most.

---

<!-- layout: quiz -->
# A controller restarts and misses a "pod deleted" event. What happens?
- The cluster stays one pod short until someone notices
- The controller lists current state, sees the gap and replaces the pod (correct)
- etcd replays the event to the controller
- The kubelet recreates the pod on the same node

???
Controllers are level-triggered. On restart they compare the full current state with the desired state, so a missed event only delays the fix. That is the core reason Kubernetes self-heals.

---

<!-- layout: recap -->
# Recap
- Declare desired state; controllers **reconcile** in a loop
- API server is the only door; **etcd** holds every object
- Scheduler places pods; **kubelet** runs them
- Deployments own ReplicaSets; rollouts gated on **readiness**
- Services give a stable name, selected by **labels**

???
That is the foundation. Next lesson we make these pods production ready with configuration, secrets, probes, resource limits, autoscaling and ingress.
