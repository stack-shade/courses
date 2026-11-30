---
title: "Git workflows for teams"
subtitle: "Module 5: CI/CD and infrastructure as code"
---

<!-- layout: title -->
# Git workflows for teams
Branches, pull requests, protected main and release names.

???
This lesson is about the agreements a team needs so that six people can change one codebase without stepping on each other. We will pick a branching model, set up a pull request gate the server enforces, and name releases with semantic versioning.

---

<!-- layout: numbers -->
# Friday merge pain
- **6** feature branches, each about **5 days** old
- **40** places main changed under the last branch
- **3 hours** resolving conflicts before tests even run

???
Here is a team where everyone merges on Friday. Each branch is a week old, so each merge collides with the others. The last developer spends an afternoon on conflicts, and then nobody knows which merge broke the tests. The fix is a workflow, not a better merge tool.

---

<!-- layout: diagram -->
# Main is a road that must stay open
```mermaid
flowchart LR
    M["main"] --> B["short branch"]
    B --> PR["pull request"]
    PR --> G{"checks and review pass?"}
    G -->|"yes"| M2["main, updated"]
    G -->|"no"| B
```
Short detours, strict gate.

???
Every change leaves main briefly and rejoins through a gate. The gate checks that the change builds, passes tests and has been read by someone else. If it fails, the change goes back to the branch and never reaches main.

---

<!-- layout: section -->
# Branching models
Which branches exist, and how changes move between them.

???
A branching model is just the team's rule for this. Two models cover most teams: trunk-based development and GitFlow.

---

<!-- layout: compare -->
# Trunk-based versus GitFlow
## Trunk-based
- One long-lived branch: `main`
- Branches live hours to 2 days
- Unfinished work hidden by **feature flags**
- Fits one version in production
## GitFlow
- `main`, `develop`, release and hotfix branches
- Branches live days to weeks
- Fixes merge into two branches
- Fits several supported versions

???
Trunk-based development keeps one releasable main and very short branches. GitFlow adds a develop branch and release branches, which helps when you ship numbered versions and support several at once. For a web service that deploys daily, GitFlow's double merges add cost without adding safety.

---

<!-- layout: diagram -->
# GitFlow's double merge
```mermaid
flowchart LR
    F["feature"] --> D["develop"]
    D --> R["release"]
    R --> M["main, tagged"]
    R --> D
    M --> H["hotfix"]
    H --> M
    H --> D
```
Forget one merge and the bug comes back.

???
Release and hotfix branches merge into both main and develop. That is where GitFlow gets its safety, and also its main failure mode. A hotfix merged into main but forgotten in develop reappears in the next release.

---

<!-- layout: section -->
# The pull request gate
Machine checks plus one human reading the change.

???
Now we look at the gate itself. We cover what the pull request does, what reviewers should look for, and how merges are recorded.

---

<!-- layout: anim -->
# One change through the gate

```anim
{
  "type": "graph",
  "title": "Pull request flow",
  "nodes": [
    { "id": "br", "label": "Branch", "col": 0, "row": 1 },
    { "id": "pr", "label": "Pull request", "col": 1, "row": 1 },
    { "id": "ci", "label": "CI checks", "col": 2, "row": 0 },
    { "id": "rv", "label": "Reviewer", "col": 2, "row": 2 },
    { "id": "main", "label": "main", "col": 3, "row": 1 },
    { "id": "tag", "label": "Tag", "col": 4, "row": 1 }
  ],
  "edges": [
    { "from": "br", "to": "pr" },
    { "from": "pr", "to": "ci" },
    { "from": "pr", "to": "rv" },
    { "from": "ci", "to": "main" },
    { "from": "rv", "to": "main" },
    { "from": "main", "to": "tag" }
  ],
  "frames": [
    { "active": ["br", "pr"], "edges": [["br", "pr"]], "caption": "A short branch becomes a pull request." },
    { "active": ["pr", "ci"], "edges": [["pr", "ci"]], "status": { "ci": "failed" }, "caption": "A failing test blocks the merge." },
    { "active": ["ci", "rv"], "edges": [["pr", "ci"], ["pr", "rv"]], "status": { "ci": "passed", "rv": "approved" }, "caption": "A fix turns CI green and a reviewer approves." },
    { "active": ["main", "tag"], "edges": [["ci", "main"], ["rv", "main"], ["main", "tag"]], "status": { "main": "merged" }, "caption": "The change merges; a tag later names the release." }
  ]
}
```

???
The branch becomes a pull request, which triggers CI. A failing test blocks the merge, so the developer pushes a fix. Once CI is green and a reviewer approves, the change merges. Both conditions are required; neither replaces the other.

---

<!-- layout: bullets -->
# Make reviews worth doing
- Keep pull requests to roughly **100 to 300** changed lines
- Split refactors from behaviour changes
- Let CI check formatting and lint, not humans
- Use **CODEOWNERS** to route sensitive paths to the right team
- Pick one merge method; many teams squash

