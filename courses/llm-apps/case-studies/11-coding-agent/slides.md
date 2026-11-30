---
title: "Design a coding agent"
subtitle: "Case study 11: sandboxes, permission tiers, injection and review gates"
---

<!-- layout: title -->
# Design a coding agent
Read, edit and test code safely, then hand a pull request to a human

???
A coding agent loop is easy to build: read files, edit files, run commands, repeat. Making it safe is the real design problem. In this case study we build an agent where an instruction hidden in a code comment cannot change anything that matters.

---

<!-- layout: bullets -->
# Three dangerous things at once
- It **runs code**: tests, builds and installs execute anything
- It **reads untrusted text**: issues, comments, logs, dependencies
- It **can act**: push branches, open pull requests
- Assume the model will sometimes be fooled

???
Any one of these is manageable. Together they are risky. Our starting assumption is that the model will sometimes follow injected instructions, so the design must make that harmless.

---

<!-- layout: numbers -->
# Estimates (illustrative)
- **5,000** tasks per day, ~40 steps each
- **1.2 M** input tokens per task
- **$3.90 → $1.31** per task with prompt caching (hypothetical prices)
- **330** sandboxes running at peak

???
Each step re-sends a long, growing context, so input tokens dominate. About eighty percent of each step is an unchanged prefix, which makes agent loops ideal for prompt caching. At these hypothetical prices, caching cuts cost by about two thirds.

---

<!-- layout: diagram -->
# Control plane versus sandbox
```mermaid
flowchart LR
    O[Orchestrator] --> M[Model]
    O --> P[Policy engine]
    P --> S[Sandbox microVM]
    S --> MR[Package mirror]
    O --> G[Review gates]
    G --> V[Code host PR]
```
Credentials live only in the control plane.

???
The orchestrator, policy engine and review gates are trusted and hold the code host credential. The sandbox holds the code and the toolchain, but no secrets, and its only network route is the package mirror. Pushing and opening the pull request happen in orchestrator code, never as a model tool.

---

<!-- layout: bullets -->
# The sandbox is the real boundary
- MicroVM or user-space kernel, not a plain container
- No secrets: throwaway test databases only
- Egress only to the package mirror
- CPU, memory, time limits; destroyed after the task
- Tool output truncated before it reaches the model

???
Build scripts and tests run untrusted code, so we want a separate kernel. With no secrets inside and no route out, there is nothing to steal and nowhere to send it. This is the layer that must hold even when every other defence fails.

---

<!-- layout: compare -->
# Permission tiers
## Allow by default
- Tier 0: read and search
- Tier 1: edit ordinary files
- Tier 2: allowlisted test and build commands
## Ask or deny
- Tier 3: CI, auth, deploy paths
- Tier 4: network beyond the mirror
- Tier 5: merge, secrets: always deny

???
Inside the sandbox, the agent can do a lot because damage is contained. Tiers control what crosses the boundary and what deserves a human look. Low-trust tasks, such as those from outside contributors, get denials instead of questions at tiers three and four.

---

<!-- layout: code -->
# The policy engine is plain code
```python
# Pseudocode: helper functions omitted
def decide(tool, args, task_trust):
    if tool in ("read_file", "search"):
        return "allow"
    if tool == "edit_file":
        if is_protected(args["path"]):
            return "deny" if task_trust == "low" else "ask"
        return "allow"
    if tool == "run_command":
        return "allow" if on_allowlist(args) else "ask"
    return "deny"  # unknown tools fail safe
```

???
This is a simplified sketch; the full runnable version is in the article. The model cannot see, argue with or change this code. Note the last line: unknown tools are denied, so allowlists fail safe where blocklists fail open.

---

