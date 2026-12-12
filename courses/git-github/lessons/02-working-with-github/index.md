---
title: "Working with GitHub: Remotes, Pull Requests, and Collaboration"
slug: "02-working-with-github"
number: 2
module: "working-with-github"
summary: "Learn how local Git branches connect to GitHub, how pull requests support review, and how issues and releases help teams coordinate."
objectives:
  - "Explain the relationship between a local repository, a remote, and a pull request."
  - "Fetch, push, and synchronize a branch with an explicit integration strategy."
  - "Open a focused pull request and respond constructively to review."
  - "Use issues and releases to communicate work and publish a version."
prerequisites: []
estimatedMinutes: 30
status: "draft"
sources:
  - title: "Pro Git Book"
    url: "https://git-scm.com/book/en/v2"
  - title: "Git Reference"
    url: "https://git-scm.com/docs"
  - title: "GitHub Docs: About pull requests"
    url: "https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests"
---


## Why this matters

Imagine you have fixed a confusing setup instruction in a shared project. The change works on your computer, but your teammates cannot see it. Pushing it directly to the shared default branch might bypass review or violate repository rules. Sending a patch in chat leaves the discussion and change disconnected.

GitHub gives the team a place to share branches, review proposed changes, track work, and publish versions. Git still manages your local commits and branches; GitHub hosts shared repository data and adds collaboration tools around it. Knowing which job belongs to which tool makes routine work safer.

By the end of this lesson, you should be able to move a small change from your computer to a useful review, keep your branch synchronized, and understand how issues and releases fit into the same workflow.

## Mental model

A **local repository** contains your working files, commit history, and local branches. A **remote** is a named reference to another repository, often hosted on GitHub. A remote name such as `origin` is a local nickname, not a special GitHub feature. A branch such as `main` can exist locally, on a remote, or in both places.

A **remote-tracking branch**, such as `origin/main`, is your local record of a branch last observed on the remote. It is updated by fetching; it is not a live view that changes automatically. `git fetch origin` downloads information and commits from `origin` without integrating them into your current branch. `git pull` fetches and then integrates changes, using a merge or rebase strategy. Because teams and Git configurations differ, choose an explicit strategy when the outcome matters.

A **pull request (PR)** is a GitHub collaboration proposal: “Please review these changes from this branch and consider integrating them into that branch.” It is not a Git commit or a Git command. GitHub compares a head branch with a base branch, displays the changes, and provides discussion, checks, and merge controls. Repository permissions and protection rules determine which actions are allowed.

```mermaid
flowchart LR
    W[Working files] --> C[Local commits]
    C --> B[Local topic branch]
    B -->|push| R[GitHub remote branch]
    R --> P[Pull request]
    P -->|review and merge| M[GitHub base branch]
    M -->|fetch| T[Local remote-tracking branch]
    T -->|merge or rebase| B
```

## Remotes, push, and pull

Start by checking which remote names and URLs your local repository knows:

```bash
git remote -v
```

The output lists fetch and push URLs for each configured remote. A clone commonly has a remote named `origin`, but names and URLs can differ. Do not assume that `origin` is the central project: in a fork workflow it may be your fork, while another remote may point to the main project.

Use `git fetch origin` to learn about remote changes before deciding what to do with them. Fetching does not alter your working files or current branch. After fetching, compare branches with commands such as `git log --oneline --graph --decorate --all` or `git diff HEAD..origin/main`. Replace `main` if the repository uses another base branch.

Push publishes local commits to a remote branch:

```bash
git push -u origin docs/improve-setup
```

The `-u` option sets the upstream relationship for that local branch. Later, Git can use that relationship for shorter push and pull commands. The push can fail if you lack permission, the network is unavailable, or the remote branch has changes that your local branch does not contain. A failed push is a signal to inspect the situation—not to force-push blindly.

| Action | What it does | What it does not do |
| --- | --- | --- |
| `git fetch origin` | Updates your local knowledge of the remote | Does not integrate changes into your current branch |
| `git pull --ff-only` | Fetches and advances your branch when it can fast-forward | Does not resolve diverging histories |
| `git pull --rebase` | Fetches and replays local commits on the updated branch | Does not make shared, already-published commits safe to rewrite |
| `git push` | Sends commits to a remote branch | Does not automatically create or merge a PR |

For a topic branch based on `main`, one deliberate synchronization sequence is `git fetch origin` followed by `git rebase origin/main`. If Git reports conflicts, edit the affected files, stage the resolutions with `git add`, and run `git rebase --continue`. To abandon that rebase, use `git rebase --abort`. Alternatively, merge `origin/main` into your topic branch. Pick one approach according to team conventions; do not switch strategies mid-operation without understanding the current state.

## Pull requests and code review

