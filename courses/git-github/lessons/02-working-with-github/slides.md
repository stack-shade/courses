<!-- layout: title -->
# Working with GitHub
### Remotes, pull requests & collaboration
Git & GitHub for Developers · Module 2

???
Git manages your local files, commits, and branches; GitHub hosts shared repository data and collaboration tools. This lesson follows a focused change from a local branch to review and integration.

---

<!-- layout: statement -->
# A useful mental model
- **Local repository:** your working files, commit history, and local branches
- **Remote:** a named connection to another repository; `origin` is a nickname
- **Remote-tracking branch:** your local record of a remote branch, updated by fetching
- **Pull request:** a GitHub proposal to review and consider integrating a head branch into a base branch

???
A remote-tracking branch such as `origin/main` records what your local repository last learned about that remote branch. It is not a live view. A pull request is a GitHub collaboration feature, not a Git commit or Git command.

---

<!-- layout: statement -->
# From local work to shared change
```mermaid
flowchart LR
    W[Working files] --> C[Local commits]
    C --> B[Topic branch]
    B -->|push| R[GitHub remote branch]
    R --> P[Pull request: review head against base]
    P -->|merge| M[GitHub base branch]
    M -->|fetch| T[Local remote-tracking branch]
    T -->|merge or rebase| B


???
A push publishes commits to a remote branch, which can then be proposed for review in a pull request. After integration, fetch updates your local record of the remote base branch, and you choose how to integrate those changes locally.
```

---

<!-- layout: statement -->
# Fetch, integrate, and publish deliberately
- `git fetch origin` updates remote-tracking information; it does **not** integrate changes into your current branch.
- `git push` sends commits to a remote branch; it does **not** create or merge a pull request.
- `git pull` fetches and integrates, using a merge or rebase strategy.
- For a topic branch based on `main`, fetch then choose the team’s convention: `git rebase origin/main` or merge `origin/main`.
- `git pull --ff-only` advances only when a fast-forward is possible; divergence means stop and inspect.

???
Check `git remote -v` before publishing because `origin` may point to a fork rather than the central project. An unsuccessful push is a reason to inspect remote history and permissions, not to force-push automatically.

---

<!-- layout: statement -->
# Worked example: publish a focused docs change
Assumptions: clean working tree, `main` is the base, `README.md` exists, and you can push to `origin`.

```bash
git status --short
git switch -c docs/improve-setup
printf '\nLocal development setup is documented here.\n' >> README.md
git diff --check
git diff -- README.md
git add README.md
git diff --cached --check
git diff --cached -- README.md
git commit -m "docs: clarify local setup"
git fetch origin
git push -u origin docs/improve-setup


???
Inspect the unstaged and staged diffs so the commit contains only the intended change. After the push succeeds, open a pull request from `docs/improve-setup` into `main` and confirm the branch direction.
```

---

<!-- layout: statement -->
# Make a pull request easy to review
- Keep the change focused; inspect the full diff before opening the PR.
- Choose the correct **base** branch and **compare/head** branch.
- Explain the problem, approach, and tests or manual verification in the title and description.
- Use a draft PR for early feedback when you are not requesting final approval yet.
- Respond constructively to comments; push updates to the same head branch so the PR updates.
- Follow the repository’s checks, approval, and merge process.

???
Review is a collaboration: ask for clarification, explain a deliberate choice, and update the code when a suggestion helps. A passing check or approval is useful evidence, but neither proves correctness in every context.

---

<!-- layout: statement -->
# Issues, pull requests, and releases
| Tool | Main purpose | Useful context |
| --- | --- | --- |
| **Issue** | Track a task, question, bug, or discussion | Problem, relevant context, and desired outcome |
| **Pull request** | Propose a branch change for review | Diff, discussion, checks, and integration decision |
| **Release** | Communicate a published project version | Version notes and, when appropriate, downloadable assets |

A PR can reference related work. Supported closing keywords such as `Closes #123` can close an issue when the PR is merged into the default branch; check the project’s workflow.

???
An issue helps a team track work, while a pull request shows and discusses a proposed code change. Git tags identify points in history, and a GitHub release adds presentation such as release notes; conventions vary by project.

---

<!-- layout: statement -->
# Trade-offs and common mistakes
- **Merge or rebase:** follow team convention; avoid rewriting commits teammates already use without agreement.
- **Divergence:** fetch and inspect before choosing an integration strategy; `--ff-only` refuses to choose for you.
- **Conflicts:** resolve intentionally, test, then continue; abort the operation if you need to stop and reassess.
- **Wrong remote or PR direction:** verify the remote URL and base/head branches before publishing or opening a PR.
- **Force-pushing to clear an error:** inspect first; rewriting remote history can affect others.

???
Merge and rebase are different ways to integrate changes, and neither is universally best. If a published branch must be rewritten, coordinate with the team and understand the effect before using a force push.

---

<!-- layout: statement -->
# Practise the workflow
1. In a repository you can safely experiment with, inspect `git remote -v`, `git branch --all`, and `git status`.
2. Make one focused change on a topic branch; inspect both unstaged and staged diffs before committing.
3. Push the branch and open a draft PR; describe the problem, approach, and verification, then confirm base and head.
4. Find an issue and release in a project you use. Note what each communicates beyond a commit message.
5. If histories diverge, fetch and inspect before choosing the team’s merge or rebase strategy.

???
Practise in a repository where you have permission and can safely make a small change. The goal is to understand what each step changes and to verify the proposed diff before asking others to review it.

---

<!-- layout: recap -->
# Take the change from local to collaborative
- **Fetch** to update your knowledge of a remote; choose how to integrate changes.
- **Push** to publish commits; use a **pull request** to propose and discuss integration.
- Make PRs focused, verify base and head, and respond to review through the repository’s process.
- Use **issues** to track work and **releases** to communicate published versions.

???
Git handles local history, while GitHub adds shared repository hosting and collaboration features. A safe workflow makes each transition deliberate: inspect, publish, review, and integrate according to the project’s conventions.