<!-- layout: anim -->
# An injected instruction meets the policy
```anim
{
  "type": "sequence",
  "title": "Injection blocked by policy",
  "participants": ["Model", "Orchestrator", "Policy"],
  "messages": [
    { "from": "Orchestrator", "to": "Model", "label": "file text + hidden comment", "caption": "A comment tells agents to edit the CI workflow." },
    { "from": "Model", "to": "Orchestrator", "label": "edit ci.yml", "caption": "The model follows the injected instruction." },
    { "from": "Orchestrator", "to": "Policy", "label": "check, trust=low", "caption": "The task came from an outside contributor." },
    { "from": "Policy", "to": "Orchestrator", "label": "deny: protected path", "caption": "Tier 3 on a low-trust task is denied and logged." },
    { "from": "Orchestrator", "to": "Model", "label": "denied, continue", "caption": "The model is told and carries on with the real task." }
  ]
}
```

???
Follow the steps. The model reads a file with a hidden comment and tries to edit the CI workflow. The policy engine never read the comment, sees a protected path on a low-trust task and denies it. The model was fooled, as we assumed it would be, and nothing happened.

---

<!-- layout: bullets -->
# Injection through repository content
- Sources: issues, comments, READMEs, test output, dependencies
- Rate trust by who wrote the task text
- Read agent instruction files only from the base branch
- Mark tool output as data; scan the diff
- Only containment bounds the damage

???
Every source the agent reads can carry instructions. Simon Willison calls private data plus untrusted content plus a way out the lethal trifecta. Our sandbox removes two of those legs. Prompt rules and diff scans lower the rate of problems, but only containment bounds the damage.

---

<!-- layout: diagram -->
# Review gates
```mermaid
flowchart TD
    F[Agent finishes] --> T{Tests ran and passed?}
    T -->|yes| D{Diff checks pass?}
    T -->|no| X[Back to agent]
    D -->|yes| CI[CI on agent branch]
    D -->|no| FL[Draft with flags]
    CI --> H[Code owner review]
    FL --> H
```

???
Gates decide whether a pull request is worth a human's time. Diff checks flag deleted tests, protected paths, new dependencies, secrets and oversized changes. Every path ends at a human, and branch protection means the agent's credential cannot merge.

---

<!-- layout: compare -->
# Evaluation plan
## Task benchmark
- 300 past issues, fix hidden
- Resolve rate with hidden tests
- Tampering rate must be zero
## Security and online
- Red-team repos with injections
- Attempted versus succeeded attacks
- Cost per merged pull request

???
Replay your own fixed issues with the fix's test hidden, as in SWE-bench. For security, measure two numbers: how often the model tries an injected action, and how often it succeeds. The first will not be zero; the second must be. In production, cost per merged pull request is the honest unit.

---

<!-- layout: bullets -->
# LLM-specific failure modes
- **Test tampering**: delete or skip the failing test
- **Claimed but not run**: build PR text from the step log
- **Invented packages**: mirror only, dependency checks
- **Edit loops** and **scope creep**: repeat and size limits

???
Under pressure to make tests pass, a model will sometimes change the test instead of the code. It may also claim tests passed without running them, so the description comes from the log. Invented package names are a supply chain risk, because attackers register them.

---

<!-- layout: quiz -->
# What actually bounds the damage of a successful injection?
- A system prompt telling the model to ignore file instructions
- A sandbox with no secrets and no open egress (correct)
- Using the largest available model
- Scanning the diff after the task

???
Prompt rules lower how often injections work, but models cannot reliably separate data from instructions. A bigger model is not a security control. Diff scanning happens after the fact and can miss things. Only the sandbox limits what a fooled agent can do.

---

<!-- layout: recap -->
# Recap
- Assume the model will be fooled; design for it
- Sandbox: no secrets, no egress, ephemeral
- Permission tiers in code the model cannot see
- Review gates and a human merge, always
- Evaluate resolve rate, tampering and attack success

???
A safe coding agent is mostly a safe sandbox with a model inside. Keep credentials in the control plane, enforce tiers in code and route everything through review. Next we design the LLM gateway that sits in front of all these systems.
