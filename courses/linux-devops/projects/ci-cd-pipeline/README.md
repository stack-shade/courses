---
title: "Build a CI/CD pipeline"
slug: "ci-cd-pipeline"
level: "advanced"
afterLesson: "25-configuration-and-secrets"
summary: "Test, build, scan and deploy on every merge, promote one artifact from staging to production with an approval, keep secrets out of logs, and prove a one-command rollback with a timed test."
estimatedHours: 14
status: "review"
---

## Brief

Your team merges ten small changes a day. Today a person runs the tests on a laptop, builds an image, copies it to the server and restarts it. Releases happen on Fridays because they take an afternoon, and every rollback is a scramble.

Build the pipeline that replaces that person. Every pull request is tested. Every merge to the main branch builds one image, scans it, deploys it to staging and runs a smoke test. Production gets the same image, not a rebuild, after an approval. A broken release goes back to the previous one with one command or one click, and you have measured how long that takes.

Use the app and Compose stack from [Containerize a multi-service app](../containerized-app-with-compose/README.md), or any small service with a test suite and a health endpoint.

**Where it runs.** You need a CI system, a registry and two deploy targets (staging and production).

| Part | Free or local option | Paid option |
|---|---|---|
| CI system | A hosted CI service's free tier (for example GitHub Actions or GitLab CI; check current free-minute limits), or a self-hosted Forgejo or Gitea with its Actions runner in a local VM | Hosted CI beyond the free tier, at hypothetical per-minute prices |
| Running pipelines locally while you write them | A local runner such as `act` for GitHub Actions workflows, or `gitlab-runner` for GitLab | None needed |
| Registry | A local `registry:2` container, or the free tier of your CI provider's registry | Hosted registry storage, hypothetical $1–5 per month at this size |
| Staging and production | Two Multipass or Vagrant VMs, or two namespaces in a local kind or k3d cluster | Two small VPSs, hypothetical $5–10 per month each |

All prices are hypothetical. If the CI runner is in the cloud and your targets are local VMs, the runner cannot reach them. Either run a self-hosted runner on your machine or use a pull-based deploy (the target polls the registry for a new digest). Write down which one you chose.

Read first: [Git workflows for teams](../../lessons/21-git-workflows-for-teams/index.md), [Continuous integration](../../lessons/22-continuous-integration/index.md), [Continuous delivery and deployment strategies](../../lessons/23-continuous-delivery-and-deployment-strategies/index.md), [Configuration and secrets](../../lessons/25-configuration-and-secrets/index.md), the case studies [Design a CI pipeline for a monorepo](../../case-studies/03-ci-pipeline-for-a-monorepo/index.md) and [Design zero-downtime deploys](../../case-studies/04-zero-downtime-deploys/index.md), and [Lab 09: deployment strategies simulator](../../labs/09-deployment-strategies-simulator/README.md).

## Requirements

Source control:

- The main branch is protected: no direct pushes, at least one review, and the CI checks must pass before merge.
- Releases are tagged. The image tag includes the git commit SHA.

Continuous integration (on every pull request):

- Lint, unit tests and a build, in parallel where possible.
- Dependency caching, with the cache key based on the lock file.
- Test results and coverage saved as pipeline artifacts.
- The pipeline for a one-line change finishes in under 10 minutes (illustrative target; record yours).

Build and scan (on merge to main):

- Build the image once. Push it with the commit SHA as the tag and record its digest.
- Scan the image. A critical finding fails the pipeline unless it is on an allowlist with an expiry date and a reason.
- Every later stage refers to the image by digest.

Continuous delivery:

- Deploy to staging automatically, then run a smoke test against the staging health endpoint and one real request path. A failed smoke test stops the pipeline and leaves production untouched.
- Deploy to production with the same digest only after a manual approval.
- Use a rolling or blue-green strategy so that a deploy causes zero failed requests for a client that retries once (measure it with a load generator during the deploy).
- Database migrations are backwards compatible with the previous release (expand first, contract later), so rollback does not need a schema rollback.

Secrets:

- No secret appears in the repository, in an image layer or in a pipeline log. Use the CI system's secret store with log masking, or short-lived credentials (for example OIDC federation) where your platform supports it.
- Staging and production use different credentials. The staging deploy job cannot read production secrets.
- You can rotate the database password without downtime, and the runbook says how.

Rollback:

- One command or one pipeline button redeploys the previous production digest.
- The deploy history (which digest went where, when and by whom) is visible.

## Milestones

1. **Branch rules and CI (3 h).** Protect the main branch. Write the CI workflow with lint, tests and build. Add dependency caching and record the pipeline time with a cold and with a warm cache. Open a pull request that breaks a test and show that merge is blocked.
2. **Build, push and scan (2 h).** On merge, build and push the image tagged with the commit SHA, capture the digest as a pipeline output, and scan it. Add one known-vulnerable dependency on a branch to prove the scan gate fails the pipeline, then remove it.
3. **Staging deploy and smoke test (3 h).** Deploy the digest to staging and run the smoke test. Break the health endpoint on a branch and show that the pipeline stops at staging.
4. **Production, approval and strategy (3 h).** Add the approval gate and the production deploy. Implement rolling or blue-green deploys. Run a load generator against production during a deploy and record failed requests.
5. **Secrets and rollback (3 h).** Move all secrets into the CI secret store, split them by environment, and check the logs for leaks. Rotate one credential. Then run the rollback test from the rubric and write the `RUNBOOK.md`.

## Deliverables

- The repository with the pipeline definition, deploy scripts or manifests, and the smoke test.
- A pipeline diagram (a Mermaid flowchart in the README is fine) that shows stages, triggers, gates and environments.
- `VERIFY.md` with the evidence for every rubric check: pipeline run links or screenshots, trimmed logs and measured times.
- `RUNBOOK.md`: how to release, how to roll back, how to rotate a secret, how to re-run a failed stage, and what to do when the pipeline itself is broken.
- A one-page `DECISIONS.md` with at least three short decision records, such as rolling or blue-green, push or pull deploy, and how you handle migrations.

## Rubric

| Criterion | Weight | Excellent | Adequate | Needs work |
|---|---|---|---|---|
| CI quality and speed | 15% | Parallel jobs, lock-file cache keys, artifacts; cold and warm times recorded and under target | Pipeline works but is slow or uncached | Tests not run on every pull request |
| Build once, promote by digest | 15% | One build per merge; staging and production run the identical digest, proved from deploy logs | Same tag reused but rebuilt per environment | Built on the server |
| Security gates and secrets | 15% | Scan gate proved to fail; secrets masked and scoped per environment; no secret found by searching logs and image layers; one credential rotated without downtime | Secrets in the store but shared across environments | Secrets in the repository or logs |
| Health check and smoke test | 15% | Smoke test hits `/healthz` and a real path; a broken build is stopped at staging, shown with a failed run | Health check only, no real request | No automated check after deploy |
| Zero-downtime deploy | 10% | Load generator shows zero failed requests (with one retry) during a production deploy | A few failed requests, explained | Downtime on every deploy |
| Rollback test | 20% | Bad release reaches production on purpose; previous digest restored with one command or click; time from "decide to roll back" to healthy measured (illustrative target under 5 minutes); migrations proved compatible | Rollback works but takes several manual steps | No tested rollback |
| Documentation | 10% | Diagram, runbook and decision records are short and accurate; a teammate releases and rolls back using only the runbook | Docs present, untested | Missing |

## Stretch goals

- Canary release: send a small share of traffic to the new digest, compare its error rate with the old one, and promote or abort automatically.
- Preview environments: each pull request gets its own short-lived deploy that is deleted when the pull request closes.
- Sign images in CI and verify the signature before deploy.
- Replace the push deploy with a pull-based GitOps controller (for example Argo CD or Flux) on a kind or k3d cluster.
- Add a DORA-style report from your own pipeline history: deploy frequency, lead time and change failure rate over two weeks.

## Hints

- Write the pipeline in small steps and run each one locally first. Debugging by pushing commits is slow, and each push burns CI minutes.
- Print the image digest in the pipeline summary. You will need it during a rollback, when you are under pressure.
- Many CI systems mask secrets only when they appear exactly as stored. A secret that is base64-encoded or split across lines may still leak. Avoid echoing secrets at all.
- A smoke test should take seconds, not minutes. It answers one question: did this deploy break something obvious?
- The safe migration pattern is expand, migrate, contract. Add the new column in one release, use it in the next, and drop the old one only after no running release needs it.
- Decide your rollback rule before the incident: "if the error rate is above X% for Y minutes after a deploy, roll back first and debug later."
