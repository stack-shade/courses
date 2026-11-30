---
title: "Kubernetes fundamentals"
slug: "26-kubernetes-fundamentals"
number: 26
module: "production"
summary: "A cluster stores the state you want, and a set of control loops keeps changing the real world until it matches: pods, Deployments and Services are built on that one idea."
objectives:
  - "Explain the control plane components and the reconcile loop"
  - "Deploy an app with a Deployment and a Service"
  - "Read the state of a cluster with kubectl"
prerequisites: ["16-how-containers-work", "23-continuous-delivery-and-deployment-strategies"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Kubernetes docs: Kubernetes Components"
    url: "https://kubernetes.io/docs/concepts/overview/components/"
  - title: "Kubernetes docs: Controllers"
    url: "https://kubernetes.io/docs/concepts/architecture/controller/"
  - title: "Kubernetes docs: Deployments"
    url: "https://kubernetes.io/docs/concepts/workloads/controllers/deployment/"
  - title: "Kubernetes docs: Service"
    url: "https://kubernetes.io/docs/concepts/services-networking/service/"
  - title: "Kubernetes docs: Pod Lifecycle"
    url: "https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/"
---

## Why this matters

You run a web API on 6 virtual machines. Each machine runs 2 containers, started by a systemd unit and a deploy script. One night a machine's disk fails at 03:10. The 2 containers on it die. The load balancer notices after its health check fails 3 times, 30 seconds apart, so for 90 seconds one request in six goes to a dead box. Then you are at 10 containers instead of 12, and you stay there until someone wakes up, provisions a new machine, runs the script and adds it to the load balancer. That took 50 minutes.

Now the release. The deploy script loops over the 6 machines, stops the old containers, pulls the new image and starts it. Machine 4 fails to pull because its disk is full. The script exits halfway. You have 3 machines on the new version, 1 broken and 2 on the old one, and the script has no idea what "done" looks like.

Both problems have the same root. Your scripts say *what to do*, step by step. When a step fails or the world changes after the script finishes, nothing notices. Kubernetes takes a different approach: you write down *what you want* ("12 copies of image v42, reachable on port 80") and a set of programs keeps comparing that with reality and fixing the difference, forever. A dead machine is just another difference to fix.

This lesson covers the parts of a cluster, the loop that drives it, and the three objects you will use every day: Pods, Deployments and Services.

## Mental model

Think of a thermostat. You set 21 °C. The thermostat reads the room, compares, and turns the heater on or off. You never say "heat for 12 minutes". If someone opens a window, the thermostat does not need a new instruction; it just sees a bigger gap.

Kubernetes is a database of thermostat settings plus many thermostats. The settings are **objects**: records like "Deployment `web` wants 3 replicas of image `shop:v42`". Each object has a `spec` (what you want) and a `status` (what was last observed). Programs called **controllers** watch objects, compare spec with reality, and act to close the gap. This compare-and-act cycle is the **reconcile loop**, also called the control loop.

```mermaid
flowchart LR
    Y["You: kubectl apply"] --> A[API server]
    A --> E[(etcd)]
    C[Controllers] -->|"watch and update"| A
    S[Scheduler] -->|"bind pod to node"| A
    K[kubelet on each node] -->|"watch and report"| A
    K --> R["Container runtime"]
```

Notice that every arrow goes through the API server. Components never talk to each other directly; they read and write objects, and react to changes in objects. That is why the system keeps working when one part restarts: the state is in the database, not in anyone's memory.

Two properties follow from this design:

1. **Declarative.** You submit the desired end state, not a sequence of commands. Applying the same file twice does nothing the second time.
2. **Level-triggered.** Controllers act on the current gap, not on the event that caused it. If a controller misses an event while restarting, it still sees the gap when it comes back and fixes it.

## The parts of a cluster

A cluster has a **control plane**, which stores state and makes decisions, and **nodes** (Linux machines, physical or virtual) that run your containers.

### Control plane

| Component | What it does | If it is down |
|---|---|---|
| kube-apiserver | The only front door. Validates requests, checks permissions, reads and writes etcd, serves watches | No changes can be made; running pods keep running |
| etcd | A consistent key-value store that holds every object | The API server cannot read or write state |
| kube-scheduler | Picks a node for each new pod that has none | New pods stay `Pending`; existing pods are fine |
| kube-controller-manager | Runs the built-in controllers: Deployment, ReplicaSet, Node, Job and others | Nothing self-heals; failed pods are not replaced |
| cloud-controller-manager | Talks to a cloud provider for load balancers and node lifecycle (optional) | Cloud load balancers are not created or updated |

etcd uses the Raft consensus algorithm, so it is run as 3 or 5 members and stays available while a majority is up: 2 of 3, or 3 of 5. Only the API server talks to etcd. Everything else, including your `kubectl`, talks to the API server over HTTPS.

Notice the last column. When the control plane is down, the cluster freezes rather than stops: containers keep serving traffic, but nothing is repaired or changed. That is a useful property during an outage.

### Nodes

Each node runs three things:

- **kubelet**, an agent that watches the API server for pods assigned to its node, asks the container runtime to start them, runs their health checks and reports their status back.
- **A container runtime**, such as containerd or CRI-O, which uses the namespaces and cgroups from lesson 16 to run the containers. The kubelet talks to it through the Container Runtime Interface (CRI).
- **kube-proxy** (on most clusters), which programs packet rules (iptables or IPVS) so that traffic to a Service's virtual IP reaches a real pod. Some network plugins replace it.

A managed Kubernetes offering from a cloud provider runs the control plane for you; you only see the nodes, or not even those.

## The reconcile loop

Every controller runs the same loop:

```text
# pseudocode for any controller
loop forever:
    desired = read spec of the objects I own
    actual  = observe the world (other objects, nodes, cloud APIs)
    if actual != desired:
        take one step to move actual towards desired
    write what I observed into status
```

Controllers learn about changes by **watching** the API server, which streams events as objects change. They also re-list everything periodically, so a missed event only delays a fix.

Here is the whole chain for one `kubectl apply` of a Deployment with 3 replicas, and what happens when a node dies.

```anim
{
  "type": "graph",
  "title": "The reconcile loop for a 3-replica Deployment",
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
    { "active": ["u", "a", "e"], "edges": [["u", "a"], ["a", "e"]], "status": { "a": "want 3" }, "caption": "You apply a Deployment that wants 3 replicas; it is stored in etcd." },
    { "active": ["c", "a"], "edges": [["c", "a"]], "status": { "c": "have 0" }, "caption": "The controllers see 3 wanted and 0 existing, so they create 3 Pod objects." },
    { "active": ["s", "a"], "edges": [["s", "a"]], "status": { "s": "3 bound" }, "caption": "The scheduler assigns each unscheduled pod to a node." },
    { "active": ["k", "p"], "edges": [["k", "a"], ["k", "p"]], "status": { "p": "3 running" }, "caption": "Each kubelet starts its pods and reports them Running." },
    { "active": ["p", "k"], "edges": [["k", "a"]], "status": { "p": "2 running" }, "caption": "A node dies; its pod is marked lost, so only 2 are running." },
    { "active": ["c", "a"], "edges": [["c", "a"]], "status": { "c": "have 2" }, "caption": "The ReplicaSet controller sees 2 of 3 and creates one replacement." },
    { "active": ["s", "k", "p"], "edges": [["s", "a"], ["k", "p"]], "status": { "p": "3 running" }, "caption": "The new pod is scheduled on a healthy node: actual matches desired again." }
  ]
}
```

Notice that nobody wrote a "node failure handler". The same loop that created the pods also replaces them, because it only ever asks "how many exist, and how many should?"

How fast does replacement happen? It depends on timeouts. The node controller marks a node unhealthy when its kubelet stops sending heartbeats, and by default pods on an unreachable node are evicted after about 5 minutes (a toleration of 300 seconds that Kubernetes adds to pods). That is slow on purpose: a network blip should not trigger a mass reschedule. Running more replicas across more nodes is how you cover that gap.

## Pods, Deployments and Services

### Pods

A **pod** is the smallest thing Kubernetes runs: one or more containers that share a network namespace (one IP address, one `localhost`) and can share volumes. Most pods have one main container. Extra containers in the same pod, called sidecars, are for tightly coupled helpers like a log shipper.

Pods are **disposable**. A pod gets a new IP each time it is created, and a dead pod is never revived; it is replaced by a new one with a new name. You almost never create pods directly. You create a controller that creates them.

A pod has a **phase**: `Pending` (accepted, not yet running, often waiting for a node or an image), `Running`, `Succeeded`, `Failed` or `Unknown`. Container states are finer grained. `CrashLoopBackOff` is not a phase; it is a waiting reason meaning "this container keeps exiting, and the kubelet is waiting longer between restarts". The back-off starts at 10 seconds and doubles up to a cap of 5 minutes.

### Deployments and ReplicaSets

A **Deployment** describes a set of identical pods: the pod template, how many replicas, and how to roll out changes. Under the hood it owns **ReplicaSets**, one per version of the template. Each ReplicaSet keeps a fixed number of pods alive. On a rollout, the Deployment controller scales the new ReplicaSet up and the old one down.

```mermaid
flowchart TD
    D["Deployment web"] --> RS1["ReplicaSet web-7c9 (v41, 0 pods)"]
    D --> RS2["ReplicaSet web-5f4 (v42, 3 pods)"]
    RS2 --> P1[Pod]
    RS2 --> P2[Pod]
    RS2 --> P3[Pod]
```

Notice the old ReplicaSet is kept at 0 pods. That is how `kubectl rollout undo` works: it scales the previous ReplicaSet back up. By default a Deployment keeps 10 old ReplicaSets (`revisionHistoryLimit`).

Here is a Deployment for a small web app:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  labels:
    app: web
spec:
  replicas: 3
  selector:
    matchLabels:
      app: web
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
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
```

The `selector` must match the labels in the pod `template`. That is how the Deployment knows which pods are its own. **Labels** are key-value pairs on any object, and **selectors** are queries over labels. They are the glue of Kubernetes.

The rolling update has two knobs:

- `maxSurge`: how many pods above `replicas` may exist during the rollout.
- `maxUnavailable`: how many pods below `replicas` may be unavailable.

Both default to 25%. When given as a percentage, `maxSurge` rounds up and `maxUnavailable` rounds down. With 10 replicas that means up to 13 pods may exist and at least 8 must be available. The setting above, `maxSurge: 1` and `maxUnavailable: 0`, never drops below full capacity and needs room for one extra pod.

A new pod counts as available only after it is **ready**: its readiness probe passes (lesson 27 covers probes). Without a readiness probe, a pod is ready as soon as its containers start, which may be long before the app can serve.

### Services

Pods come and go, and so do their IPs. A **Service** gives a set of pods one stable name and virtual IP. It selects pods by label and spreads connections across the ones that are ready.

```yaml
apiVersion: v1
kind: Service
metadata:
  name: web
spec:
  type: ClusterIP
  selector:
    app: web
  ports:
    - port: 80
      targetPort: 8080
```

Other pods in the same namespace can now call `http://web`, and pods anywhere in the cluster can use `web.<namespace>.svc.cluster.local`. Cluster DNS resolves the name to the Service's ClusterIP. kube-proxy's rules on each node pick a ready pod and rewrite the destination to it.

```mermaid
flowchart LR
    C["Client pod"] -->|"http://web:80"| S["Service web, ClusterIP"]
    S -->|":8080"| P1["Pod 10.1.0.12 ready"]
    S -->|":8080"| P2["Pod 10.1.3.7 ready"]
    S -.->|"no traffic"| P3["Pod 10.1.2.9 not ready"]
```

Notice that the not-ready pod receives no traffic. The Service controller tracks the current pod IPs in **EndpointSlice** objects, and readiness decides who is in them.

The Service `type` controls how far it reaches:

| Type | Reachable from | Typical use |
|---|---|---|
| ClusterIP (default) | Inside the cluster only | Internal APIs, databases |
| NodePort | Every node's IP on a port in 30000 to 32767 by default | Simple setups, or behind your own load balancer |
| LoadBalancer | An external load balancer created by the cloud provider | Exposing one service to the internet |
| ExternalName | DNS alias to a name outside the cluster | Pointing at a managed database |

For HTTP, you usually expose many services through one entry point with Ingress or the Gateway API, which lesson 27 covers.

### Namespaces

A **namespace** is a named scope for objects. Two teams can each have a Service called `web` in namespaces `shop` and `blog`. Namespaces are also where you attach permissions and resource quotas. They are not a security boundary by themselves: pods in different namespaces can reach each other over the network unless a NetworkPolicy says otherwise.

## Reading the state of a cluster

`kubectl` is a client for the API server. A handful of commands cover most days.

```bash
kubectl apply -f web.yaml               # create or update objects from a file
kubectl get deployments,pods -o wide    # list objects, with node and IP
kubectl describe pod web-5f4d8-x2k9q    # full detail plus recent events
kubectl logs web-5f4d8-x2k9q            # container stdout and stderr
kubectl logs web-5f4d8-x2k9q --previous # logs of the last crashed container
kubectl get events --sort-by=.metadata.creationTimestamp
kubectl rollout status deployment/web   # wait for a rollout to finish
kubectl rollout undo deployment/web     # go back to the previous version
```

Read these in a fixed order when something looks wrong:

1. `get` shows the summary: is the pod `Pending`, `Running`, or restarting?
2. `describe` shows the events at the bottom. They tell you *why*: `FailedScheduling` (no node has room), `ErrImagePull` (wrong tag or no registry credentials), `Unhealthy` (a probe failed), `BackOff` (crash loop).
3. `logs --previous` shows what the app printed before it died.

> [!TIP]
> `kubectl apply` is declarative: it sends the whole desired object and the API server works out the change. Imperative commands such as `kubectl scale` or `kubectl edit` change live objects. They are fine for experiments, but the next `apply` from Git will undo them. Keep files in version control as the source of truth.

## Worked example

You are moving the web API from the opening onto a cluster with 4 nodes. Each node has 4 CPU cores and 16 GiB of memory. The app needs about 0.5 cores and 512 MiB per copy (lesson 27 shows how to state that). You want 12 replicas and zero lost capacity during deploys.

**Step 1: write and apply the objects.** Use the Deployment above with `replicas: 12`, `maxSurge: 1` and `maxUnavailable: 0`, plus the ClusterIP Service. Run `kubectl apply -f web.yaml`.

**Step 2: watch the loop.** Within seconds, `kubectl get pods` shows 12 pods. The scheduler has spread them roughly 3 per node. Each node uses about 1.5 cores and 1.5 GiB for the app, leaving room for system pods and a surge.

**Step 3: lose a node.** Node 3 dies. After its heartbeats stop, it is marked `NotReady`. After the default 300-second toleration, its 3 pods are evicted and the ReplicaSet controller creates 3 replacements on the remaining nodes. For those 5 or so minutes you run 9 of 12 replicas, or 75% capacity. If 75% is not enough at peak, run more replicas, or lower that toleration for this app.

**Step 4: roll out version 1.43.0.** Change the image tag in the file and apply it. The Deployment controller creates a new ReplicaSet and replaces pods one at a time. With 4 replicas for readability, it looks like this:

```anim
{
  "type": "array",
  "title": "Rolling update, maxSurge 1, maxUnavailable 0",
  "frames": [
    { "values": ["v1", "v1", "v1", "v1", "-"], "caption": "Four v1 pods are ready and serving." },
    { "values": ["v1", "v1", "v1", "v1", "v2 start"], "highlight": [4], "caption": "One surge pod with v2 starts; it gets no traffic until ready." },
    { "values": ["v1 stop", "v1", "v1", "v1", "v2"], "highlight": [0], "done": [4], "caption": "v2 is ready, so one v1 pod is removed from the Service and stopped." },
    { "values": ["v2 start", "v1", "v1", "v1", "v2"], "highlight": [0], "done": [4], "caption": "Another v2 pod starts in its place." },
    { "values": ["v2", "v1 stop", "v1", "v1", "v2"], "highlight": [1], "done": [0, 4], "caption": "Once it is ready, the next v1 pod stops." },
    { "values": ["v2", "v2", "v1 stop", "v1", "v2"], "highlight": [2], "done": [0, 1, 4], "caption": "The pattern repeats: one in, then one out." },
    { "values": ["v2", "v2", "v2", "v1 stop", "v2"], "highlight": [3], "done": [0, 1, 2, 4], "caption": "The last v1 pod drains." },
    { "values": ["v2", "v2", "v2", "-", "v2"], "done": [0, 1, 2, 4], "muted": [3], "caption": "Four v2 pods serve; the old ReplicaSet stays at 0 for rollback." }
  ]
}
```

Notice that ready capacity never drops below 4, because a v1 pod is only stopped after a v2 pod is ready. The cost is one extra pod's worth of room during the rollout.

With 12 replicas and `maxSurge: 1`, the rollout takes 12 rounds. If each new pod takes 20 seconds to become ready, that is about 4 minutes. Setting `maxSurge: 3` cuts it to 4 rounds, about 80 seconds, but needs room for 3 extra pods (1.5 cores and 1.5 GiB of spare capacity).

**Step 5: a bad release.** Version 1.44.0 crashes on start. The first surge pod goes into `CrashLoopBackOff` and never becomes ready. Because `maxUnavailable` is 0, no v1 pod is touched: all 12 keep serving. `kubectl rollout status` waits, and after the Deployment's `progressDeadlineSeconds` (600 seconds by default) the Deployment reports the rollout as failed. Kubernetes does not roll back on its own; you, or your CD pipeline, run `kubectl rollout undo deployment/web`.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Kubernetes | Self-healing, declarative rollouts, one API for many teams | Many moving parts; a learning curve; a control plane to run or pay for | Many services, many deploys a day, or a team that shares infrastructure |
| VMs with systemd and scripts (lessons 7 and 15) | Few concepts, easy to debug with plain Linux tools | Imperative scripts drift; healing and rollouts are your code | One to a few services on a few machines |
| A managed container service without Kubernetes | Less to operate than a cluster | Tied to one provider's model and limits | A small team that wants containers without a cluster |
| `maxUnavailable: 0`, `maxSurge: 1` | No capacity loss during rollouts | Slow rollouts; needs spare room | Capacity is tight or traffic is high |
| Default 25% and 25% | Faster rollouts, no extra room needed when surge is small | Up to a quarter of pods unavailable | You run with comfortable headroom |

Failure modes to know:

- **etcd loses quorum.** With 2 of 3 members down, no writes are possible. Workloads keep running, but nothing changes or heals. Back up etcd, and spread members across failure zones.
- **Pods stuck `Pending`.** The scheduler cannot find a node with enough requested CPU or memory, or a matching node selector. The `FailedScheduling` event says which.
- **Selector mismatch.** A Service whose selector matches no pod has no endpoints, so calls fail even though every pod is healthy. Compare `kubectl get endpointslices` with the pod labels.
- **All replicas on one node.** Without spread constraints, the scheduler may pack replicas together, and one node failure takes them all. Use pod topology spread constraints or anti-affinity for important apps.

## Common mistakes

- **Running bare pods:** a pod created without a controller is not replaced when it dies. Always use a Deployment, StatefulSet, Job or DaemonSet.
- **Using the `latest` image tag:** you cannot tell which version runs, and a rollout may not happen because the spec did not change. Use an immutable version tag or a digest.
- **Editing live objects by hand:** `kubectl edit` fixes today and silently reverts on the next `apply`. Change the file in Git and apply it.
- **Expecting a pod to keep its IP:** a replaced pod gets a new IP, so hard-coded pod IPs break. Call the Service name.
- **Thinking a namespace isolates the network:** pods can reach pods in other namespaces by default. Add NetworkPolicies if you need isolation.
- **No readiness probe on a slow-starting app:** pods count as ready before they can serve, so rollouts send traffic into errors. Add a readiness probe.

## In an interview

The common prompts are "What happens when you run `kubectl apply`?" and "How does Kubernetes keep my app running if a node dies?"

A strong answer covers: the API server as the only entry point, backed by etcd; objects with spec and status; controllers that watch and reconcile, level-triggered rather than event-triggered; the scheduler binding pods to nodes; the kubelet starting containers through the runtime and reporting back; Deployments owning ReplicaSets owning pods; Services giving a stable virtual IP selected by labels and filtered by readiness.

Likely follow-ups:

- **"What happens if the control plane goes down?"** Running pods keep running and Services keep routing, but no changes are made and failed pods are not replaced until it returns.
- **"How does a rolling update avoid downtime?"** New pods must pass readiness before old ones are removed, and `maxUnavailable` limits how many can be missing. Old pods are taken out of the Service before they are stopped.
- **"How does rollback work?"** The old ReplicaSet still exists at 0 replicas; `rollout undo` scales it back up and the new one down.

## Practice

1. A Deployment has 8 replicas and the default rolling update settings. What is the most pods that can exist during a rollout, and the fewest that must be available?

> [!TIP]
> **Answer:** `maxSurge` is 25% of 8 = 2, so up to 10 pods may exist. `maxUnavailable` is 25% of 8 = 2, so at least 6 must be available. With 10 replicas the percentages give 2.5: surge rounds up to 3 and unavailable rounds down to 2.

2. You apply a Deployment and a Service. All pods are `Running` and ready, but `curl http://api` from another pod times out. What do you check first, and why?

> [!TIP]
> **Answer:** Check that the Service has endpoints: `kubectl get endpointslices -l kubernetes.io/service-name=api`. An empty list means the Service selector does not match the pod labels, or `targetPort` points at the wrong port. The pods being healthy does not prove the Service selects them.

3. A controller is restarted and misses the event "pod X deleted". Does the cluster stay one pod short?

> [!TIP]
> **Answer:** No. Controllers are level-triggered: on restart they list the current state, see fewer pods than desired, and create a replacement. The missed event only delays the fix.

## Recap

- You declare desired state as objects; controllers reconcile actual state towards it in a loop.
- The API server is the only door, and etcd stores every object; components coordinate only through them.
- The scheduler picks nodes; the kubelet runs pods through the container runtime and reports status.
- Pods are disposable and get new IPs; Deployments manage ReplicaSets, which keep N pods alive.
- Rolling updates are tuned with `maxSurge` and `maxUnavailable`, and gated on readiness.
- Services give pods a stable name and virtual IP, selected by labels and filtered by readiness.
- Debug with `get`, then `describe` for events, then `logs --previous`.

## Further reading

- [Kubernetes docs: Kubernetes Components](https://kubernetes.io/docs/concepts/overview/components/): the official map of control plane and node components.
- [Kubernetes docs: Controllers](https://kubernetes.io/docs/concepts/architecture/controller/): the control loop idea, with the thermostat analogy.
- [Kubernetes docs: Deployments](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/): rollouts, `maxSurge`, `maxUnavailable`, rollback and progress deadlines.
- [Kubernetes docs: Service](https://kubernetes.io/docs/concepts/services-networking/service/): selectors, Service types and EndpointSlices.
- [Kubernetes docs: Pod Lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/): phases, container states and restart back-off.