A useful PR is a reviewable proposal, not simply a link to a branch. Keep its scope focused, describe the user-visible problem, explain the approach, and include relevant tests or manual verification. The title should summarize the change. The description should give reviewers enough context to understand why the change exists and what deserves attention.

On GitHub, select the correct **base** (where changes should go) and **compare/head** branch (where your work is). These are easy to reverse accidentally. Before opening a PR, inspect the diff and confirm it contains only intended changes. A draft PR is useful when you want early feedback but are not asking for final approval yet.

Reviewers may leave general comments, comment on a specific line, request changes, or approve. Treat review as collaboration: ask for clarification when needed, explain a deliberate choice, and update the code when a suggestion improves it. After editing, push new commits to the same head branch; the PR updates automatically. Reply or resolve conversations according to the repository’s process so reviewers can see what remains open.

A PR may show checks, conflicts, or required approvals. A green check means a configured check passed; it does not prove that the change is correct in every context. Branch protection, required reviews, merge methods, and permissions are configured per repository, so do not assume every project has identical rules.

```mermaid
flowchart TD
    A[Choose base and head branches] --> B[Review diff and write context]
    B --> C[Open PR]
    C --> D[Checks and human review]
    D -->|requested changes| E[Update branch and respond]
    E --> D
    D -->|approved and allowed| F[Merge using repository process]
    F --> G[Update local repository]
```

## Issues, releases, and collaboration

An **issue** records a task, question, bug report, or discussion that needs attention. A useful issue states the observed problem, relevant context, and what a satisfactory outcome would look like. Labels, assignees, milestones, and project boards can help organize work, but their use depends on the team. An issue is not a substitute for a PR diff: use the issue to describe and track work, and the PR to propose code changes.

Link related work so readers can follow the context. A PR description can mention an issue, and GitHub recognizes supported closing keywords such as `Closes #123` when the PR is merged into the repository’s default branch. Check the repository’s process: a reference can connect items without necessarily closing an issue, and cross-repository or non-default-branch workflows may behave differently.

A **release** communicates a published project version. Git tags identify points in Git history; a GitHub release adds presentation such as release notes and, when appropriate, downloadable assets. A release should describe what changed and any upgrade considerations. Tag naming and versioning conventions vary by project; do not invent a version number or assume a release is automatically created when code is merged.

```mermaid
flowchart LR
    I[Issue: describe and track work] --> P[PR: propose a change]
    P --> R[Review and merge]
    R --> T[Tag a project version when appropriate]
    T --> L[Publish release notes and assets]
    P -. references .-> I
```

## Worked example

Assumptions: you are at the root of a cloned repository; its default branch is `main`; it has a `README.md`; your working tree is clean; `origin` points to a GitHub repository where you can create a branch; and Git has your author identity configured. If your project uses a different base branch, substitute its name. You are going to append one illustrative setup sentence; choose wording appropriate to your actual project.

First, confirm the repository and clean state:

```bash
git status --short
git branch --show-current
git remote -v
```

Expected: `git status --short` prints nothing for a clean tree. The branch command prints the current branch name, and the remote command prints configured URLs. If there are existing changes, understand or save them before continuing; do not mix unrelated work into this example.

Create a topic branch, make the change, and inspect it:

```bash
git switch -c docs/improve-setup
printf '\nLocal development setup is documented here.\n' >> README.md
git status --short
git diff --check
git diff -- README.md
```

The status output includes ` M README.md`. `git diff --check` prints nothing and exits successfully if it finds no whitespace errors. The diff should show the added sentence and any necessary surrounding context. Review the full diff: a clean whitespace check does not establish that the change is accurate.

Stage only the intended file, inspect what is staged, and commit:

```bash
git add README.md
git diff --cached --check
git diff --cached -- README.md
git commit -m "docs: clarify local setup"
```

The staged diff should match the change you intend to publish. A successful commit prints a summary with a commit identifier and message; the identifier will vary. If the commit command reports missing author identity, configure your own name and email as appropriate, then retry. Avoid staging unrelated files just to make the commit succeed.

Fetch recent remote information, then publish your branch:

```bash
git fetch origin
git push -u origin docs/improve-setup
```

The push output reports that a new remote branch was created when this is the first push and the operation succeeds. Exact text varies. If the remote branch already exists or its history differs, stop and inspect it before proceeding. Do not use `--force` as a routine fix.

On GitHub, open a PR from `docs/improve-setup` into `main`. Confirm the base and head selections, give the PR a specific title, and explain the purpose and verification. Review the Files changed view. If a reviewer requests a correction, edit `README.md`, inspect the diff, commit, and push again; the existing PR will include the new commit.

Once the PR is merged according to the repository’s rules, update your local base branch. For example, if you have no local changes and the team uses fast-forward-only updates:

```bash
git switch main
git pull --ff-only origin main
```

Expected: Git advances `main` if it can do so as a fast-forward. If it cannot, Git stops rather than choosing an integration strategy for you. Fetch and inspect the divergence, then follow the project’s merge or rebase convention.

