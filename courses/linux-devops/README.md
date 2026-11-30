# Linux and DevOps for Developers: From Shell to Production

Run, ship and operate software on Linux with confidence, from the first command to a monitored cluster.

This is the companion classroom for the StackShade Linux and DevOps series. It takes you from "what is a shell?" to deploying a hardened server, shipping containers through a CI/CD pipeline, running them on Kubernetes and handling an incident at 3 a.m. with a runbook. Every lesson starts from a concrete problem, builds a mental model of what the system is doing underneath, shows the commands and config, works through real numbers, and ends with the trade-offs and failure modes that matter in production and in interviews.

## Who this course is for

- Developers who deploy code but treat servers as a black box.
- Students who want practical Linux and DevOps skills.
- Engineers preparing for DevOps, SRE or backend interviews.

You should be comfortable writing small programs in any language. You need a Linux machine to practise on: a laptop running Linux, a local virtual machine (Multipass, Vagrant or any hypervisor), or WSL on Windows. You do not need a cloud account. The labs need bash and Python 3.10 or newer and nothing else.

By the end you will be able to:

- work fluently in the shell and write scripts that fail safely;
- explain how Linux runs processes, memory, files and the network;
- deploy and harden a web app on a server with TLS;
- build small, secure container images and multi-service setups;
- automate builds, tests, deploys and infrastructure;
- run workloads on Kubernetes and monitor them;
- debug production incidents methodically.

## How the course is organised

The course has six modules and 30 lessons, about 36 hours of lessons, labs, case studies and checkpoints, plus about 60 hours of projects. Each module ends with a checkpoint. Around the lessons sit four kinds of practice:

| Type | What it is | Where |
|---|---|---|
| Lesson | A 2,500–3,500 word article, a slide deck and a short quiz | `lessons/NN-slug/` |
| Case study | A complete operational design of a common setup, from requirements to failure modes, with a slide deck | `case-studies/NN-slug/` |
| Lab | A short bash or Python exercise that runs in a temporary directory without root, plus "break it" experiments | `labs/NN-slug/` |
| Project | A multi-day build on your own VM, laptop or server, with milestones and a rubric that includes verification drills | `projects/<slug>/` |
| Checkpoint | 10–12 questions across a module plus one design prompt with a rubric | `checkpoints/` |

The [glossary](glossary.json) defines the course's key terms and names the lesson that teaches each one.

```mermaid
flowchart LR
    A["Lesson article"] --> B["Quiz"]
    B --> C["Lab"]
    C --> D["Case study"]
    D --> E["Checkpoint"]
    E --> F["Project"]
```

A typical path through one topic: read the lesson, take its quiz, run the lab that makes it visible on your own machine, then see it used inside a complete case study. Checkpoints close each module, and projects tie several modules together on a machine you control.

## Modules and lessons

### Module 1: The Linux command line

Files, text, users and processes: the everyday tools that everything else builds on.

| # | Lesson | What you learn |
|---|---|---|
| 1 | [What Linux is](lessons/01-what-linux-is/index.md) | The kernel, distributions, the shell and the filesystem layout, and why servers run Linux. |
| 2 | [The shell, files and pipes](lessons/02-the-shell-and-files/index.md) | Navigation, file operations, globbing, pipes, redirection and getting help. |
| 3 | [Text processing](lessons/03-text-processing/index.md) | grep, sed, awk, sort, uniq, cut and jq for logs and data. |
| 4 | [Users, permissions and sudo](lessons/04-users-permissions-and-sudo/index.md) | Owners, groups, permission bits, umask, sudo and least privilege. |
| 5 | [Processes and signals](lessons/05-processes-and-signals/index.md) | Process trees, states, signals, jobs, priorities and inspecting what runs. |

Checkpoint: [`checkpoint-01`](checkpoints/checkpoint-01.json)

### Module 2: How Linux runs your code

Scripts, services, storage, memory and networking: what the system is doing underneath.

