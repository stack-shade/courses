---
title: "Run a production platform"
slug: "production-platform"
level: "capstone"
afterLesson: "30-cloud-fundamentals-and-cost"
summary: "Run an app on Kubernetes or a small server fleet built entirely from code, ship it through CI/CD, monitor it with alerts that page for the right reasons, document a runbook, and survive a timed incident drill."
estimatedHours: 24
status: "review"
---

## Brief

The capstone asks one question: could you be on call for this system?

You will build a small production platform from nothing but code, run a real app on it, and then operate it. A partner breaks it while a timer runs, and you find and fix the fault using only your dashboards, your alerts and your runbook. The grade depends far more on that drill, and on what you learn from it, than on how many tools you install.

**The app.** Use your app from the earlier projects, or any service with at least: an HTTP API with `/healthz` and `/readyz`, a database, and one background worker. It must export request count, error count and latency, either as Prometheus metrics or as structured logs that you turn into metrics.

**Choose a track.** Both tracks meet the same requirements.

| Track | What you build | Free or local option | Cloud option (hypothetical cost) |
|---|---|---|---|
| A: Kubernetes | One cluster with an ingress, the app, the database (in-cluster with a volume, or on a separate VM), and a monitoring stack | kind or k3d on a laptop with 8 GB RAM or more; or k3s on two or three Multipass VMs | A managed cluster or k3s on two small VPSs, hypothetical $20–60 per month |
| B: Server fleet | Two app VMs behind a load balancer VM, one database VM, one monitoring VM | Multipass or Vagrant VMs on a laptop with 16 GB RAM, or fewer, larger VMs with services combined | Four or five small VPSs, hypothetical $20–50 per month |

All prices are hypothetical. Check current pricing, set a billing alert, and destroy cloud resources the day you finish. The drill is the last milestone, so you can run everything locally until then.

Read first: [Infrastructure as code](../../lessons/24-infrastructure-as-code/index.md), [Kubernetes in practice](../../lessons/27-kubernetes-in-practice/index.md), [Monitoring, logging and alerting](../../lessons/28-monitoring-logging-and-alerting/index.md), [Incident response and troubleshooting](../../lessons/29-incident-response-and-troubleshooting/index.md), [Cloud fundamentals and cost](../../lessons/30-cloud-fundamentals-and-cost/index.md), and the case studies [Design a Kubernetes platform for a small team](../../case-studies/06-kubernetes-platform-for-a-small-team/index.md), [Design centralized logging and metrics](../../case-studies/07-centralized-logging-and-metrics/index.md) and [Design backups and disaster recovery](../../case-studies/08-backups-and-disaster-recovery/index.md).

## Requirements

All five of these are required. A capstone that skips one does not pass.

**1. Infrastructure as code.**

- Every machine, cluster, network, firewall rule, DNS record and secret reference is created from files in the repository. Examples: a kind or k3d cluster config plus Helm or Kustomize manifests; OpenTofu or Terraform for cloud resources; a Vagrantfile or cloud-init plus Ansible for VMs.
- One command creates the whole platform from nothing, and one command destroys it. You have measured the time for each.
- State is not in the repository. If your tool keeps state (OpenTofu or Terraform), store it outside the repository and say where.
- Running the apply command twice in a row changes nothing the second time. You can show a drift check that finds a change made by hand.

**2. CI/CD.**

- The pipeline from [Build a CI/CD pipeline](../ci-cd-pipeline/README.md), or an equivalent: tests on every pull request, one image built per merge and promoted by digest, an automatic staging deploy with a smoke test, an approved production deploy.
- Infrastructure changes also go through review, and the pipeline shows the plan or diff before apply.
- A rollback to the previous digest with one command.

**3. Monitoring with alerts.**

- Metrics: the four golden signals (traffic, errors, latency, saturation) for the app, plus node CPU, memory, disk and the database's connection count.
- Logs from every service in one place, searchable by time and by request ID.
- One dashboard that answers "is the service healthy right now, and if not, where?" on a single screen.
- At least five alerts, each with a severity, a threshold, a duration and a link to its runbook entry. At least two alerts are on user-facing symptoms (for example error rate or p99 latency against an SLO), not only causes.
- Alerts reach a person: email, a chat webhook, or a local webhook receiver that prints to a terminal. Show one alert firing and resolving end to end.
- An external probe that checks `/healthz` from outside the platform.

**4. A documented runbook.**

- `RUNBOOK.md` with: an architecture diagram, how to deploy and roll back, how to rebuild from zero, how to restore the database, how to rotate a secret, how to scale, and one section per alert with "what it means", "first three checks" and "how to mitigate".
- Written so that a person who has never seen the system can follow it.

**5. A timed incident drill.**

- A partner (or a script you have not read, written by someone else) injects one fault without telling you which. You respond using only the dashboard, alerts, logs and runbook.
- You record, from timestamps: time to detect (fault injected to alert or first human notice), time to mitigate (to users no longer affected) and time to resolve.
- Afterwards you write a blameless postmortem and change at least one alert, dashboard or runbook entry because of it.

Also required:

- SLOs for two user journeys, such as "99.5% of `GET /items` requests succeed in under 300 ms over 7 days" (illustrative numbers: choose and justify yours).
- Automated database backups to storage outside the database's machine or volume, with a tested restore.
- A one-page cost estimate for running the platform for a month in the cloud, with hypothetical unit prices stated, and the cheapest change that would cut it the most.

## Milestones