???
Reviewers catch real bugs in small diffs and skim large ones; the line range is a rule of thumb, not a measurement. Anything a machine can check should be in CI. CODEOWNERS makes sure changes to, say, the infra folder are reviewed by the platform team.

---

<!-- layout: code -->
# Keep your branch current, safely
```bash
git fetch origin
git rebase origin/main
# refuses if someone else pushed since your fetch
git push --force-with-lease
```

???
Rebase your own branch onto the latest main so CI tests what will actually merge. Then push with force-with-lease, which refuses to overwrite commits you have not seen. Plain force does not check. If others share the branch, merge main in instead of rebasing.

---

<!-- layout: bullets -->
# Protect main on the server
- Require a pull request; no direct pushes
- Require named **status checks** to pass
- Require approvals; **dismiss stale approvals** on new commits
- Block force pushes and branch deletion
- Use a **merge queue** when many changes are ready at once

???
Rules that live in people's heads fail on Friday evening. Branch protection or rulesets make the platform enforce them. Dismissing stale approvals stops someone from getting a small change approved and then pushing a large one. A merge queue tests main plus queued changes together, so nobody races to rebase.

---

<!-- layout: section -->
# Naming releases
Tags and semantic versioning.

???
The last piece is naming what you ship. A tag gives one commit a permanent name, and semantic versioning makes the name carry meaning.

---

<!-- layout: bullets -->
# Semantic versioning rules
- `MAJOR.MINOR.PATCH`, for example `1.4.0`
- **MAJOR:** incompatible change to the public API
- **MINOR:** new backward-compatible functionality
- **PATCH:** backward-compatible bug fix
- `2.0.0-rc.1` sorts before `2.0.0`; `0.y.z` promises nothing

???
SemVer ties the number to compatibility. Bump major for breaking changes, minor for compatible features and patch for compatible fixes, and reset everything to the right. It only works once you have declared what your public API is.

---

<!-- layout: anim -->
# Picking the next version

```anim
{
  "type": "table",
  "title": "Version bumps from 1.3.2",
  "columns": ["Change", "Kind", "Version"],
  "frames": [
    { "rows": [["Start", "-", "1.3.2"]], "caption": "The current release is 1.3.2." },
    { "rows": [["Start", "-", "1.3.2"], ["Fix CSV bug", "fix", "1.3.3"]], "highlight": [[1, 2]], "caption": "A fix bumps PATCH." },
    { "rows": [["Start", "-", "1.3.2"], ["Fix CSV bug", "fix", "1.3.3"], ["Add JSON export", "feature", "1.4.0"]], "highlight": [[2, 2]], "caption": "A compatible feature bumps MINOR and resets PATCH." },
    { "rows": [["Start", "-", "1.3.2"], ["Fix CSV bug", "fix", "1.3.3"], ["Add JSON export", "feature", "1.4.0"], ["Rename --out", "breaking", "2.0.0"]], "highlight": [[3, 2]], "caption": "Renaming a public flag is breaking: MAJOR." }
  ]
}
```

???
We start at one point three point two. A bug fix gives one point three point three. A new compatible export feature gives one point four point zero. Renaming a public flag, even though it is one line, breaks users, so it becomes two point zero point zero.

---

<!-- layout: statement -->
# The kind of change sets the bump, not its size
A one-line flag rename is major; a quiet rewrite is a patch.

???
People often pick version numbers by how big the change feels. That is the wrong measure. Ask only whether a user of the public API must change anything to upgrade.

---

<!-- layout: numbers -->
# Worked example: GitFlow to trunk
- **6 days → under 1 day** branch age at merge
- **12** small merges a day, behind a merge queue
- **3.2.1 → 3.3.0** library release: one fix plus one new option

???
The team protects main, deletes develop, and splits five-day features into daily pull requests behind flags. A merge queue handles the twelve merges a day. Their library keeps semantic versioning, and a fix plus a new optional parameter makes three point three point zero.

---

<!-- layout: quiz -->
# A hotfix reached main but not develop. Which model made this possible?
- Trunk-based development
- GitFlow (correct)
- Squash merging
- Semantic versioning

???
In GitFlow, hotfix branches must merge into both main and develop. Forgetting the second merge brings the bug back in the next release. Trunk-based development has only one long-lived branch, so there is nothing to forget.

---

<!-- layout: recap -->
# Recap
- Pick a model by release frequency and supported versions
- Trunk-based: short branches, green main, feature flags
- Pull requests need both **CI checks** and **review**
- Protect main on the server; dismiss stale approvals
- Tag releases; **SemVer** encodes compatibility

???
Short branches and a strict gate keep main open. The server enforces the gate so nobody has to remember it. Next lesson we build the CI pipeline that powers those required checks.