| # | Lesson | What you learn |
|---|---|---|
| 6 | [Shell scripting](lessons/06-shell-scripting/index.md) | Variables, conditions, loops, functions, exit codes and writing scripts that fail safely. |
| 7 | [Packages and services](lessons/07-packages-and-services/index.md) | Package managers, systemd units, journald logs and running apps as services. |
| 8 | [Filesystems, disks and storage](lessons/08-filesystems-disks-and-storage/index.md) | Block devices, partitions, filesystems, mounts, inodes and disk usage. |
| 9 | [Memory, CPU and performance](lessons/09-memory-cpu-and-performance/index.md) | Load average, CPU time, virtual memory, the page cache, swap and the OOM killer. |
| 10 | [Linux networking](lessons/10-linux-networking/index.md) | Interfaces, IP addresses, routes, ports, sockets, DNS resolution and the tools to inspect them. |

Checkpoint: [`checkpoint-02`](checkpoints/checkpoint-02.json)

### Module 3: Networking and servers

Remote access, the web stack, proxies, hardening and a first real deployment.

| # | Lesson | What you learn |
|---|---|---|
| 11 | [SSH and remote access](lessons/11-ssh-and-remote-access/index.md) | Key pairs, agents, config files, tunnels and hardening the SSH daemon. |
| 12 | [DNS, HTTP and TLS](lessons/12-dns-http-and-tls/index.md) | Records and resolution, HTTP requests and status codes, certificates and automated renewal. |
| 13 | [Reverse proxies and Nginx](lessons/13-reverse-proxies-and-nginx/index.md) | Serving static files, proxying to apps, virtual hosts, TLS termination and load balancing. |
| 14 | [Firewalls and server hardening](lessons/14-firewalls-and-hardening/index.md) | Packet filtering, closing ports, automatic updates, fail2ban and a hardening checklist. |
| 15 | [Deploying to a server](lessons/15-deploying-to-a-server/index.md) | End to end: a user, the app, a service unit, a reverse proxy, TLS, logs and updates. |

Checkpoint: [`checkpoint-03`](checkpoints/checkpoint-03.json)

### Module 4: Containers

How containers work, building good images, and running multi-service apps.

| # | Lesson | What you learn |
|---|---|---|
| 16 | [How containers work](lessons/16-how-containers-work/index.md) | Namespaces, cgroups, images, layers and how containers differ from virtual machines. |
| 17 | [Writing Dockerfiles](lessons/17-writing-dockerfiles/index.md) | Layer caching, multi-stage builds, small images, non-root users and reproducible builds. |
| 18 | [Container networking and storage](lessons/18-container-networking-and-storage/index.md) | Bridge networks, port publishing, DNS between containers, volumes and bind mounts. |
| 19 | [Multi-service apps with Compose](lessons/19-multi-service-apps-with-compose/index.md) | Defining services, dependencies, health checks, environment and local development workflows. |
| 20 | [Registries and image security](lessons/20-registries-and-image-security/index.md) | Tags and digests, registries, vulnerability scanning, signing and a minimal attack surface. |

Checkpoint: [`checkpoint-04`](checkpoints/checkpoint-04.json)

### Module 5: CI/CD and infrastructure as code

Automate testing, delivery and infrastructure so every change ships the same way.

| # | Lesson | What you learn |
|---|---|---|
| 21 | [Git workflows for teams](lessons/21-git-workflows-for-teams/index.md) | Branching models, pull requests, reviews, protected branches and release tags. |
| 22 | [Continuous integration](lessons/22-continuous-integration/index.md) | Pipelines, jobs, caching, test stages, artifacts and keeping builds fast. |
| 23 | [Continuous delivery and deployment strategies](lessons/23-continuous-delivery-and-deployment-strategies/index.md) | Environments, promotion, rolling, blue-green and canary deploys, feature flags and rollback. |
| 24 | [Infrastructure as code](lessons/24-infrastructure-as-code/index.md) | Declarative infrastructure, state, plan and apply, modules and drift. |
| 25 | [Configuration and secrets](lessons/25-configuration-and-secrets/index.md) | Configuration management, environment config, secret stores and rotation. |

Checkpoint: [`checkpoint-05`](checkpoints/checkpoint-05.json)

### Module 6: Operating in production

Orchestration, monitoring, incident response and running on the cloud.