1. **Design and SLOs (2 h).** Pick a track. Draw the architecture. Write the two SLOs and the list of alerts you expect to need. Estimate the monthly cost at hypothetical prices.
2. **Platform as code (6 h).** Write the infrastructure code. Get one command to build the platform and another to destroy it. Destroy and rebuild it at least twice and record the times. Run a drift check after a manual change.
3. **App and CI/CD (4 h).** Deploy the app through the pipeline into staging and production (two namespaces, or two sets of VMs). Prove promotion by digest and a one-command rollback.
4. **Monitoring and alerts (5 h).** Install metrics, logs, the dashboard and the external probe. Write the alerts. Trigger each alert on purpose at least once (for example by stopping the database, returning errors, or filling a disk) and confirm it fires, reaches you and resolves.
5. **Runbook, backups and restore drill (3 h).** Write the runbook. Set up backups and run the restore drill from the rubric.
6. **Incident drill and postmortem (4 h).** Run the timed drill below. Write the postmortem and make the follow-up changes. If time allows, run a second drill with a different fault and compare the times.

**Running the drill.** The partner picks one fault from this list (or a similar one) and injects it at a time you do not know, within a one-hour window:

| Fault | How to inject it (examples) |
|---|---|
| Bad release | Deploy an image that returns 500 on one endpoint |
| Database down | Stop the database service or scale its StatefulSet to 0 |
| Disk filling | Write a large file to the database or log volume |
| Resource exhaustion | Lower a memory limit until the app is OOM-killed, or run a CPU hog on a node |
| Broken config | Push a config change with a wrong database host or an expired secret |
| Network fault | Add a firewall rule or NetworkPolicy that blocks app-to-database traffic |
| Lost node | Stop one VM or delete one Kubernetes node |

The drill is time-boxed to 60 minutes. You may use the runbook, the dashboard, logs, alerts and the shell. Keep a timeline as you go: timestamp, what you saw, what you did. The partner keeps the injection timestamp and does not help.

## Deliverables

- One repository with the infrastructure code, app manifests or deploy scripts, the pipeline, dashboards and alert rules exported as code.
- `README.md`: the architecture diagram, how to build the platform from zero, and the measured create and destroy times.
- `SLO.md`: the SLOs, how each is measured, and the alert that protects each one.
- `RUNBOOK.md` as described in the requirements.
- `VERIFY.md` with the evidence for each rubric check: commands, trimmed output, screenshots of alerts firing and resolving, and measured times.
- `POSTMORTEM.md` for the drill: summary, impact, timeline, detection, root cause, what went well, what went badly, and action items with owners. No blame.
- `COST.md`: the monthly estimate at hypothetical prices and the biggest saving.
- A 10-minute recorded or live walkthrough: the platform, the dashboard, one alert, and the drill timeline.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| Infrastructure as code | 15% | Rebuild from zero with one command, timed; second apply is a no-op; drift detected; no manual steps left in the runbook | Most resources in code; a few manual steps documented | Built by hand |
| CI/CD | 10% | Build once, promote by digest, approval gate, infrastructure changes reviewed with a plan; rollback test passes and is timed (illustrative target under 5 minutes) | Pipeline deploys but rebuilds per environment or rollback is manual | No pipeline |
| Monitoring and alerts | 20% | Golden-signal dashboard on one screen; five or more alerts with runbook links; every alert proved to fire, notify and resolve; at least two symptom alerts tied to SLOs; external health probe | Dashboard and alerts exist; some never tested | No alerting |
| Health checks | 5% | `/healthz` and `/readyz` behave differently and correctly (readiness fails when the database is down; liveness does not restart the app for it); external probe agrees with internal checks | One generic health check | None |
| Restore drill | 10% | Database destroyed and restored from an off-volume backup; app healthy afterwards; restore time and data-loss window measured and compared with your stated targets | Restore works but untimed | No restore tested |
| Runbook | 15% | A person new to the system followed one runbook section without help; every alert has a section with first checks and mitigation | Runbook complete but untested by someone else | Missing sections |
| Timed incident drill | 15% | Drill run blind; timeline with timestamps; time to detect, mitigate and resolve recorded; mitigation came before root cause where that was faster | Drill run but fault was known in advance, or times not recorded | No drill |
| Postmortem and follow-up | 10% | Blameless, specific, with a timeline; at least one alert, dashboard or runbook change made and verified because of the drill | Postmortem written, no changes made | Missing or assigns blame |

## Stretch goals

- Run the drill twice with different faults and show that your time to detect improved after the first postmortem.
- Add SLO burn-rate alerts (a fast and a slow window) instead of fixed thresholds, as in the system design course's [SLO burn-rate lab](../../../system-design/labs/08-slo-burn-rate/README.md).
- Add a canary step that checks the SLO before full rollout and rolls back automatically.
- Run a "region loss" exercise: destroy the whole platform and restore service in a new environment from code and backups. Record the total recovery time.
- Add autoscaling (a Horizontal Pod Autoscaler, or a script that adds a VM) and show it under a load test.
- Cut the hypothetical monthly cost by 30% without breaking an SLO, and show the evidence.

## Hints

- Build the smallest platform that meets the requirements. Three well-understood components beat ten you copied from a tutorial. Every extra component is something that can break during the drill.
- Get "destroy and rebuild" working early, while the platform is small. It gets harder every day you wait, and it is your safety net when an experiment goes wrong.
- Write each alert and its runbook section at the same time. If you cannot write the first three checks for an alert, the alert is probably not useful.
- Alert on what users feel (errors, latency, the external probe failing). Use cause-based signals such as CPU on the dashboard, and page on them only when they predict an outage, such as a disk that will be full in four hours.
- During the drill, mitigate first. Rolling back a bad release takes minutes; finding the bad line of code can take an hour. You can debug after users are no longer affected.
- Keep the drill timeline in a plain text file with timestamps as you work. Rebuilding it afterwards from memory is unreliable.
- On a laptop, kind or k3d plus a small monitoring stack can use several gigabytes of RAM. Set resource requests low, and turn off components you are not using.