An animation of this workflow:

```json
{
  "type": "stackshade-animation",
  "frames": [
    {"title": "Branch", "text": "Create a topic branch from the project base."},
    {"title": "Publish", "text": "Push commits to a remote branch."},
    {"title": "Review", "text": "Open a PR and respond to feedback."},
    {"title": "Integrate", "text": "Merge through the repository's process."}
  ]
}
```

## Trade-offs and failure modes

A merge preserves the visible branching structure and creates a merge commit when needed. A rebase replays commits onto a new base, often producing a linear history. Neither is universally best. Follow the project’s convention, and avoid rebasing commits that teammates already use unless the team has agreed to rewrite that history. After rebasing a branch that was already pushed, updating the remote may require a force push; coordinate first and use the safer `--force-with-lease` only when you understand its effect and have permission.

A fast-forward-only pull is cautious: it refuses when local and remote histories have diverged. That refusal is useful because it prevents an implicit choice. Fetch and inspect before deciding whether to merge or rebase. If a conflict occurs, Git marks the affected files; resolve each conflict intentionally, run relevant tests, then continue the selected operation. If unsure, abort the in-progress merge or rebase and ask for help rather than leaving a half-resolved state.

Forks add another boundary: you may push to your fork but not to the main project. In that case, the PR usually compares a branch in your fork with a branch in the upstream project. Authentication methods, repository access, default branch names, checks, and merge permissions all vary. Treat the GitHub interface and repository documentation as authoritative for that project.

## Common mistakes

- **Pushing to the wrong remote:** check `git remote -v` and the branch you are pushing before publishing.
- **Opening a PR in the wrong direction:** verify the base and compare branches. A reversed PR can propose unrelated changes.
- **Writing “fixes the bug” without context:** summarize the problem, approach, and how you checked the result.
- **Assuming fetch changes your files:** it updates remote-tracking information; integration is a separate decision.
- **Using `git pull` without knowing the integration strategy:** use an explicit option when you need predictable behavior.
- **Treating approval as proof:** read comments and checks; review does not replace testing or product judgment.
- **Force-pushing to clear an error:** inspect the remote history first. Force-pushing can discard others’ work.
- **Forgetting the issue or release context:** link related work and follow the project’s versioning and release process.

## In an interview

**Question:** What happens when you open a pull request, and how do you keep it current?

**Answer:** A PR asks to integrate a head branch into a base branch and provides a place to review its diff, discuss changes, and run configured checks. I first confirm the base and head, inspect the diff, and describe the problem and verification. To update the branch, I fetch the remote base and follow the team’s merge or rebase convention. If conflicts occur, I resolve them, test the result, and continue or abort deliberately. I avoid rewriting commits teammates depend on and follow repository rules for approvals and merging.

A strong answer distinguishes Git operations from GitHub collaboration features, explains the branch direction, and acknowledges that repository policies vary.

## Practice

1. In a repository you can safely experiment with, run `git remote -v`, `git branch --all`, and `git status`. Explain which names are local branches and which are remote-tracking branches.
2. Create a small topic branch and make one focused change. Inspect both unstaged and staged diffs before committing.
3. Push the branch and open a draft PR. Write a description with the problem, approach, and verification, then confirm the base and head.
4. Find an existing issue and release in a project you use. What context does each provide that a commit message alone would not?
5. If a pull reports divergent histories, describe how you would inspect the branches and choose the team’s integration strategy before changing anything.

A second animation summarizes the difference between an issue, a PR, and a release:

```json
{
  "type": "stackshade-animation",
  "frames": [
    {"title": "Track", "text": "An issue records work, context, or a question."},
    {"title": "Propose", "text": "A pull request presents a branch for review."},
    {"title": "Publish", "text": "A release communicates a project version."}
  ]
}
```

## Recap

- Git stores local commits and branches; a remote connects your repository to shared repository data.
- Fetch to update your local knowledge of a remote. Choose how to integrate fetched changes.
- Push publishes commits. A PR proposes a branch comparison for discussion and integration.
- Make PRs focused, inspect their diffs, respond to review, and follow repository rules.
- Use issues to track work and releases to communicate published versions; team conventions determine the details.

## Further reading

- [Git: Working with Remotes](https://git-scm.com/book/en/v2/Git-Basics-Working-with-Remotes) explains remote names, fetching, and pushing.
- [Git documentation: `git pull`](https://git-scm.com/docs/git-pull) describes fetching and integration options.
- [GitHub Docs: About pull requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests) covers PRs and collaboration.
- [GitHub Docs: About issues](https://docs.github.com/en/issues/tracking-your-work-with-issues) explains issue-based work tracking.
- [GitHub Docs: About releases](https://docs.github.com/en/repositories/releasing-projects-on-github) describes releases and their relationship to repository versions.