| # | Lesson | What you learn |
|---|---|---|
| 26 | [Kubernetes fundamentals](lessons/26-kubernetes-fundamentals/index.md) | Clusters, pods, deployments, services and the control loop that keeps them running. |
| 27 | [Kubernetes in practice](lessons/27-kubernetes-in-practice/index.md) | ConfigMaps, Secrets, probes, resource limits, autoscaling and ingress. |
| 28 | [Monitoring, logging and alerting](lessons/28-monitoring-logging-and-alerting/index.md) | Metrics, logs and traces, dashboards, and alerts that page for the right reasons. |
| 29 | [Incident response and troubleshooting](lessons/29-incident-response-and-troubleshooting/index.md) | A method for debugging live systems, incident roles, communication and blameless reviews. |
| 30 | [Cloud fundamentals and cost](lessons/30-cloud-fundamentals-and-cost/index.md) | Compute, storage, networking, identity and permissions, and keeping the bill under control. |

Checkpoint: [`checkpoint-06`](checkpoints/checkpoint-06.json)

## Case studies

| # | Case study | Level | Take it after |
|---|---|---|---|
| 01 | [Deploy a web app on a single server](case-studies/01-single-server-web-app/index.md) | Beginner | Lesson 15: Deploying to a server |
| 02 | [Containerize a legacy app](case-studies/02-containerize-a-legacy-app/index.md) | Intermediate | Lesson 19: Multi-service apps with Compose |
| 03 | [Design a CI pipeline for a monorepo](case-studies/03-ci-pipeline-for-a-monorepo/index.md) | Intermediate | Lesson 22: Continuous integration |
| 04 | [Design zero-downtime deploys](case-studies/04-zero-downtime-deploys/index.md) | Intermediate | Lesson 23: Continuous delivery and deployment strategies |
| 05 | [Design multi-environment infrastructure](case-studies/05-multi-environment-infrastructure/index.md) | Advanced | Lesson 25: Configuration and secrets |
| 06 | [Design a Kubernetes platform for a small team](case-studies/06-kubernetes-platform-for-a-small-team/index.md) | Advanced | Lesson 27: Kubernetes in practice |
| 07 | [Design centralized logging and metrics](case-studies/07-centralized-logging-and-metrics/index.md) | Advanced | Lesson 28: Monitoring, logging and alerting |
| 08 | [Design backups and disaster recovery](case-studies/08-backups-and-disaster-recovery/index.md) | Advanced | Lesson 29: Incident response and troubleshooting |

## Labs

Every lab is safe to run on your everyday machine. Labs use only bash, standard Linux tools and the Python standard library. They work inside a temporary directory they create (for example with `mktemp -d`), never need `sudo` or root, and never change system settings. Deleting that directory removes everything a lab created. Container and Kubernetes topics are taught with simulations, so no lab needs a container engine.

| # | Lab | Take it after |
|---|---|---|
| 01 | [Text pipelines on real logs](labs/01-text-pipelines/README.md) | Lesson 3: Text processing |
| 02 | [Permissions in a sandbox](labs/02-permissions-sandbox/README.md) | Lesson 4: Users, permissions and sudo |
| 03 | [Signals and process trees](labs/03-signals-and-process-trees/README.md) | Lesson 5: Processes and signals |
| 04 | [Write robust bash scripts](labs/04-robust-bash-scripts/README.md) | Lesson 6: Shell scripting |
| 05 | [Memory and the page cache](labs/05-memory-and-the-page-cache/README.md) | Lesson 9: Memory, CPU and performance |
| 06 | [Sockets and ports](labs/06-sockets-and-ports/README.md) | Lesson 10: Linux networking |
| 07 | [HTTP from scratch](labs/07-http-from-scratch/README.md) | Lesson 12: DNS, HTTP and TLS |
| 08 | [Image layer caching](labs/08-image-layer-cache/README.md) | Lesson 17: Writing Dockerfiles |
| 09 | [Deployment strategies simulator](labs/09-deployment-strategies-simulator/README.md) | Lesson 23: Continuous delivery and deployment strategies |
| 10 | [Logs to metrics and alerts](labs/10-logs-to-metrics-and-alerts/README.md) | Lesson 28: Monitoring, logging and alerting |

## Projects

Projects run on infrastructure you control: a local VM, a spare laptop, or a small server you rent. Each project lists free and local options, such as Multipass or Vagrant VMs and kind or k3d clusters, next to a cloud option. Any cloud prices are hypothetical, so check current pricing, and delete cloud resources when you finish.

| Project | Level | Take it after |
|---|---|---|
| [Harden and deploy a server](projects/harden-and-deploy-a-server/README.md) | Foundation | Lesson 15: Deploying to a server |
| [Containerize a multi-service app](projects/containerized-app-with-compose/README.md) | Intermediate | Lesson 20: Registries and image security |
| [Build a CI/CD pipeline](projects/ci-cd-pipeline/README.md) | Advanced | Lesson 25: Configuration and secrets |
| [Run a production platform](projects/production-platform/README.md) | Capstone | Lesson 30: Cloud fundamentals and cost |

## How to use each part

### Lessons

Each lesson follows the same order: why it matters, a mental model, two to five topic sections, a worked example, a trade-offs table, common mistakes, an interview section, practice exercises with hidden answers, a recap and further reading. Read the mental model first even if you know the commands; later sections build on it. Type the commands yourself on a practice machine instead of copying them. Try each practice exercise before you open its answer. Then take the quiz in `quiz.json`; every answer has an explanation, so a wrong answer is still useful.

> [!WARNING]
> Some lesson commands change system state (users, firewall rules, services, disks). Run those on a disposable VM, not on your laptop's main system or a server other people depend on. A Multipass or Vagrant VM can be deleted and recreated in a few minutes.

### Case studies

Case studies follow the order of a real design discussion: problem, requirements, estimates, the design, deep dives, failure modes, trade-offs, how it changes as the team or traffic grows, and a timed walkthrough. Before reading one, give yourself 30 minutes to sketch your own plan from the problem statement alone. Then compare: the differences teach more than the reading.

### Labs

Each lab README lists exact commands with the output they produce (simplified where noted), then "break it" experiments that show a failure mode, then questions with solution notes.

```bash
cd courses/linux-devops/labs/01-text-pipelines
cat README.md
```

Predict the result before you run each command. Changing one thing at a time and writing down what moved is the point of the lab.

### Projects

Projects are larger: 10 to 24 hours each. Each has a brief, requirements, milestones with time estimates, deliverables and a rubric table you can use to grade yourself or a peer. Every rubric includes verification you have to perform and time, not just describe: a health check, a restore drill and a rollback test. The four projects grow in scope: harden one server, containerize a multi-service app, build a CI/CD pipeline, then run a whole platform built from code, with monitoring, alerts, a runbook and a timed incident drill.

Keep the evidence. Each project asks for a `VERIFY.md` with the commands you ran, their output and the times you measured. That file is what makes a project useful in a portfolio or an interview.

### Checkpoints

Take the checkpoint at the end of each module. Score the multiple-choice part, then spend 30–45 minutes on the design prompt and grade it against its rubric. If you miss several questions on one lesson, reread its mental model and worked example.

## Presenting the slides

Every lesson and case study has a `slides.md` deck written for recording or teaching live. Slides are separated by `---` lines. Each slide begins with a layout directive such as `<!-- layout: diagram -->`, and its speaker notes follow a `???` line at the end of the slide. Lesson decks have 15–19 slides and case-study decks 12–16, which fits a 10–20 minute video. Some slides use the `anim` layout, which steps through a short animation of a mechanism, one state at a time.

- **In the browser:** the course website renders each deck in a presenter view with the layouts and animations applied and the notes shown to the presenter only. Open any lesson on https://stack-shade.github.io/courses/linux-devops/ and choose **Slides**; press `?` for the keyboard shortcuts.
- **As PowerPoint:** the site build generates a `.pptx` from each `slides.md`. Generated files are build artifacts and are not committed.
- **Without tooling:** `slides.md` is plain Markdown. You can present from any Markdown viewer and read the notes from the `???` sections.

Tips for presenting: the notes are written as what you say, so read them aloud once before recording. Diagram and animation slides carry the explanation, so slow down on them. If you run a command live, run it on a disposable VM and have the expected output on the slide in case the demo fails. Quiz slides mark the right option with `(correct)`; pause before revealing it.

## Contributing and checking content

The file format is defined in [the content format](../../shared/standards/content-format.md), and animations in [the animation format](../../shared/standards/animations.md). `course.json` is the single source of truth for slugs, titles and order. Before submitting a change, run the validator from the repository root:

```bash
python3 scripts/validate-content.py --course linux-devops
```

It reports missing files as warnings and structural problems in existing files as errors. Commands in lessons should name the tool or distribution they were checked on, and anything version-specific should link the official documentation.
